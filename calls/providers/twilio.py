"""Real calls through Twilio Programmable Voice."""

import logging

from django.conf import settings
from django.urls import reverse
from requests.exceptions import RequestException
from twilio.base.exceptions import TwilioException, TwilioRestException
from twilio.http.http_client import TwilioHttpClient
from twilio.request_validator import RequestValidator
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse

from calls.script import opening_line

from .base import CallProvider, ProviderError, ProviderUnconfirmed, StatusUpdate

logger = logging.getLogger(__name__)

MAX_TWIML_LENGTH = 4000  # Twilio's limit for TwiML sent inline.
STATUSES = {
    "queued", "initiated", "ringing", "in-progress",
    "completed", "busy", "failed", "no-answer", "canceled",
}  # fmt: skip


class TwilioProvider(CallProvider):
    name = "twilio"

    def build_twiml(self, call):
        voice = {
            "voice": settings.HERALDLY_VOICES[call.voice],
            "language": settings.HERALDLY_VOICE_LANGUAGE,
        }
        response = VoiceResponse()
        response.pause(length=1)
        response.say(opening_line(call.sender_name), **voice)
        response.pause(length=1)
        response.say(call.message, **voice)
        return str(response)

    def callback_url(self, call):
        # Built from settings, never from the request, so that it matches what
        # Twilio signs whatever proxy sits in front of the app.
        path = reverse("provider-callback", args=[self.name, call.pk])
        return f"{settings.PUBLIC_BASE_URL}{path}"

    def place_call(self, call):
        twiml = self.build_twiml(call)
        if len(twiml) > MAX_TWIML_LENGTH:
            raise ProviderError("This message is too long to send. Shorten it and try again.")
        try:
            client = Client(
                settings.TWILIO_ACCOUNT_SID,
                settings.TWILIO_AUTH_TOKEN,
                http_client=TwilioHttpClient(timeout=15),
            )
            result = client.calls.create(
                to=call.phone_number,
                from_=settings.TWILIO_FROM_NUMBER,
                twiml=twiml,
                timeout=30,
                status_callback=self.callback_url(call),
                status_callback_event=["initiated", "ringing", "answered", "completed"],
                status_callback_method="POST",
            )
        except TwilioRestException as exc:
            logger.warning("Twilio refused call %s: HTTP %s, code %s", call.pk, exc.status, exc.code)
            if exc.status >= 500:
                raise ProviderUnconfirmed("The phone service had a problem.") from exc
            raise ProviderError(
                f"The phone service refused this call (Twilio error {exc.code})."
            ) from exc
        except (RequestException, TwilioException) as exc:
            logger.warning("No usable reply from Twilio for call %s: %s", call.pk, type(exc).__name__)
            raise ProviderUnconfirmed("The phone service didn't reply in time.") from exc
        status = result.status if result.status in STATUSES else "queued"
        return StatusUpdate(status, provider_call_id=result.sid)

    def parse_callback(self, request):
        if not settings.TWILIO_AUTH_TOKEN or not settings.PUBLIC_BASE_URL:
            return None
        valid = RequestValidator(settings.TWILIO_AUTH_TOKEN).validate(
            f"{settings.PUBLIC_BASE_URL}{request.get_full_path()}",
            request.POST,
            request.headers.get("X-Twilio-Signature", ""),
        )
        if not valid or request.POST.get("AccountSid") != settings.TWILIO_ACCOUNT_SID:
            return None
        duration = request.POST.get("CallDuration", "")
        return StatusUpdate(
            request.POST.get("CallStatus", ""),
            provider_call_id=request.POST.get("CallSid", ""),
            duration_seconds=int(duration) if duration.isdecimal() else None,
        )
