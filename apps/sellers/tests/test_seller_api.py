import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tokens import issue_tokens
from apps.sellers import services
from apps.sellers.models import Shop

from .conftest import VALID_EDRPOU, VALID_IBAN, VALID_RNOKPP

pytestmark = pytest.mark.django_db

User = get_user_model()
PASSWORD = 'Strong-pass-123'


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def buyer():
    return User.objects.create_user(email='buyer@example.com', password=PASSWORD)


def client_for(user=None):
    api = APIClient()
    if user is not None:
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
    return api


def shop_payload(location, **overrides):
    return {
        'name': 'Квіти Оленки', 'seller_type': 'fop', 'contact_name': 'Олена Коваленко',
        'contact_phone': '067 123 45 67', 'order_email': 'Orders@Kvity.ua', 'city': location.id,
        'tax_id': VALID_RNOKPP, 'legal_name': 'ФОП Коваленко Олена Петрівна', **overrides,
    }


# --- POST /seller/shop: buyer becomes a seller ---------------------------------------

def test_buyer_opens_shop_and_gets_new_tokens(buyer, city):
    old_access = issue_tokens(buyer)['access']
    assert AccessToken(old_access)['roles'] == ['buyer']

    response = client_for(buyer).post('/api/seller/shop', shop_payload(city), format='json')
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {'access', 'refresh', 'user', 'shop'}
    assert body['user']['id'] == buyer.id
    assert body['user']['roles'] == ['buyer', 'seller']
    assert AccessToken(body['access'])['roles'] == ['buyer', 'seller']
    assert body['shop']['status'] == 'draft'
    assert body['shop']['slug'] == 'kvity-olenky'
    assert body['shop']['contact_phone'] == '+380671234567'
    assert body['shop']['order_email'] == 'orders@kvity.ua'
    assert body['shop']['missing_for_submit'] == []
    assert User.objects.count() == 1  # no second account


def test_minimal_shop(buyer):
    response = client_for(buyer).post('/api/seller/shop',
                                      {'name': 'Ягоди', 'seller_type': 'individual'},
                                      format='json')
    assert response.status_code == 200
    assert response.json()['shop']['missing_for_submit'] == [
        'contact_name', 'contact_phone', 'order_email', 'city']


def test_open_shop_anonymous_is_401(city):
    assert client_for().post('/api/seller/shop', shop_payload(city),
                             format='json').status_code == 401


def test_second_shop_is_409(buyer, city):
    api = client_for(buyer)
    api.post('/api/seller/shop', shop_payload(city), format='json')
    response = api.post('/api/seller/shop', shop_payload(city, name='Інший'), format='json')
    assert response.status_code == 409
    assert response.json()['error']['code'] == 'shop_exists'


def test_taken_name_is_409(buyer, owner, city):
    services.create_shop(owner, name='Квіти Оленки', seller_type='fop')
    response = client_for(buyer).post('/api/seller/shop',
                                      shop_payload(city, name='КВІТИ  оленки'), format='json')
    assert response.status_code == 409
    error = response.json()['error']
    assert error['code'] == 'shop_name_taken'
    assert error['fields'] == {'name': ['This name is already taken.']}


@pytest.mark.parametrize(('overrides', 'field'), [
    ({'tax_id': '123'}, 'tax_id'),
    ({'tax_id': '1234567890'}, 'tax_id'),          # bad checksum
    ({'seller_type': 'tov'}, 'tax_id'),            # РНОКПП given for ТОВ
    ({'iban': 'UA00 1234'}, 'iban'),
    ({'contact_phone': '+48501234567'}, 'contact_phone'),
    ({'order_email': 'nope'}, 'order_email'),
    ({'city': 'atlantis'}, 'city'),
    ({'seller_type': 'llc'}, 'seller_type'),
    ({'name': '   '}, 'name'),
])
def test_invalid_shop_data_is_400(buyer, city, overrides, field):
    response = client_for(buyer).post('/api/seller/shop', shop_payload(city, **overrides),
                                      format='json')
    assert response.status_code == 400
    error = response.json()['error']
    assert error['code'] == 'validation_error'
    assert field in error['fields']
    assert not Shop.objects.exists()


