"""Django settings. Everything that varies or is secret comes from the environment."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name, default=""):
    """Return a stripped value; blank counts as unset, as in .env.example."""
    return os.environ.get(name, "").strip() or default


def env_bool(name, default=False):
    value = env(name).lower()
    return value in {"1", "true", "yes", "on"} if value else default


def env_int(name, default):
    value = env(name)
    if not value:
        return default
    if not value.isdecimal() or int(value) < 1:
        raise ImproperlyConfigured(f"{name} must be a whole number of 1 or more.")
    return int(value)


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG")
SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Set DJANGO_SECRET_KEY, or copy .env.example to .env for local use."
        )
    SECRET_KEY = "local-development-only-not-a-secret"

# --- Heraldly ---
HERALDLY_PROVIDER = env("HERALDLY_PROVIDER", "mock").lower()
HERALDLY_DEFAULT_REGION = env("HERALDLY_DEFAULT_REGION").upper() or None
HERALDLY_ALLOWED_REGIONS = [r.upper() for r in env_list("HERALDLY_ALLOWED_REGIONS")]
HERALDLY_DEFAULT_SENDER = env("HERALDLY_DEFAULT_SENDER")
HERALDLY_MAX_MESSAGE_LENGTH = env_int("HERALDLY_MAX_MESSAGE_LENGTH", 500)
HERALDLY_VOICE_LANGUAGE = env("HERALDLY_VOICE_LANGUAGE", "en-US")
HERALDLY_VOICES = {
    "male": env("HERALDLY_VOICE_MALE", "Polly.Matthew-Neural"),
    "female": env("HERALDLY_VOICE_FEMALE", "Polly.Joanna-Neural"),
}
HERALDLY_CALLS_PER_USER_PER_HOUR = env_int("HERALDLY_CALLS_PER_USER_PER_HOUR", 10)
HERALDLY_CALLS_PER_NUMBER_PER_DAY = env_int("HERALDLY_CALLS_PER_NUMBER_PER_DAY", 3)
HERALDLY_CALLS_TOTAL_PER_DAY = env_int("HERALDLY_CALLS_TOTAL_PER_DAY", 100)

TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN")
TWILIO_FROM_NUMBER = env("TWILIO_FROM_NUMBER")
# Render provides RENDER_EXTERNAL_URL, so it needs no setting there.
PUBLIC_BASE_URL = (env("PUBLIC_BASE_URL") or env("RENDER_EXTERNAL_URL")).rstrip("/")

# --- Hosts and transport ---
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = []
_public = urlsplit(PUBLIC_BASE_URL)
if _public.scheme and _public.hostname:
    ALLOWED_HOSTS.append(_public.hostname)
    CSRF_TRUSTED_ORIGINS.append(f"{_public.scheme}://{_public.netloc}")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = _public.scheme == "https"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "calls",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "heraldly.urls"
WSGI_APPLICATION = "heraldly.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "calls.context_processors.calling_mode",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": env("DJANGO_DB_PATH", str(BASE_DIR / "db.sqlite3")),
        # IMMEDIATE takes the write lock when a transaction starts, so the
        # "count recent calls, then add one" limit check cannot race.
        "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 10},
    }
}
# Render wipes the project folder on every restart. Only a path on an attached
# disk, set with DJANGO_DB_PATH, survives.
DATABASE_IS_TEMPORARY = env_bool("RENDER") and not env("DJANGO_DB_PATH")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# Serve static files straight from the apps, so no collectstatic step is needed.
WHITENOISE_USE_FINDERS = True
