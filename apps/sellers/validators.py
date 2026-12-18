"""Ukrainian business identifiers: format and checksum validation.

* ЄДРПОУ — 8-digit code of a legal entity (ТОВ);
* РНОКПП (ІПН) — 10-digit taxpayer number of a person (ФОП, private seller);
* IBAN — UA + 2 check digits + 6-digit bank code + 19-digit account (29 chars).
"""

from __future__ import annotations

import re

from django.core.exceptions import ValidationError

EDRPOU_INVALID = 'ЄДРПОУ must be 8 digits with a valid check digit.'
RNOKPP_INVALID = 'РНОКПП (ІПН) must be 10 digits with a valid check digit.'
IBAN_INVALID = 'IBAN must be UA followed by 27 digits, with valid check digits.'


def normalize_digits(value: str | None) -> str:
    return re.sub(r'[\s-]', '', value or '')


def normalize_iban(value: str | None) -> str:
    return re.sub(r'\s', '', value or '').upper()


def is_valid_edrpou(code: str) -> bool:
    if not re.fullmatch(r'\d{8}', code):
        return False
    digits = [int(c) for c in code]
    number = int(code)
    weights = [7, 1, 2, 3, 4, 5, 6] if 30000000 <= number <= 60000000 else [1, 2, 3, 4, 5, 6, 7]
    remainder = sum(d * w for d, w in zip(digits, weights)) % 11
    if remainder >= 10:
        remainder = sum(d * (w + 2) for d, w in zip(digits, weights)) % 11
        if remainder >= 10:
            remainder = 0
    return remainder == digits[7]


def is_valid_rnokpp(code: str) -> bool:
    if not re.fullmatch(r'\d{10}', code):
        return False
    digits = [int(c) for c in code]
    weights = [-1, 5, 7, 9, 4, 6, 10, 5, 7]
    checksum = sum(d * w for d, w in zip(digits, weights)) % 11 % 10
    return checksum == digits[9]


def is_valid_iban_ua(iban: str) -> bool:
    if not re.fullmatch(r'UA\d{27}', iban):
        return False
    rearranged = iban[4:] + iban[:4]
    numeric = ''.join(str(int(c, 36)) for c in rearranged)  # U→30, A→10
    return int(numeric) % 97 == 1


def validate_edrpou(value: str) -> None:
    if not is_valid_edrpou(value):
        raise ValidationError(EDRPOU_INVALID, code='invalid_edrpou')


def validate_rnokpp(value: str) -> None:
    if not is_valid_rnokpp(value):
        raise ValidationError(RNOKPP_INVALID, code='invalid_rnokpp')


def validate_iban_ua(value: str) -> None:
    if not is_valid_iban_ua(value):
        raise ValidationError(IBAN_INVALID, code='invalid_iban')
