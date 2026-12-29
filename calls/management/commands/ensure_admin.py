import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Create the admin account from HERALDLY_ADMIN_USERNAME and HERALDLY_ADMIN_PASSWORD "
        "if it doesn't exist. Never changes an existing account."
    )

    def handle(self, *args, **options):
        username = os.environ.get("HERALDLY_ADMIN_USERNAME", "").strip()
        password = os.environ.get("HERALDLY_ADMIN_PASSWORD", "")
        if not username or not password:
            raise CommandError("Set HERALDLY_ADMIN_USERNAME and HERALDLY_ADMIN_PASSWORD.")
        users = get_user_model().objects
        if users.filter(username=username).exists():
            self.stdout.write("Admin account already exists.")
            return
        users.create_superuser(username, password=password)
        self.stdout.write("Admin account created.")
