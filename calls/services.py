"""Placing calls and recording what happened to them."""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Call
from .providers import get_provider
from .providers.base import ProviderError, ProviderUnconfirmed

logger = logging.getLogger(__name__)


class LimitReached(Exception):
    """A calling limit was hit. The message is safe to show to the user."""


def _check_limits(address_hash, phone_number, simulated):
    now = timezone.now()
    # Practice calls and real calls don't use up each other's allowance.
    calls = Call.objects.filter(simulated=simulated)
    day = calls.filter(created_at__gt=now - timedelta(days=1))
    hour = calls.filter(created_at__gt=now - timedelta(hours=1))
    if hour.filter(address_hash=address_hash).count() >= settings.HERALDLY_CALLS_PER_VISITOR_PER_HOUR:
        raise LimitReached("You've reached the hourly call limit. Try again later.")
    if day.filter(phone_number=phone_number).count() >= settings.HERALDLY_CALLS_PER_NUMBER_PER_DAY:
        raise LimitReached("This number has had its maximum calls for today. Try again tomorrow.")
    if day.count() >= settings.HERALDLY_CALLS_TOTAL_PER_DAY:
        raise LimitReached("Heraldly has reached its daily call limit. Try again tomorrow.")


def start_call(
    *, visitor_id, address_hash, submission_id, phone_number, voice, sender_name, message
):
    """Record a call and place it. Returns the existing call for a repeated submission."""
    provider = get_provider()
    # The row is committed before dialling, so it counts towards the limits and
    # exists by the time the first callback arrives.
    with transaction.atomic():
        existing = Call.objects.filter(submission_id=submission_id, visitor_id=visitor_id).first()
        if existing:
            return existing
        _check_limits(address_hash, phone_number, provider.simulated)
        call = Call.objects.create(
            visitor_id=visitor_id,
            address_hash=address_hash,
            submission_id=submission_id,
            phone_number=phone_number,
            voice=voice,
            sender_name=sender_name,
            message=message,
            provider=provider.name,
            simulated=provider.simulated,
        )
    try:
        update = provider.place_call(call)
    except ProviderUnconfirmed as exc:
        _advance(call.pk, Call.Status.UNKNOWN, error=str(exc))
    except ProviderError as exc:
        _advance(call.pk, Call.Status.FAILED, error=str(exc))
    except Exception:
        logger.exception("Unexpected error placing call %s", call.pk)
        _advance(call.pk, Call.Status.UNKNOWN, error="Something went wrong on our side.")
    else:
        apply_update(call.pk, update)
    call.refresh_from_db()
    return call


def apply_update(call_id, update):
    """Record provider news. Returns False if it belongs to a different call."""
    return _advance(
        call_id,
        update.status,
        provider_call_id=update.provider_call_id,
        duration_seconds=update.duration_seconds,
    )


def _advance(call_id, status, *, provider_call_id="", duration_seconds=None, error=""):
    with transaction.atomic():
        call = Call.objects.select_for_update().get(pk=call_id)
        if provider_call_id:
            if call.provider_call_id and call.provider_call_id != provider_call_id:
                return False
            call.provider_call_id = provider_call_id
        rank = Call.STATUS_RANK.get(status)
        if rank is None:
            logger.warning("Ignoring unknown status %r for call %s", status, call_id)
        elif rank > Call.STATUS_RANK[call.status]:
            call.status = status
            call.error = error
            if duration_seconds is not None:
                call.duration_seconds = duration_seconds
        call.save()
    return True


def refresh_call(call):
    """Ask the provider that placed the call for news, if it has any we haven't been sent."""
    if not call.is_final:
        update = get_provider(call.provider).poll(call)
        if update and update.status != call.status:
            apply_update(call.pk, update)
            call.refresh_from_db()
    return call
