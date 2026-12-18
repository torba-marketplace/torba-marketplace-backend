"""Acceptance criteria of the task "Seller registration and shop profile"."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tokens import issue_tokens
from apps.sellers import services
from apps.sellers.models import Shop

pytestmark = pytest.mark.django_db

User = get_user_model()
PASSWORD = 'Strong-pass-123'


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def authed(user):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
    return api


def test_scenario_1_new_seller_registration(city):
    """Register as a seller → user with roles [buyer, seller] and a draft shop (201)."""
    response = APIClient().post('/api/seller/register', {
        'account': {'phone': '+380501234567', 'password': PASSWORD},
        'shop': {'name': 'Квіти Оленки', 'seller_type': 'fop', 'city': city.id},
    }, format='json')
    assert response.status_code == 201
    body = response.json()
    assert body['user']['roles'] == ['buyer', 'seller']
    assert body['shop']['status'] == 'draft'
    assert Shop.objects.get().owner.phone == '+380501234567'


def test_scenario_2_buyer_becomes_seller():
    """A buyer creates a shop → seller role added, new JWT with the role (200)."""
    buyer = User.objects.create_user(email='buyer@example.com', password=PASSWORD)
    response = authed(buyer).post('/api/seller/shop',
                                  {'name': 'Ягоди', 'seller_type': 'individual'}, format='json')
    assert response.status_code == 200
    body = response.json()
    assert AccessToken(body['access'])['roles'] == ['buyer', 'seller']
    assert body['user']['id'] == buyer.id
    assert User.objects.count() == 1


@pytest.mark.parametrize(('shop', 'status', 'code'), [
    ({'name': 'ТОВ Квіти', 'seller_type': 'tov', 'tax_id': '14360571'}, 400, 'validation_error'),
    ({'name': 'ФОП', 'seller_type': 'fop', 'tax_id': '1234567890'}, 400, 'validation_error'),
    ({'name': 'квіти оленки', 'seller_type': 'fop'}, 409, 'shop_name_taken'),
])
def test_scenario_3_legal_data_validation(owner, shop, status, code):
    """Wrong ЄДРПОУ/РНОКПП → 400, taken shop name → 409, with a clear hint."""
    services.create_shop(owner, name='Квіти Оленки', seller_type='fop')
    buyer = User.objects.create_user(email='buyer@example.com', password=PASSWORD)
    response = authed(buyer).post('/api/seller/shop', shop, format='json')
    assert response.status_code == status
    error = response.json()['error']
    assert error['code'] == code
    assert error['fields']  # tells the frontend which field to fix


@pytest.mark.parametrize(('method', 'url'), [
    ('get', '/api/seller/shop/me'),
    ('patch', '/api/seller/shop'),
    ('post', '/api/seller/shop/submit'),
])
def test_scenario_4_buyer_has_no_access_to_seller_cabinet(method, url):
    """A user without the seller role → 403 on seller endpoints."""
    buyer = User.objects.create_user(email='buyer@example.com', password=PASSWORD)
    response = getattr(authed(buyer), method)(url, {}, format='json')
    assert response.status_code == 403
    assert response.json()['error']['code'] == 'not_a_seller'


def test_statuses_and_publishing_access(owner, complete_fop, moderator):
    """Draft → Pending → Active; only an active shop may publish products."""
    from apps.sellers.access import require_publishing_seller
    from apps.common.exceptions import ApiError

    services.create_shop(owner, **complete_fop)
    api = authed(owner)
    assert api.post('/api/seller/shop/submit').json()['status'] == 'pending_verification'
    with pytest.raises(ApiError):
        require_publishing_seller(User.objects.get(pk=owner.pk))

    services.approve_shop(Shop.objects.get(), moderator)
    assert api.get('/api/seller/shop/me').json()['status'] == 'active'
    assert require_publishing_seller(User.objects.get(pk=owner.pk)).verified


def test_documentation():
    """Seller endpoints are in Swagger with request and response examples."""
    schema = APIClient().get('/api/schema/', HTTP_ACCEPT='application/json').json()
    paths = schema['paths']
    expected = {
        ('/api/seller/register', 'post'),
        ('/api/seller/shop', 'post'),
        ('/api/seller/shop/me', 'get'),
        ('/api/seller/shop', 'patch'),
        ('/api/seller/shop/submit', 'post'),
    }
    for path, method in expected:
        operation = paths[path][method]
        assert operation['tags'] == ['Seller']
        assert operation['summary']
        examples = [
            response.get('content', {}).get('application/json', {}).get('examples')
            for response in operation['responses'].values()
        ]
        request_examples = (operation.get('requestBody', {}).get('content', {})
                            .get('application/json', {}).get('examples'))
        assert request_examples or any(examples), f'{method.upper()} {path} has no examples'