def test_tov_with_edrpou_and_iban_with_spaces(buyer, city):
    response = client_for(buyer).post('/api/seller/shop', shop_payload(
        city, seller_type='tov', tax_id='1436 0570', legal_name='ТОВ "Квіти"',
        iban='ua21 3223 1300 0002 6007 2335 6600 1'), format='json')
    assert response.status_code == 200
    shop = response.json()['shop']
    assert (shop['tax_id'], shop['iban']) == (VALID_EDRPOU, VALID_IBAN)


def test_status_cannot_be_set_by_seller(buyer, city):
    response = client_for(buyer).post('/api/seller/shop',
                                      shop_payload(city, status='active'), format='json')
    assert response.status_code == 200
    assert response.json()['shop']['status'] == 'draft'


# --- GET /seller/shop/me ------------------------------------------------------------------

def test_my_shop(owner, complete_fop):
    services.create_shop(owner, **complete_fop)
    response = client_for(owner).get('/api/seller/shop/me')
    assert response.status_code == 200
    body = response.json()
    assert body['name'] == 'Квіти Оленки'
    assert body['city'] == 'kyiv'
    assert body['catalog_id'] is None


def test_my_shop_for_buyer_is_403(buyer):
    response = client_for(buyer).get('/api/seller/shop/me')
    assert response.status_code == 403
    assert response.json()['error']['code'] == 'not_a_seller'


def test_my_shop_shows_rejection_reason(owner, complete_fop, moderator):
    shop = services.submit_shop(services.create_shop(owner, **complete_fop), owner)
    services.reject_shop(shop, moderator, 'Юридична назва не збігається з ЄДР')
    body = client_for(owner).get('/api/seller/shop/me').json()
    assert body['status'] == 'draft'
    assert body['moderation_comment'] == 'Юридична назва не збігається з ЄДР'


def test_blocked_seller_still_sees_shop(owner, complete_fop, moderator):
    services.block_shop(services.create_shop(owner, **complete_fop), moderator, 'Fraud')
    body = client_for(owner).get('/api/seller/shop/me').json()
    assert (body['status'], body['moderation_comment']) == ('blocked', 'Fraud')


# --- PATCH /seller/shop ----------------------------------------------------------------

def test_patch_some_fields(owner, complete_fop):
    services.create_shop(owner, **complete_fop)
    response = client_for(owner).patch('/api/seller/shop',
                                       {'contact_phone': '063 123 45 67', 'iban': VALID_IBAN},
                                       format='json')
    assert response.status_code == 200
    body = response.json()
    assert body['contact_phone'] == '+380631234567'
    assert body['iban'] == VALID_IBAN
    assert body['name'] == 'Квіти Оленки'  # untouched


def test_patch_invalid_tax_id_against_existing_type(owner, complete_fop):
    services.create_shop(owner, **complete_fop)
    response = client_for(owner).patch('/api/seller/shop', {'tax_id': VALID_EDRPOU},
                                       format='json')
    assert response.status_code == 400
    assert 'tax_id' in response.json()['error']['fields']


def test_patch_legal_data_while_pending_is_409(owner, complete_fop):
    services.submit_shop(services.create_shop(owner, **complete_fop), owner)
    response = client_for(owner).patch('/api/seller/shop', {'legal_name': 'Інша'},
                                       format='json')
    assert response.status_code == 409
    assert response.json()['error']['code'] == 'shop_under_review'


def test_patch_legal_data_when_active_returns_to_review(owner, complete_fop, moderator):
    shop = services.submit_shop(services.create_shop(owner, **complete_fop), owner)
    services.approve_shop(shop, moderator)
    response = client_for(owner).patch('/api/seller/shop', {'legal_name': 'ФОП Коваленко О.'},
                                       format='json')
    assert response.status_code == 200
    assert response.json()['status'] == 'pending_verification'


def test_patch_blocked_is_403(owner, complete_fop, moderator):
    services.block_shop(services.create_shop(owner, **complete_fop), moderator, 'x')
    response = client_for(owner).patch('/api/seller/shop', {'contact_name': 'X'}, format='json')
    assert response.status_code == 403
    assert response.json()['error']['code'] == 'shop_blocked'


