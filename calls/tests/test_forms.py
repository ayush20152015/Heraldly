from django.test import SimpleTestCase, override_settings

from calls.forms import CallForm

from .helpers import form_data


class CallFormTests(SimpleTestCase):
    def errors(self, field, **changes):
        return CallForm(form_data(**changes)).errors.get(field, [])

    def cleaned(self, **changes):
        form = CallForm(form_data(**changes))
        self.assertTrue(form.is_valid(), form.errors)
        return form.cleaned_data

    def test_number_is_normalised(self):
        self.assertEqual(self.cleaned()["phone_number"], "+14155552671")
        self.assertEqual(
            self.cleaned(phone_number="+91 98765-43210")["phone_number"], "+919876543210"
        )

    def test_local_number_needs_a_default_region(self):
        self.assertIn("country code", self.errors("phone_number", phone_number="98765 43210")[0])
        with override_settings(HERALDLY_DEFAULT_REGION="IN"):
            self.assertEqual(
                self.cleaned(phone_number="098765 43210")["phone_number"], "+919876543210"
            )

    def test_bad_numbers_are_rejected(self):
        for number in ("", "hello", "+1 23", "+999 12345678", "+1 415 555 2671 ext 5", "911"):
            with self.subTest(number):
                self.assertTrue(self.errors("phone_number", phone_number=number))

    def test_premium_numbers_are_rejected(self):
        self.assertIn("rate", self.errors("phone_number", phone_number="+1 900 234 5678")[0])

    @override_settings(HERALDLY_ALLOWED_REGIONS=["IN"])
    def test_region_allow_list(self):
        self.assertIn("IN", self.errors("phone_number")[0])
        self.cleaned(phone_number="+919876543210")

    def test_voice_must_be_known(self):
        self.assertTrue(self.errors("voice", voice="robot"))
        self.assertTrue(self.errors("voice", voice=""))

    def test_message_limits(self):
        self.cleaned(message="a" * 500)
        self.assertIn("501", self.errors("message", message="a" * 501)[0])
        for blank in ("", "   ", "...", "\u200b"):
            with self.subTest(repr(blank)):
                self.assertTrue(self.errors("message", message=blank))

    def test_control_characters_are_removed_and_scripts_survive(self):
        self.assertEqual(self.cleaned(message="a\x0bb\r\nc")["message"], "ab\nc")
        hindi = "जन्मदिन मुबारक हो, क्\u200dष"
        self.assertEqual(self.cleaned(message=hindi)["message"], hindi)

    def test_sender_required_unless_configured(self):
        self.assertTrue(self.errors("sender_name", sender_name=" "))
        with override_settings(HERALDLY_DEFAULT_SENDER="Acme Clinic"):
            self.assertEqual(self.cleaned(sender_name="")["sender_name"], "Acme Clinic")
            self.assertEqual(self.cleaned(sender_name="Asha")["sender_name"], "Asha")
