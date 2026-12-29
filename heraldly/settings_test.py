"""Settings for `manage.py test`: ignore .env so tests can never reach a real provider."""

import os
from pathlib import Path

for _name in list(os.environ):
    if _name.startswith(("HERALDLY_", "TWILIO_", "DJANGO_DB", "RENDER")):
        del os.environ[_name]
# Set (not removed) because load_dotenv only fills in names that are missing.
for _line in (Path(__file__).resolve().parent.parent / ".env.example").read_text().splitlines():
    if "=" in _line and not _line.startswith("#"):
        os.environ[_line.split("=", 1)[0]] = _line.split("=", 1)[1]
os.environ["HERALDLY_PROVIDER"] = "mock"

from .settings import *  # noqa: E402,F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
# Look static files up on demand; scanning them for every test client is slow.
WHITENOISE_AUTOREFRESH = True