def test_patch_for_buyer_is_403(buyer):
    response = client_for(buyer).patch('/api/seller/shop', {'name': 'X'}, format='json')
    assert response.status_code == 403


def test_patch_cannot_change_status(owner, complete_fop):
    services.create_shop(owner, **complete_fop)
    response = client_for(owner).patch('/api/seller/shop', {'status': 'active'}, format='json')
    assert response.status_code == 200
    assert response.json()['status'] == 'draft'


# --- POST /seller/shop/submit -------------------------------------------------------------

def test_submit(owner, complete_fop):
    services.create_shop(owner, **complete_fop)
    response = client_for(owner).post('/api/seller/shop/submit')
    assert response.status_code == 200
    assert response.json()['status'] == 'pending_verification'


def test_submit_incomplete_is_400_with_fields(owner):
    services.create_shop(owner, name='Shop', seller_type='tov')
    response = client_for(owner).post('/api/seller/shop/submit')
    assert response.status_code == 400
    error = response.json()['error']
    assert error['code'] == 'shop_incomplete'
    assert 'tax_id' in error['fields'] and 'city' in error['fields']


def test_submit_twice_is_409(owner, complete_fop):
    services.create_shop(owner, **complete_fop)
    api = client_for(owner)
    api.post('/api/seller/shop/submit')
    response = api.post('/api/seller/shop/submit')
    assert response.status_code == 409
    assert response.json()['error']['code'] == 'invalid_status'


# --- POST /seller/register ------------------------------------------------------------------

def register_seller(account, shop):
    return client_for().post('/api/seller/register', {'account': account, 'shop': shop},
                             format='json')


def test_register_seller(city):
    response = register_seller({'phone': '050 123 45 67', 'password': PASSWORD,
                                'first_name': 'Олена'}, shop_payload(city))
    assert response.status_code == 201
    body = response.json()
    assert body['user']['roles'] == ['buyer', 'seller']
    assert AccessToken(body['access'])['roles'] == ['buyer', 'seller']
    assert body['shop']['status'] == 'draft'
    user = User.objects.get(phone='+380501234567')
    assert user.shop.name == 'Квіти Оленки'


def test_register_seller_minimal_shop():
    response = register_seller({'email': 's@example.com', 'password': PASSWORD},
                               {'name': 'Ягоди', 'seller_type': 'individual'})
    assert response.status_code == 201


def test_register_seller_existing_account_is_409(buyer, city):
    response = register_seller({'email': 'BUYER@example.com', 'password': PASSWORD},
                               shop_payload(city))
    assert response.status_code == 409
    error = response.json()['error']
    assert error['code'] == 'account_exists'
    assert error['actions'] == ['login', 'reset_password']
    assert not Shop.objects.exists()


def test_register_seller_taken_shop_name_creates_nothing(owner, city):
    services.create_shop(owner, name='Квіти Оленки', seller_type='fop')
    response = register_seller({'email': 'new@example.com', 'password': PASSWORD},
                               shop_payload(city))
    assert response.status_code == 409
    error = response.json()['error']
    assert error['code'] == 'shop_name_taken'
    assert error['fields'] == {'shop': {'name': ['This name is already taken.']}}
    assert not User.objects.filter(email='new@example.com').exists()


def test_register_seller_nested_errors(city):
    response = register_seller({'phone': '123', 'password': PASSWORD},
                               shop_payload(city, seller_type='tov', tax_id='14360571'))
    assert response.status_code == 400
    fields = response.json()['error']['fields']
    assert 'phone' in fields['account']
    assert 'tax_id' in fields['shop']
    assert not User.objects.exists()


def test_register_seller_rolls_back_user_if_shop_fails(city, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError('shop failed')

    monkeypatch.setattr(services, 'create_shop', boom)
    with pytest.raises(RuntimeError):
        register_seller({'email': 'new@example.com', 'password': PASSWORD}, shop_payload(city))
    assert not User.objects.exists()
