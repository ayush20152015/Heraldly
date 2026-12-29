import time
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from requests.exceptions import ReadTimeout
from twilio.base.exceptions import TwilioRestException
from twilio.request_validator import RequestValidator

from calls.checks import check_configuration, require_valid_configuration
from calls.models import Call
from calls.providers.twilio import TwilioProvider
from calls.services import refresh_call

from .helpers import AUTH_TOKEN, BASE_URL, form_data, live_settings, make_call

CALLBACK_FIELDS = {"status_callback", "status_callback_event", "status_callback_method"}


@live_settings
class PlaceCallTests(TestCase):
    """The Twilio client is always replaced: no test makes a network request."""

    def setUp(self):
        patcher = patch("calls.providers.twilio.Client")
        self.create = patcher.start().return_value.calls.create
        self.create.return_value = SimpleNamespace(sid="CA1", status="queued")
        self.addCleanup(patcher.stop)

    def submit(self, **changes):
        self.client.post(reverse("home"), form_data(**changes))
        return Call.objects.get()

    def test_request_sent_to_twilio(self):
        call = self.submit(voice="male", message="Tea & <cake> at 5")
        self.assertEqual((call.provider_call_id, call.simulated), ("CA1", False))
        sent = self.create.call_args.kwargs
        self.assertEqual((sent["to"], sent["from_"]), ("+14155552671", "+14155550100"))
        self.assertEqual(sent["status_callback"], f"{BASE_URL}/webhooks/twilio/calls/{call.pk}/")
        self.assertEqual(set(sent), {"to", "from_", "url", *CALLBACK_FIELDS})
        self.assertTrue(sent["url"].startswith(f"{BASE_URL}/webhooks/twilio/calls/{call.pk}/script/"))
        # Twilio fetches it with a POST and without cookies.
        response = Client(enforce_csrf_checks=True).post(sent["url"].removeprefix(BASE_URL))
        self.assertEqual(response["Content-Type"], "text/xml")
        says = ElementTree.fromstring(response.content).findall("Say")
        self.assertIn("automated call from an A.I. voice", says[0].text)
        self.assertIn("Asha", says[0].text)
        self.assertEqual(says[1].text, "Tea & <cake> at 5")
        self.assertEqual({s.get("voice") for s in says}, {"Polly.Matthew-Neural"})

    def test_script_link_is_private_to_one_call_and_expires(self):
        self.submit()
        path = self.create.call_args.kwargs["url"].removeprefix(BASE_URL)
        other = make_call(provider="twilio", simulated=False)
        call = Call.objects.exclude(pk=other.pk).get()
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.get(path[:-2] + "/").status_code, 404)
        self.assertEqual(self.client.get(path.replace(str(call.pk), str(other.pk))).status_code, 404)
        with patch("django.core.signing.time.time", return_value=time.time() + 16 * 60):
            self.assertEqual(self.client.get(path).status_code, 404)

    @override_settings(PUBLIC_BASE_URL="")
    def test_message_is_sent_directly_without_a_public_address(self):
        self.submit(voice="female")
        self.assertNotIn("url", self.create.call_args.kwargs)
        self.assertIn("Polly.Joanna-Neural", self.create.call_args.kwargs["twiml"])

    def test_longest_message_fits_twilios_limit(self):
        for character in ("&", "ह", "😀"):
            call = make_call(message=character * 500)
            self.assertLessEqual(len(TwilioProvider().build_twiml(call)), 4000)

    def test_refusal_is_recorded_without_leaking_details(self):
        self.create.side_effect = TwilioRestException(400, "/x", msg="secret detail", code=21211)
        call = self.submit()
        self.assertEqual(call.status, "failed")
        self.assertIn("21211", call.error)
        self.assertNotIn("secret", call.error)

    def test_lost_reply_is_unconfirmed_not_failed(self):
        for number, exc in enumerate((ReadTimeout(), TwilioRestException(503, "/x"), ValueError())):
            with self.subTest(repr(exc)):
                Call.objects.all().delete()
                self.create.side_effect = exc
                self.assertEqual(self.submit().status, "unknown")

    def test_callback_that_beats_the_api_reply_is_kept(self):
        def create(**kwargs):
            Call.objects.update(status="ringing", provider_call_id="CA1")
            return SimpleNamespace(sid="CA1", status="queued")

        self.create.side_effect = create
        self.assertEqual(self.submit().status, "ringing")


    def test_api_key_is_preferred_over_the_auth_token(self):
        with patch("calls.providers.twilio.Client") as client:
            TwilioProvider().client(timeout=1)
            self.assertEqual(client.call_args.args, ("ACtest", AUTH_TOKEN))
            with override_settings(TWILIO_API_KEY_SID="SK1", TWILIO_API_KEY_SECRET="s"):
                TwilioProvider().client(timeout=1)
        self.assertEqual(client.call_args.args, ("SK1", "s"))
        self.assertEqual(client.call_args.kwargs["account_sid"], "ACtest")

    def test_no_callback_is_requested_when_none_could_be_received(self):
        for changes in ({"PUBLIC_BASE_URL": ""}, {"TWILIO_AUTH_TOKEN": ""}):
            with self.subTest(changes), override_settings(**changes):
                Call.objects.all().delete()
                self.submit()
                self.assertNotIn("status_callback", self.create.call_args.kwargs)

    def test_trial_refusal_is_explained(self):
        self.create.side_effect = TwilioRestException(400, "/x", code=21219)
        self.assertIn("verified", self.submit().error)


