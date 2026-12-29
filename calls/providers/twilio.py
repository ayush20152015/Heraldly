"""Real calls through Twilio Programmable Voice."""

import logging
import re

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from requests.exceptions import RequestException
from twilio.base.exceptions import (
    TwilioException,
    TwilioRestException,
    TwilioServiceException,
)
from twilio.http.http_client import TwilioHttpClient
from twilio.request_validator import RequestValidator
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse

from calls.script import opening_line

from .base import CallProvider, ProviderError, ProviderUnconfirmed, StatusUpdate

logger = logging.getLogger(__name__)

MAX_TWIML_LENGTH = 4000  # Twilio's limit for TwiML sent inline.
SCRIPT_SALT = "calls.twilio.script"
SCRIPT_SECONDS = 15 * 60  # How long Twilio can fetch what to say.
POLL_SECONDS = 3  # Ask about each call at most this often, however many pages are open.
CALLBACK_GRACE_SECONDS = 120  # How long to trust callbacks before asking instead.
REFUSALS = {
    21219: "This Twilio trial can only call numbers verified in the Twilio Console.",
    21215: "Calls to this country aren't turned on in the Twilio Console.",
}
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

    def uses_callbacks(self):
        # Callbacks are signed with the Auth Token, so without it none could be trusted.
        return bool(settings.PUBLIC_BASE_URL and settings.TWILIO_AUTH_TOKEN)

    def client(self, timeout):
        # An API key is preferred: it can be revoked without changing the account's token.
        if settings.TWILIO_API_KEY_SID:
            username, password = settings.TWILIO_API_KEY_SID, settings.TWILIO_API_KEY_SECRET
        else:
            username, password = settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN
        return Client(
            username,
            password,
            account_sid=settings.TWILIO_ACCOUNT_SID,
            http_client=TwilioHttpClient(timeout=timeout),
        )

    def script_url(self, call):
        token = signing.dumps(str(call.pk), salt=SCRIPT_SALT)
        path = reverse("provider-script", args=[self.name, call.pk, token])
        return f"{settings.PUBLIC_BASE_URL}{path}"

    def get_script(self, call, token):
        try:
            signed_for = signing.loads(token, salt=SCRIPT_SALT, max_age=SCRIPT_SECONDS)
        except signing.BadSignature:
            return None
        return self.build_twiml(call) if signed_for == str(call.pk) else None

    def place_call(self, call):
        if settings.PUBLIC_BASE_URL:
            # Trial accounts accept only a link to the instructions, not the text itself.
            script = {"url": self.script_url(call)}
        else:
            script = {"twiml": self.build_twiml(call)}
            if len(script["twiml"]) > MAX_TWIML_LENGTH:
                raise ProviderError("This message is too long to send. Shorten it and try again.")
        callbacks = {}
        if self.uses_callbacks():
            callbacks = {
                "status_callback": self.callback_url(call),
                "status_callback_event": ["initiated", "ringing", "answered", "completed"],
                "status_callback_method": "POST",
            }
        try:
            result = self.client(timeout=15).calls.create(
                to=call.phone_number,
                from_=settings.TWILIO_FROM_NUMBER,
                **script,
                **callbacks,
            )
        except (TwilioRestException, TwilioServiceException) as exc:
            reason = getattr(exc, "msg", "") or getattr(exc, "detail", "") or ""
            logger.warning(
                "Twilio refused call %s: HTTP %s, code %s: %s",
                call.pk,
                exc.status,
                exc.code,
                re.sub(r"\d{5,}", "<number>", str(reason))[:300],
            )
            if exc.status >= 500:
                raise ProviderUnconfirmed("The phone service had a problem.") from exc
            raise ProviderError(
                REFUSALS.get(
                    exc.code, f"The phone service refused this call (Twilio error {exc.code})."
                )
            ) from exc
        except (RequestException, TwilioException) as exc:
            logger.warning("No usable reply from Twilio for call %s: %s", call.pk, type(exc).__name__)
            raise ProviderUnconfirmed("The phone service didn't reply in time.") from exc
        status = result.status if result.status in STATUSES else "queued"
        return StatusUpdate(status, provider_call_id=result.sid)

    def poll(self, call):
        """Ask Twilio directly when it can't reach us, or has gone quiet."""
        age = (timezone.now() - call.created_at).total_seconds()
        if not call.provider_call_id or (
            self.uses_callbacks() and age < CALLBACK_GRACE_SECONDS
        ):
            return None
        if not cache.add(f"twilio-poll:{call.pk}", True, POLL_SECONDS):
            return None
        try:
            result = self.client(timeout=5).calls(call.provider_call_id).fetch()
        except (RequestException, TwilioException) as exc:
            logger.warning("Couldn't check call %s: %s", call.pk, type(exc).__name__)
            return None
        duration = str(result.duration or "")
        return StatusUpdate(
            result.status,
            provider_call_id=result.sid,
            duration_seconds=int(duration) if duration.isdecimal() else None,
        )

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
