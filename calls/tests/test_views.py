from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from calls.models import Call

from .helpers import form_data, live_settings, make_call, make_user


class PageTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def submit(self, **changes):
        return self.client.post(reverse("home"), form_data(**changes))

    def age(self, call, seconds):
        Call.objects.filter(pk=call.pk).update(
            created_at=timezone.now() - timedelta(seconds=seconds)
        )

    def test_every_page_needs_sign_in(self):
        call = make_call(self.user)
        for url in (
            reverse("home"),
            reverse("call-list"),
            reverse("call-detail", args=[call.pk]),
            reverse("call-status", args=[call.pk]),
        ):
            with self.subTest(url):
                response = Client().get(url)
                self.assertRedirects(response, f"{reverse('login')}?next={url}")
        Client().post(reverse("home"), form_data())
        self.assertEqual(Call.objects.count(), 1)

    def test_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(reverse("home"), form_data()).status_code, 403)
        self.assertFalse(Call.objects.exists())

    def test_submit_saves_a_labelled_simulated_call(self):
        response = self.submit()
        call = Call.objects.get()
        self.assertRedirects(response, reverse("call-detail", args=[call.pk]))
        self.assertEqual((call.user, call.phone_number), (self.user, "+14155552671"))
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
            call = make_call(self.user, phone_number=number)
            self.age(call, 60)
            self.client.get(reverse("call-status", args=[call.pk]))
            call.refresh_from_db()
            self.assertEqual(call.status, status)

    @live_settings
    def test_old_simulated_call_stays_labelled_after_going_live(self):
        call = make_call(self.user)
        response = self.client.get(reverse("call-detail", args=[call.pk]))
        self.assertContains(response, "Simulated: no phone rang")
        self.assertNotContains(response, "Practice mode")

    def test_calls_are_private(self):
        call = make_call(make_user("other"))
        for name in ("call-detail", "call-status"):
            self.assertEqual(self.client.get(reverse(name, args=[call.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("call-list")), "415")

    def test_message_is_escaped(self):
        call = make_call(self.user, message="<script>alert(1)</script>", sender_name="<b>x</b>")
        response = self.client.get(reverse("call-detail", args=[call.pk]))
        self.assertNotContains(response, "<script>alert(1)")
        self.assertNotContains(response, "<b>x</b>")

    @override_settings(HERALDLY_CALLS_PER_USER_PER_HOUR=1)
    def test_user_limit(self):
        self.submit()
        response = self.submit(phone_number="+14155552672")
        self.assertContains(response, "hourly call limit", status_code=429)
        self.assertEqual(Call.objects.count(), 1)
        self.age(Call.objects.get(), 3700)
        self.assertEqual(self.submit(phone_number="+14155552672").status_code, 302)

    @override_settings(HERALDLY_CALLS_PER_NUMBER_PER_DAY=1)
    def test_number_limit_spans_users(self):
        make_call(make_user("other"))
        self.assertContains(self.submit(), "maximum calls for today", status_code=429)

    @override_settings(HERALDLY_CALLS_TOTAL_PER_DAY=1)
    def test_total_limit(self):
        make_call(make_user("other"), phone_number="+14155552679")
        self.assertContains(self.submit(), "daily call limit", status_code=429)

    @live_settings
    @override_settings(HERALDLY_CALLS_TOTAL_PER_DAY=1)
    def test_limit_blocks_before_the_provider_is_reached(self):
        make_call(self.user, provider="twilio", simulated=False)
        with patch("calls.providers.twilio.Client") as client:
            self.assertEqual(self.submit().status_code, 429)
        client.assert_not_called()


class LoginThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        make_user()

    def test_repeated_failures_block_even_the_right_password(self):
        for page in ("login", "admin:login"):
            with self.subTest(page):
                cache.clear()
                url = reverse(page)
                for _ in range(5):
                    self.client.post(url, {"username": "asha", "password": "wrong"})
                response = self.client.post(
                    url, {"username": "asha", "password": "test-only-pass-91"}
                )
                self.assertContains(response, "Too many attempts")

    def test_correct_password_signs_in(self):
        response = self.client.post(
            reverse("login"), {"username": "asha", "password": "test-only-pass-91"}
        )
        self.assertRedirects(response, reverse("home"))
