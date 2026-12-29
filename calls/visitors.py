"""Telling visitors apart without accounts."""

import uuid

from django.conf import settings
from django.utils.crypto import salted_hmac

SESSION_KEY = "visitor_id"


def get_visitor_id(request, create=False):
    """Return this browser's random ID, or None if it has none yet."""
    value = request.session.get(SESSION_KEY)
    if value is None and create:
        value = request.session[SESSION_KEY] = str(uuid.uuid4())
    return uuid.UUID(value) if value else None


def get_address_hash(request):
    """Return a keyed hash of the visitor's address, so the address isn't stored."""
    header = settings.HERALDLY_CLIENT_IP_HEADER
    address = (header and request.headers.get(header)) or request.META.get("REMOTE_ADDR", "")
    return salted_hmac("calls.visitors", address.strip(), algorithm="sha256").hexdigest()
