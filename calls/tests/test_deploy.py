from django.test import TestCase, override_settings

from calls.checks import check_configuration

from .helpers import live_settings


class TemporaryStorageTests(TestCase):
    def ids(self):
        return {problem.id for problem in check_configuration(None)}

    @live_settings
    @override_settings(DATABASE_IS_TEMPORARY=True, HERALDLY_ALLOWED_REGIONS=["IN"])
    def test_live_calling_is_refused(self):
        self.assertEqual(self.ids(), {"calls.E006"})

    @override_settings(DATABASE_IS_TEMPORARY=True)
    def test_practice_mode_is_allowed(self):
        self.assertEqual(self.ids(), set())
