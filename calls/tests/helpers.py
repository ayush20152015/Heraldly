import uuid

from django.contrib.auth import get_user_model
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
)


def make_user(username="asha"):
    return get_user_model().objects.create_user(username, password="test-only-pass-91")


def form_data(**changes):
    return {
        "submission_id": str(uuid.uuid4()),
        "phone_number": "+1 415 555 2671",
        "voice": "female",
        "sender_name": "Asha",
        "message": "Happy birthday!",
    } | changes


def make_call(user, **changes):
    values = {
        "submission_id": uuid.uuid4(),
        "phone_number": "+14155552671",
        "voice": "female",
        "sender_name": "Asha",
        "message": "Happy birthday!",
        "provider": "mock",
        "simulated": True,
    } | changes
    return Call.objects.create(user=user, **values)
