"""Ukrainian phone numbers: validation and normalization to E.164 (+380XXXXXXXXX)."""

from __future__ import annotations

import phonenumbers
from django.core.exceptions import ValidationError

PHONE_INVALID = 'Enter a valid Ukrainian phone number, e.g. +380501234567.'


def normalize_phone(value: str) -> str:
    """Return the number as ``+380XXXXXXXXX`` or raise ``ValidationError``.

    Accepts the usual ways people type it: ``+380 50 123 45 67``,
    ``380501234567``, ``0501234567``, ``(050) 123-45-67``.
    """
    raw = (value or '').strip()
    if raw.startswith('380'):
        raw = '+' + raw
    try:
        number = phonenumbers.parse(raw, 'UA')
    except phonenumbers.NumberParseException:
        raise ValidationError(PHONE_INVALID, code='invalid_phone') from None
    if number.country_code != 380 or not phonenumbers.is_valid_number(number):
        raise ValidationError(PHONE_INVALID, code='invalid_phone')
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def validate_phone(value: str) -> None:
    """Model-field validator: the stored value must already be normalized."""
    if normalize_phone(value) != value:
        raise ValidationError(PHONE_INVALID, code='invalid_phone')
