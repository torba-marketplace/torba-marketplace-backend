import pytest
from django.contrib.auth import get_user_model

from apps.catalog.models import Location

User = get_user_model()

VALID_EDRPOU = '14360570'
VALID_RNOKPP = '1234567899'
VALID_IBAN = 'UA213223130000026007233566001'


@pytest.fixture
def owner(db):
    return User.objects.create_user(phone='+380501234567', password='Strong-pass-123')


@pytest.fixture
def moderator(db):
    return User.objects.create_superuser(email='moderator@example.com', password='x')


@pytest.fixture
def city(db):
    return Location.objects.create(
        id='kyiv', city_uk='Київ', city_en='Kyiv', region_uk='Київська область',
        region_en='Kyiv region',
    )


@pytest.fixture
def complete_fop(owner, city):
    """Data that passes submit for a ФОП."""
    return {
        'name': 'Квіти Оленки',
        'seller_type': 'fop',
        'contact_name': 'Олена Коваленко',
        'contact_phone': '+380671234567',
        'order_email': 'orders@kvity.ua',
        'city': city,
        'tax_id': VALID_RNOKPP,
        'legal_name': 'ФОП Коваленко Олена Петрівна',
    }