@live_settings
class PollTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        patcher = patch("calls.providers.twilio.Client")
        self.fetch = patcher.start().return_value.calls.return_value.fetch
        self.fetch.return_value = SimpleNamespace(sid="CA1", status="completed", duration="9")
        self.addCleanup(patcher.stop)
        self.call = make_call(provider="twilio", simulated=False, provider_call_id="CA1")

    def refresh(self):
        refresh_call(self.call)
        return self.call.status

    def test_status_is_fetched_without_callbacks(self):
        with override_settings(TWILIO_AUTH_TOKEN=""):
            self.assertEqual(self.refresh(), "completed")
        self.assertEqual(self.call.duration_seconds, 9)

    def test_callbacks_are_trusted_until_they_go_quiet(self):
        self.assertEqual(self.refresh(), "queued")
        self.fetch.assert_not_called()
        self.call.created_at = timezone.now() - timedelta(minutes=3)
        self.assertEqual(self.refresh(), "completed")

    @override_settings(PUBLIC_BASE_URL="")
    def test_twilio_is_not_asked_too_often_and_errors_are_harmless(self):
        self.fetch.side_effect = ReadTimeout()
        self.assertEqual(self.refresh(), "queued")
        self.assertEqual(self.refresh(), "queued")
        self.assertEqual(self.fetch.call_count, 1)


@live_settings
class CallbackTests(TestCase):
    def setUp(self):
        self.call = make_call(provider="twilio", simulated=False, provider_call_id="CA1")
        self.path = reverse("provider-callback", args=["twilio", self.call.pk])

    def post(self, status, *, token=AUTH_TOKEN, path=None, signature=None, **extra):
        path = path or self.path
        params = {"AccountSid": "ACtest", "CallSid": "CA1", "CallStatus": status} | extra
        if signature is None:
            signature = RequestValidator(token).compute_signature(f"{BASE_URL}{path}", params)
        # CSRF checks on, and a different Host, as behind a proxy.
        response = Client(enforce_csrf_checks=True).post(
            path, params, headers={"X-Twilio-Signature": signature}
        )
        self.call.refresh_from_db()
        return response.status_code

    def test_signed_callbacks_update_the_call(self):
        self.assertEqual(self.post("ringing"), 204)
        self.assertEqual(self.call.status, "ringing")
        self.assertEqual(self.post("completed", CallDuration="12"), 204)
        self.assertEqual((self.call.status, self.call.duration_seconds), ("completed", 12))

    def test_unsigned_or_forged_callbacks_are_rejected(self):
        self.assertEqual(self.post("completed", signature=""), 403)
        self.assertEqual(self.post("completed", signature="bogus"), 403)
        self.assertEqual(self.post("completed", token="wrong"), 403)
        self.assertEqual(self.post("completed", AccountSid="ACother"), 403)
        self.assertEqual(self.post("completed", CallSid="CA2"), 403)
        self.assertEqual(self.call.status, "queued")

    def test_signature_from_one_call_does_not_work_on_another(self):
        other = make_call(provider="twilio", simulated=False)
        params = {"AccountSid": "ACtest", "CallSid": "CA1", "CallStatus": "completed"}
        signature = RequestValidator(AUTH_TOKEN).compute_signature(f"{BASE_URL}{self.path}", params)
        path = reverse("provider-callback", args=["twilio", other.pk])
        self.assertEqual(self.post("completed", path=path, signature=signature), 403)

    @override_settings(TWILIO_AUTH_TOKEN="")
    def test_missing_token_rejects_everything(self):
        self.assertEqual(self.post("completed", token=""), 403)

    def test_late_and_unknown_events_do_not_move_status_back(self):
        self.post("completed")
        self.assertEqual(self.post("ringing"), 204)
        self.assertEqual(self.post("failed"), 204)
        self.assertEqual(self.post("something-new"), 204)
        self.assertEqual(self.call.status, "completed")

    def test_unconfirmed_call_recovers(self):
        Call.objects.update(status="unknown", error="No reply", provider_call_id="")
        self.post("ringing")
        self.assertEqual((self.call.status, self.call.error), ("ringing", ""))

    def test_mock_calls_have_no_callback(self):
        call = make_call()
        path = reverse("provider-callback", args=["mock", call.pk])
        self.assertEqual(self.post("completed", path=path), 403)


