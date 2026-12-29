"""Start-up checks, so a half-configured live setup fails loudly instead of mid-call."""

from urllib.parse import urlsplit

import phonenumbers
from django.conf import settings
from django.core.checks import Error, Warning, register
from django.core.exceptions import ImproperlyConfigured

from .providers import PROVIDERS


@register()
def check_configuration(app_configs, **kwargs):
    problems = []

    def error(number, message):
        problems.append(Error(message, id=f"calls.E{number:03}"))

    if settings.HERALDLY_PROVIDER not in PROVIDERS:
        error(1, f"HERALDLY_PROVIDER must be one of: {', '.join(PROVIDERS)}.")

    regions = list(settings.HERALDLY_ALLOWED_REGIONS)
    if settings.HERALDLY_DEFAULT_REGION:
        regions.append(settings.HERALDLY_DEFAULT_REGION)
    unknown = sorted(set(regions) - phonenumbers.SUPPORTED_REGIONS)
    if unknown:
        error(2, f"Unknown region codes: {', '.join(unknown)}. Use codes such as IN or US.")

    if settings.HERALDLY_PROVIDER == "twilio":
        for name in ("TWILIO_ACCOUNT_SID", "TWILIO_FROM_NUMBER"):
            if not getattr(settings, name):
                error(3, f"{name} is required when HERALDLY_PROVIDER=twilio.")
        key = (settings.TWILIO_API_KEY_SID, settings.TWILIO_API_KEY_SECRET)
        if any(key) and not all(key):
            error(8, "Set both TWILIO_API_KEY_SID and TWILIO_API_KEY_SECRET, or neither.")
        elif not any(key) and not settings.TWILIO_AUTH_TOKEN:
            error(9, "Set a Twilio API key (SID and secret), or TWILIO_AUTH_TOKEN.")
        url = urlsplit(settings.PUBLIC_BASE_URL)
        if settings.PUBLIC_BASE_URL and (
            url.scheme != "https" or not url.hostname or url.path
        ):
            error(4, "PUBLIC_BASE_URL must be blank, or an https address without a path.")
        if settings.DEBUG:
            error(5, "Live calling needs DJANGO_DEBUG=false.")
        if not settings.HERALDLY_ALLOW_PUBLIC_LIVE_CALLS:
            error(
                7,
                "There is no sign-in, so anyone could place real, billed calls. "
                "Set HERALDLY_ALLOW_PUBLIC_LIVE_CALLS=true to accept that.",
            )
        if settings.DATABASE_IS_TEMPORARY and not settings.HERALDLY_ALLOW_TEMPORARY_DATABASE:
            # Call limits count saved calls, so losing them would reset the limits.
            error(
                6,
                "Restarts would erase saved calls and reset the call limits. Set DJANGO_DB_PATH "
                "to a disk path, or HERALDLY_ALLOW_TEMPORARY_DATABASE=true to accept that.",
            )
        if not settings.HERALDLY_ALLOWED_REGIONS:
            problems.append(
                Warning(
                    "Live calling can reach every country. Set HERALDLY_ALLOWED_REGIONS "
                    "to limit toll fraud.",
                    id="calls.W001",
                )
            )
    return problems


def require_valid_configuration():
    """Stop a web server from starting on errors; only manage.py runs checks by itself."""
    errors = [p.msg for p in check_configuration(None) if isinstance(p, Error)]
    if errors:
        raise ImproperlyConfigured(" ".join(errors))
