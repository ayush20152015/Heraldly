import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import authenticate, get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from calls.checks import check_configuration

from .helpers import live_settings

ADMIN = {"HERALDLY_ADMIN_USERNAME": "boss", "HERALDLY_ADMIN_PASSWORD": "test-only-pass-91"}


class EnsureAdminTests(TestCase):
    def run_command(self, **env):
        with patch.dict(os.environ, env):
            call_command("ensure_admin", stdout=StringIO())

    def test_creates_the_account_once_and_keeps_later_changes(self):
        self.run_command(**ADMIN)
        user = authenticate(username="boss", password="test-only-pass-91")
        self.assertTrue(user.is_superuser)
        user.set_password("changed-by-hand-5")
        user.save()
        self.run_command(**ADMIN)
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertTrue(authenticate(username="boss", password="changed-by-hand-5"))

    def test_refuses_blank_credentials(self):
        with self.assertRaises(CommandError):
            self.run_command(**ADMIN | {"HERALDLY_ADMIN_PASSWORD": ""})
        self.assertFalse(get_user_model().objects.exists())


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
