"""Simulated calls: nothing is dialled, and status advances with the clock."""

from django.utils import timezone

from calls.script import opening_line

from .base import CallProvider, StatusUpdate

# Like Twilio's magic numbers: the last four digits choose the outcome.
OUTCOMES = {"0001": "busy", "0002": "no-answer", "0003": "failed"}

INITIATED_AT, RINGING_AT, ANSWERED_AT = 1, 3, 6
WORDS_PER_SECOND = 2.5


class MockProvider(CallProvider):
    name = "mock"
    simulated = True

    def place_call(self, call):
        return StatusUpdate("queued", provider_call_id=f"mock-{call.id}")

    def poll(self, call):
        elapsed = (timezone.now() - call.created_at).total_seconds()
        if elapsed < INITIATED_AT:
            return StatusUpdate("queued")
        if elapsed < RINGING_AT:
            return StatusUpdate("initiated")
        if elapsed < ANSWERED_AT:
            return StatusUpdate("ringing")
        outcome = OUTCOMES.get(call.phone_number[-4:])
        if outcome:
            return StatusUpdate(outcome)
        words = len(f"{opening_line(call.sender_name)} {call.message}".split())
        duration = max(3, round(words / WORDS_PER_SECOND))
        if elapsed < ANSWERED_AT + duration:
            return StatusUpdate("in-progress")
        return StatusUpdate("completed", duration_seconds=duration)
