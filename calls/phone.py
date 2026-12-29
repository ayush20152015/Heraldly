"""Phone number parsing and the rules about which numbers may be called."""

import phonenumbers
from django.conf import settings
from django.core.exceptions import ValidationError
from phonenumbers import PhoneNumberFormat, PhoneNumberType

BLOCKED_TYPES = {
    PhoneNumberType.PREMIUM_RATE,
    PhoneNumberType.SHARED_COST,
    PhoneNumberType.UAN,
    PhoneNumberType.PAGER,
}


def normalise_phone_number(raw):
    """Return `raw` in E.164 form (+14155550123) or raise ValidationError."""
    region = settings.HERALDLY_DEFAULT_REGION
    try:
        number = phonenumbers.parse(raw, region)
    except phonenumbers.NumberParseException as exc:
        if exc.error_type == phonenumbers.NumberParseException.INVALID_COUNTRY_CODE and not (
            raw.strip().startswith("+")
        ):
            raise ValidationError("Start with + and the country code, for example +1 or +91.")
        raise ValidationError("Enter a phone number, including its country code.")
    if number.extension:
        raise ValidationError("Extensions aren't supported. Enter a direct number.")
    if not phonenumbers.is_valid_number(number):
        raise ValidationError("That doesn't look like a real phone number. Check the digits.")
    if phonenumbers.number_type(number) in BLOCKED_TYPES:
        raise ValidationError("Premium-rate and special-rate numbers can't be called.")
    allowed = settings.HERALDLY_ALLOWED_REGIONS
    if allowed and phonenumbers.region_code_for_number(number) not in allowed:
        raise ValidationError(f"Calls can only go to these countries: {', '.join(allowed)}.")
    return phonenumbers.format_number(number, PhoneNumberFormat.E164)


def display_phone_number(e164):
    try:
        number = phonenumbers.parse(e164)
    except phonenumbers.NumberParseException:
        return e164
    return phonenumbers.format_number(number, PhoneNumberFormat.INTERNATIONAL)
