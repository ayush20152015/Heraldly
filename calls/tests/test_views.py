import uuid
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from calls.models import Call

from .helpers import form_data, live_settings, make_call


class PageTests(TestCase):
    def setUp(self):
        self.client.get(reverse("home"))
        self.visitor_id = uuid.UUID(self.client.session["visitor_id"])

    def submit(self, **changes):
        return self.client.post(reverse("home"), form_data(**changes))

    def age(self, call, seconds):
        Call.objects.filter(pk=call.pk).update(
            created_at=timezone.now() - timedelta(seconds=seconds)
        )

    def test_anyone_can_use_it_without_signing_in(self):
        client = Client()
        self.assertContains(client.get(reverse("home")), "Simulate call")
        self.assertContains(client.get(reverse("call-list")), "No calls yet")
        response = client.post(reverse("home"), form_data(), follow=True)
        self.assertContains(response, "Simulated: no phone rang")
        self.assertContains(client.get(reverse("call-list")), "+1 415-555-2671")

    def test_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse("home"), form_data()).status_code, 403)
        self.assertFalse(Call.objects.exists())

    def test_submit_saves_a_labelled_simulated_call(self):
        response = self.submit()
        call = Call.objects.get()
        self.assertRedirects(response, reverse("call-detail", args=[call.pk]))
        self.assertEqual((call.visitor_id, call.phone_number), (self.visitor_id, "+14155552671"))
        self.assertTrue(call.simulated)
        self.assertContains(self.client.get(response.url), "Simulated: no phone rang")

    def test_invalid_form_shows_errors_and_places_nothing(self):
        response = self.submit(phone_number="nope", message="")
        self.assertContains(response, "Enter a phone number", status_code=422)
        self.assertContains(response, "Write the message to speak.", status_code=422)
        self.assertContains(response, 'aria-describedby="id_message_help id_message_error"', status_code=422)
        self.assertFalse(Call.objects.exists())

    def test_same_submission_places_one_call(self):
        data = form_data()
        first = self.client.post(reverse("home"), data)
        second = self.client.post(reverse("home"), data)
        self.assertEqual(first.url, second.url)
        self.assertEqual(Call.objects.count(), 1)

    def test_simulated_call_progresses_to_completed(self):
        self.submit()
        call = Call.objects.get()
        url = reverse("call-status", args=[call.pk])
        for seconds, label in ((2, "Dialling"), (4, "Ringing"), (7, "Speaking"), (60, "Completed")):
            self.age(call, seconds)
            self.assertContains(self.client.get(url), f"<h1>{label}</h1>")
        self.assertContains(self.client.get(url), 'data-final="true"')
        call.refresh_from_db()
        self.assertGreater(call.duration_seconds, 0)

    def test_simulated_failures(self):
        for number, status in (
            ("+14155550001", "busy"),
            ("+14155550002", "no-answer"),
            ("+14155550003", "failed"),
        ):
            call = make_call(self.visitor_id, phone_number=number)
            self.age(call, 60)
            self.client.get(reverse("call-status", args=[call.pk]))
            call.refresh_from_db()
            self.assertEqual(call.status, status)

    @live_settings
    def test_old_simulated_call_stays_labelled_after_going_live(self):
        call = make_call(self.visitor_id)
        response = self.client.get(reverse("call-detail", args=[call.pk]))
        self.assertContains(response, "Simulated: no phone rang")
        self.assertNotContains(response, "Practice mode")

    def test_calls_are_private(self):
        call = make_call()
        for name in ("call-detail", "call-status"):
            self.assertEqual(self.client.get(reverse(name, args=[call.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("call-list")), "415")

    def test_message_is_escaped(self):
        call = make_call(self.visitor_id, message="<script>alert(1)</script>", sender_name="<b>x</b>")
        response = self.client.get(reverse("call-detail", args=[call.pk]))
        self.assertNotContains(response, "<script>alert(1)")
        self.assertNotContains(response, "<b>x</b>")

    @override_settings(HERALDLY_CALLS_PER_VISITOR_PER_HOUR=1)
    def test_visitor_limit(self):
        self.submit()
        response = self.submit(phone_number="+14155552672")
        self.assertContains(response, "hourly call limit", status_code=429)
        self.assertEqual(Call.objects.count(), 1)
        self.age(Call.objects.get(), 3700)
        self.assertEqual(self.submit(phone_number="+14155552672").status_code, 302)

    @override_settings(HERALDLY_CALLS_PER_VISITOR_PER_HOUR=1)
    def test_clearing_cookies_does_not_reset_the_visitor_limit(self):
        self.submit()
        response = Client().post(reverse("home"), form_data(phone_number="+14155552672"))
        self.assertEqual(response.status_code, 429)

    @override_settings(
        HERALDLY_CALLS_PER_VISITOR_PER_HOUR=1, HERALDLY_CLIENT_IP_HEADER="CF-Connecting-IP"
    )
    def test_visitors_behind_a_proxy_are_counted_apart(self):
        codes = [
            self.client.post(
                reverse("home"),
                form_data(phone_number=number),
                headers={"CF-Connecting-IP": address},
            ).status_code
            for number, address in (
                ("+14155552671", "192.0.2.1"),
                ("+14155552672", "192.0.2.2"),
                ("+14155552673", "192.0.2.1"),
            )
        ]
        self.assertEqual(codes, [302, 302, 429])
        self.assertFalse(Call.objects.filter(address_hash__contains="192.0.2").exists())

    @override_settings(HERALDLY_CALLS_PER_NUMBER_PER_DAY=1)
    def test_number_limit_spans_visitors(self):
        make_call()
        self.assertContains(self.submit(), "maximum calls for today", status_code=429)

    @override_settings(HERALDLY_CALLS_TOTAL_PER_DAY=1)
    def test_total_limit(self):
        make_call(phone_number="+14155552679")
        self.assertContains(self.submit(), "daily call limit", status_code=429)

    @live_settings
    @override_settings(HERALDLY_CALLS_TOTAL_PER_DAY=1)
    def test_limit_blocks_before_the_provider_is_reached(self):
        make_call(self.visitor_id, provider="twilio", simulated=False)
        with patch("calls.providers.twilio.Client") as client:
            self.assertEqual(self.submit().status_code, 429)
        client.assert_not_called()
