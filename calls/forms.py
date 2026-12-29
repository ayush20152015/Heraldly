import re
import unicodedata
import uuid

from django import forms
from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError

from .models import Call
from .phone import normalise_phone_number


def clean_spoken_text(text):
    """Drop control and invisible characters, which speech and XML can't carry."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(
        c for c in text
        if c == "\n" or c in "\u200c\u200d" or unicodedata.category(c) not in {"Cc", "Cf", "Cs", "Cn"}
    ).strip()  # fmt: skip


class CallForm(forms.Form):
    submission_id = forms.UUIDField(widget=forms.HiddenInput)
    phone_number = forms.CharField(
        max_length=40,
        widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel", "autofocus": True}),
        error_messages={"required": "Enter the number to call."},
    )
    voice = forms.ChoiceField(
        choices=Call.Voice.choices,
        widget=forms.RadioSelect,
        error_messages={"required": "Choose a voice."},
    )
    sender_name = forms.CharField(
        label="From",
        max_length=60,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
        error_messages={"required": "Enter who the message is from. It's said on the call."},
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5}),
        error_messages={"required": "Write the message to speak."},
    )

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("initial", {}).setdefault("submission_id", uuid.uuid4)
        kwargs["initial"].setdefault("voice", Call.Voice.FEMALE)
        super().__init__(*args, **kwargs)
        region = settings.HERALDLY_DEFAULT_REGION
        self.fields["phone_number"].help_text = (
            f"Numbers without a country code are treated as {region}."
            if region
            else "Include the country code, such as +1 or +91."
        )
        sender = self.fields["sender_name"]
        if settings.HERALDLY_DEFAULT_SENDER:
            sender.required = False
            sender.widget.attrs["placeholder"] = settings.HERALDLY_DEFAULT_SENDER
        sender.help_text = "Said at the start of the call, so they know who it's from."
        limit = settings.HERALDLY_MAX_MESSAGE_LENGTH
        self.fields["message"].help_text = f"Up to {limit} characters."
        self.fields["message"].widget.attrs["data-limit"] = limit
        for name, field in self.fields.items():
            if name == "submission_id":
                continue
            described = [f"id_{name}_help"] if field.help_text else []
            if self.is_bound and self.errors.get(name):
                described.append(f"id_{name}_error")
            if described:
                field.widget.attrs["aria-describedby"] = " ".join(described)

    def clean_phone_number(self):
        return normalise_phone_number(self.cleaned_data["phone_number"])

    def clean_sender_name(self):
        name = re.sub(r"\s+", " ", clean_spoken_text(self.cleaned_data["sender_name"]))
        name = name or settings.HERALDLY_DEFAULT_SENDER
        if not any(c.isalnum() for c in name):
            raise ValidationError("Enter a name that can be read aloud.")
        return name

    def clean_message(self):
        message = clean_spoken_text(self.cleaned_data["message"])
        if not any(c.isalnum() for c in message):
            raise ValidationError("Write a message that can be read aloud.")
        limit = settings.HERALDLY_MAX_MESSAGE_LENGTH
        if len(message) > limit:
            raise ValidationError(
                f"Keep the message to {limit} characters. It's {len(message)} now."
            )
        return message


class LoginThrottleMixin:
    """Slow down password guessing: signing in is what protects paid calling."""

    MAX_FAILURES = 5
    WINDOW_SECONDS = 15 * 60

    def clean(self):
        username = (self.cleaned_data.get("username") or "").lower()
        address = self.request.META.get("REMOTE_ADDR", "") if self.request else ""
        key = f"login-failures:{uuid.uuid5(uuid.NAMESPACE_URL, f'{address}|{username}')}"
        cache.add(key, 0, self.WINDOW_SECONDS)
        if cache.get(key, 0) >= self.MAX_FAILURES:
            raise ValidationError("Too many attempts. Wait 15 minutes and try again.")
        try:
            cleaned = super().clean()
        except ValidationError:
            try:
                cache.incr(key)
            except ValueError:  # The window ended in between.
                cache.set(key, 1, self.WINDOW_SECONDS)
            raise
        cache.delete(key)
        return cleaned


class ThrottledAuthenticationForm(LoginThrottleMixin, AuthenticationForm):
    pass


class ThrottledAdminAuthenticationForm(LoginThrottleMixin, AdminAuthenticationForm):
    pass