class ConfigurationCheckTests(TestCase):
    def test_tests_never_see_real_configuration(self):
        self.assertEqual(settings.SETTINGS_MODULE, "heraldly.settings_test")
        self.assertEqual(settings.HERALDLY_PROVIDER, "mock")
        self.assertEqual(settings.TWILIO_AUTH_TOKEN, "")

    def ids(self):
        return {problem.id for problem in check_configuration(None)}

    def test_mock_default_is_clean(self):
        self.assertEqual(self.ids(), set())

    @override_settings(HERALDLY_PROVIDER="twilio", DEBUG=True)
    def test_incomplete_live_setup_is_refused(self):
        self.assertEqual(self.ids(), {"calls.E003", "calls.E005", "calls.E007", "calls.E009", "calls.W001"})
        with self.assertRaisesMessage(ImproperlyConfigured, "DJANGO_DEBUG=false"):
            require_valid_configuration()

    @live_settings
    @override_settings(HERALDLY_ALLOWED_REGIONS=["IN"])
    def test_complete_live_setup_is_clean(self):
        self.assertEqual(self.ids(), set())
        require_valid_configuration()

    @live_settings
    @override_settings(HERALDLY_ALLOWED_REGIONS=["IN"], HERALDLY_ALLOW_PUBLIC_LIVE_CALLS=False)
    def test_public_live_calling_needs_a_go_ahead(self):
        self.assertEqual(self.ids(), {"calls.E007"})

    @live_settings
    @override_settings(HERALDLY_ALLOWED_REGIONS=["IN"])
    def test_public_address_may_be_blank_but_not_insecure(self):
        for url, expected in (("", set()), ("http://x.example", {"calls.E004"})):
            with override_settings(PUBLIC_BASE_URL=url):
                self.assertEqual(self.ids(), expected)

    @live_settings
    @override_settings(HERALDLY_ALLOWED_REGIONS=["IN"], TWILIO_AUTH_TOKEN="")
    def test_api_key_rules(self):
        key = {"TWILIO_API_KEY_SID": "SK1", "TWILIO_API_KEY_SECRET": "s"}
        for changes, expected in (
            (key | {"PUBLIC_BASE_URL": ""}, set()),
            (key, set()),
            (key | {"TWILIO_API_KEY_SECRET": ""}, {"calls.E008"}),
            ({}, {"calls.E009"}),
        ):
            with override_settings(**changes):
                self.assertEqual(self.ids(), expected)

    @override_settings(HERALDLY_PROVIDER="carrier-pigeon", HERALDLY_DEFAULT_REGION="XX")
    def test_typos_are_reported(self):
        self.assertEqual(self.ids(), {"calls.E001", "calls.E002"})
