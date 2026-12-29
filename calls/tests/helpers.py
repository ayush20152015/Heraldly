import uuid

from django.test import override_settings

from calls.models import Call

AUTH_TOKEN = "test-token"
BASE_URL = "https://heraldly.example"

live_settings = override_settings(
    HERALDLY_PROVIDER="twilio",
    TWILIO_ACCOUNT_SID="ACtest",
    TWILIO_AUTH_TOKEN=AUTH_TOKEN,
    TWILIO_FROM_NUMBER="+14155550100",
    PUBLIC_BASE_URL=BASE_URL,
    HERALDLY_ALLOW_PUBLIC_LIVE_CALLS=True,
)


def form_data(**changes):
    return {
        "submission_id": str(uuid.uuid4()),
        "phone_number": "+1 415 555 2671",
        "voice": "female",
        "sender_name": "Asha",
        "message": "Happy birthday!",
    } | changes


def make_call(visitor_id=None, **changes):
    values = {
        "submission_id": uuid.uuid4(),
        "address_hash": "someone-else",
        "phone_number": "+14155552671",
        "voice": "female",
        "sender_name": "Asha",
        "message": "Happy birthday!",
        "provider": "mock",
        "simulated": True,
    } | changes
    return Call.objects.create(visitor_id=visitor_id or uuid.uuid4(), **values)
