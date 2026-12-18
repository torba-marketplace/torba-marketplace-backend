import pytest
from django.core.exceptions import ValidationError

from apps.accounts.phone import normalize_phone


@pytest.mark.parametrize(
    'raw',
    ['+380501234567', '+380 50 123 45 67', '380501234567', '0501234567', '(050) 123-45-67'],
)
def test_normalizes_common_formats(raw):
    assert normalize_phone(raw) == '+380501234567'


@pytest.mark.parametrize('raw', ['', 'abc', '+38050123', '+14155552671', '+48501234567'])
def test_rejects_invalid_or_foreign_numbers(raw):
    with pytest.raises(ValidationError):
        normalize_phone(raw)
