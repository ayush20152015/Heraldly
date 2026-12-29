from abc import ABC, abstractmethod
from dataclasses import dataclass


class ProviderError(Exception):
    """The provider refused the call. The message is safe to show to the user."""


class ProviderUnconfirmed(ProviderError):
    """The request may or may not have reached the provider, so it must not be retried."""


@dataclass(frozen=True)
class StatusUpdate:
    status: str
    provider_call_id: str = ""
    duration_seconds: int | None = None


class CallProvider(ABC):
    name: str
    # True when no phone actually rings. The UI labels such calls.
    simulated = False

    @abstractmethod
    def place_call(self, call) -> StatusUpdate:
        """Start the call. Raise ProviderError or ProviderUnconfirmed on failure."""

    def poll(self, call) -> StatusUpdate | None:
        """Return news about a call when callbacks can't be relied on."""
        return None

    def get_script(self, call, token) -> str | None:
        """Return the call instructions as XML, or None unless the token allows it."""
        return None

    def parse_callback(self, request) -> StatusUpdate | None:
        """Turn a callback into an update, or return None unless it is authentic."""
        return None
