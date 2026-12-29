"""Telephony providers. To add one, subclass CallProvider and list it in PROVIDERS."""

from django.conf import settings

from .mock import MockProvider
from .twilio import TwilioProvider

PROVIDERS = {provider.name: provider for provider in (MockProvider, TwilioProvider)}


def get_provider(name=None):
    """Return the named provider, or the configured one."""
    return PROVIDERS[name or settings.HERALDLY_PROVIDER]()
