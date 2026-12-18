import pytest

from apps.sellers.slugs import make_slug, transliterate, unique_slug
from apps.sellers.validators import (
    is_valid_edrpou,
    is_valid_iban_ua,
    is_valid_rnokpp,
    normalize_digits,
    normalize_iban,
)


# Real ЄДРПОУ codes of well-known companies, both weight schemes.
@pytest.mark.parametrize('code', ['14360570', '21560045', '20077720', '31316718'])
def test_valid_edrpou(code):
    assert is_valid_edrpou(code)


@pytest.mark.parametrize('code', ['14360571', '1436057', '143605700', 'abcdefgh', ''])
def test_invalid_edrpou(code):
    assert not is_valid_edrpou(code)


def test_valid_rnokpp():
    assert is_valid_rnokpp('1234567899')


@pytest.mark.parametrize('code', ['1234567890', '123456789', '12345678999', '12345678ab'])
def test_invalid_rnokpp(code):
    assert not is_valid_rnokpp(code)


def test_valid_iban():
    assert is_valid_iban_ua('UA213223130000026007233566001')


@pytest.mark.parametrize('iban', [
    'UA213223130000026007233566002',  # wrong check digits
    'DE89370400440532013000',          # valid, but not Ukrainian
    'UA2132231300000260072335660',     # too short
    'ua213223130000026007233566001',   # must be normalized first
])
def test_invalid_iban(iban):
    assert not is_valid_iban_ua(iban)


def test_normalizers():
    assert normalize_iban(' ua21 3223 1300 0002 6007 2335 6600 1 ') == 'UA213223130000026007233566001'
    assert normalize_digits('1436-0570 ') == '14360570'


@pytest.mark.parametrize(('name', 'slug'), [
    ('Квіти Оленки', 'kvity-olenky'),
    ('Згорани', 'zghorany'),
    ('Їжак і Ялинка', 'yizhak-i-yalynka'),
    ('Щастя & Юність', 'shchastia-yunist'),
    ('Ольга’s shop', 'olhas-shop'),
    ('ТОВ "Гарні Речі"', 'tov-harni-rechi'),
    ('!!!', 'shop'),
])
def test_make_slug(name, slug):
    assert make_slug(name) == slug


def test_transliteration_keeps_latin_and_digits():
    assert transliterate('Shop 24/7') == 'Shop 24/7'


def test_unique_slug_adds_number():
    taken = {'kvity', 'kvity-2'}
    assert unique_slug('Квіти', taken.__contains__) == 'kvity-3'


def test_unique_slug_respects_max_length():
    slug = unique_slug('а' * 200, lambda s: not s.endswith('-2'))
    assert len(slug) <= 80 and slug.endswith('-2')
