import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

pytestmark = pytest.mark.django_db

User = get_user_model()
PASSWORD = 'Strong-pass-123'
URL = '/api/auth/register'


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


def register(api, **data):
    data.setdefault('password', PASSWORD)
    return api.post(URL, data, format='json')


def test_register_by_phone(api):
    response = register(api, phone='050 123 45 67', first_name='Olena')
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {'access', 'refresh', 'user'}
    assert body['user']['phone'] == '+380501234567'
    assert body['user']['email'] is None
    assert body['user']['first_name'] == 'Olena'
    assert body['user']['roles'] == ['buyer']
    assert body['user']['phone_verified'] is False
    assert AccessToken(body['access'])['roles'] == ['buyer']

    user = User.objects.get(phone='+380501234567')
    assert user.password.startswith('argon2')
    assert user.last_login is not None


def test_register_by_email(api):
    response = register(api, email='Buyer@Example.com')
    assert response.status_code == 201
    assert response.json()['user']['email'] == 'buyer@example.com'


def test_register_with_both_contacts(api):
    response = register(api, email='a@example.com', phone='+380501234567')
    assert response.status_code == 201
    user = User.objects.get()
    assert (user.email, user.phone) == ('a@example.com', '+380501234567')


def test_registered_user_can_log_in(api):
    register(api, phone='0501234567')
    response = api.post('/api/auth/login', {'login': '+380501234567', 'password': PASSWORD},
                        format='json')
    assert response.status_code == 200


def test_blank_contact_is_ignored(api):
    response = register(api, email='', phone='0501234567')
    assert response.status_code == 201
    assert User.objects.get().email is None


@pytest.mark.parametrize(('existing', 'payload', 'conflicts'), [
    ({'phone': '+380501234567'}, {'phone': '(050) 123-45-67'}, ['phone']),
    ({'email': 'a@example.com'}, {'email': 'A@EXAMPLE.COM'}, ['email']),
    ({'email': 'a@example.com', 'phone': '+380501234567'},
     {'email': 'a@example.com', 'phone': '0501234567'}, ['email', 'phone']),
    ({'phone': '+380501234567'}, {'email': 'new@example.com', 'phone': '0501234567'}, ['phone']),
])
def test_duplicate_account_is_409(api, existing, payload, conflicts):
    User.objects.create_user(password='x', **existing)
    response = register(api, **payload)
    assert response.status_code == 409
    error = response.json()['error']
    assert error['code'] == 'account_exists'
    assert error['conflicts'] == conflicts
    assert error['actions'] == ['login', 'reset_password']
    assert 'Sign in or reset your password' in error['message']
    assert User.objects.count() == 1


def test_needs_email_or_phone(api):
    response = register(api)
    assert response.status_code == 400
    assert response.json()['error'] == {
        'code': 'validation_error', 'message': 'Enter an email or a phone number.'
    }


@pytest.mark.parametrize(('payload', 'field'), [
    ({'phone': '12345'}, 'phone'),
    ({'phone': '+48501234567'}, 'phone'),
    ({'email': 'not-an-email'}, 'email'),
    ({'phone': '0501234567', 'password': 'short'}, 'password'),
    ({'phone': '0501234567', 'password': '12345678901'}, 'password'),
    ({'phone': '0501234567', 'password': 'password123'}, 'password'),
])
def test_invalid_data_is_400_with_field_errors(api, payload, field):
    response = register(api, **payload)
    assert response.status_code == 400
    error = response.json()['error']
    assert error['code'] == 'validation_error'
    assert field in error['fields']
    assert User.objects.count() == 0


def test_password_similar_to_email_is_rejected(api):
    response = register(api, email='olena.kovalenko@example.com', password='olena.kovalenko')
    assert response.status_code == 400
    assert 'password' in response.json()['error']['fields']


def test_register_is_rate_limited(api, monkeypatch):
    from rest_framework.throttling import ScopedRateThrottle

    monkeypatch.setattr(ScopedRateThrottle, 'THROTTLE_RATES', {'auth_register': '2/min'})
    assert register(api, phone='0501111111').status_code == 201
    assert register(api, phone='0502222222').status_code == 201
    response = register(api, phone='0503333333')
    assert response.status_code == 429
    assert 'retry_after' in response.json()['error']


def test_register_ignores_role_fields(api):
    response = register(api, phone='0501234567', is_staff=True, is_superuser=True,
                        roles=['seller'])
    assert response.status_code == 201
    user = User.objects.get()
    assert not user.is_staff and not user.is_superuser
    assert response.json()['user']['roles'] == ['buyer']
