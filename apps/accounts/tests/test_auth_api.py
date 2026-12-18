from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts import throttling

pytestmark = pytest.mark.django_db

User = get_user_model()
PASSWORD = 'Strong-pass-123'


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()  # throttling state must not leak between tests
    yield
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def user():
    return User.objects.create_user(
        email='buyer@example.com', phone='+380501234567', password=PASSWORD
    )


def login(api, login_value, password=PASSWORD, **extra):
    return api.post('/api/auth/login', {'login': login_value, 'password': password},
                    format='json', **extra)


# --- login -----------------------------------------------------------------

@pytest.mark.parametrize('login_value', ['buyer@example.com', 'BUYER@example.com',
                                         '+380501234567', '050 123 45 67'])
def test_login_returns_tokens_and_user(api, user, login_value):
    response = login(api, login_value)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {'access', 'refresh', 'user'}
    assert body['user']['id'] == user.id
    assert body['user']['roles'] == ['buyer']
    assert AccessToken(body['access'])['roles'] == ['buyer']
    user.refresh_from_db()
    assert user.last_login is not None


@pytest.mark.parametrize(('login_value', 'password'), [
    ('buyer@example.com', 'wrong-password'),
    ('nobody@example.com', PASSWORD),
    ('0679999999', PASSWORD),
])
def test_login_errors_look_the_same(api, user, login_value, password):
    response = login(api, login_value, password)
    assert response.status_code == 401
    assert response.json() == {'error': {'code': 'invalid_credentials',
                                         'message': 'Incorrect login or password.'}}


def test_inactive_user_cannot_log_in(api, user):
    user.is_active = False
    user.save()
    assert login(api, 'buyer@example.com').status_code == 401


def test_login_validation_error(api):
    response = api.post('/api/auth/login', {'login': ''}, format='json')
    assert response.status_code == 400
    assert set(response.json()['error']['fields']) == {'login', 'password'}


def test_account_is_locked_after_failed_attempts(api, user):
    for i in range(throttling.MAX_FAILED_LOGINS):
        # different IPs: the per-account lock must still work
        assert login(api, 'buyer@example.com', 'wrong', REMOTE_ADDR=f'10.0.0.{i}').status_code == 401
    response = login(api, 'buyer@example.com', REMOTE_ADDR='10.0.1.1')
    assert response.status_code == 429
    error = response.json()['error']
    assert error['code'] == 'throttled'
    assert 0 < error['retry_after'] <= throttling.LOCKOUT_SECONDS


def test_successful_login_resets_failed_attempts(api, user):
    for _ in range(throttling.MAX_FAILED_LOGINS - 1):
        login(api, 'buyer@example.com', 'wrong')
    assert login(api, 'buyer@example.com').status_code == 200
    for _ in range(throttling.MAX_FAILED_LOGINS - 1):
        login(api, 'buyer@example.com', 'wrong')
    assert login(api, 'buyer@example.com').status_code == 200


def test_lock_counts_all_formats_of_one_phone(api, user):
    formats = ['0501234567', '+380501234567', '050 123 45 67', '380501234567', '(050) 123-45-67']
    for value in formats[: throttling.MAX_FAILED_LOGINS]:
        login(api, value, 'wrong')
    assert login(api, '+380 50 123 45 67').status_code == 429


def test_login_is_rate_limited_per_ip(api, user, monkeypatch):
    from rest_framework.throttling import ScopedRateThrottle

    monkeypatch.setattr(ScopedRateThrottle, 'THROTTLE_RATES', {'auth_login': '2/min'})
    assert login(api, 'buyer@example.com').status_code == 200
    assert login(api, 'buyer@example.com').status_code == 200
    response = login(api, 'buyer@example.com')
    assert response.status_code == 429
    assert 'retry_after' in response.json()['error']


# --- me --------------------------------------------------------------------

def test_me_with_access_token(api, user):
    access = login(api, 'buyer@example.com').json()['access']
    response = api.get('/api/auth/me', HTTP_AUTHORIZATION=f'Bearer {access}')
    assert response.status_code == 200
    assert response.json() == {
        'id': user.id,
        'email': 'buyer@example.com',
        'phone': '+380501234567',
        'first_name': '',
        'last_name': '',
        'email_verified': False,
        'phone_verified': False,
        'roles': ['buyer'],
        'date_joined': response.json()['date_joined'],
    }


def test_me_without_token(api):
    response = api.get('/api/auth/me')
    assert response.status_code == 401
    assert response.json()['error']['code'] == 'not_authenticated'


def test_me_with_garbage_token(api):
    response = api.get('/api/auth/me', HTTP_AUTHORIZATION='Bearer not-a-token')
    assert response.status_code == 401
    assert response.json()['error']['code'] == 'token_not_valid'


def test_me_with_expired_access_token(api, user):
    token = AccessToken.for_user(user)
    token.set_exp(lifetime=-timedelta(seconds=1))
    response = api.get('/api/auth/me', HTTP_AUTHORIZATION=f'Bearer {token}')
    assert response.status_code == 401


def test_access_token_stops_working_for_deactivated_user(api, user):
    access = login(api, 'buyer@example.com').json()['access']
    user.is_active = False
    user.save()
    response = api.get('/api/auth/me', HTTP_AUTHORIZATION=f'Bearer {access}')
    assert response.status_code == 401


# --- refresh ---------------------------------------------------------------

def test_refresh_rotates_the_pair(api, user):
    tokens = login(api, 'buyer@example.com').json()
    response = api.post('/api/auth/refresh', {'refresh': tokens['refresh']}, format='json')
    assert response.status_code == 200
    new = response.json()
    assert set(new) == {'access', 'refresh'}
    assert new['refresh'] != tokens['refresh']
    assert AccessToken(new['access'])['roles'] == ['buyer']

    # the old refresh token is revoked
    reused = api.post('/api/auth/refresh', {'refresh': tokens['refresh']}, format='json')
    assert reused.status_code == 401
    assert reused.json()['error']['code'] == 'invalid_token'

    # the new one works
    again = api.post('/api/auth/refresh', {'refresh': new['refresh']}, format='json')
    assert again.status_code == 200


@pytest.mark.parametrize('token', ['garbage', ''])
def test_refresh_with_bad_token(api, token):
    response = api.post('/api/auth/refresh', {'refresh': token}, format='json')
    assert response.status_code in (400, 401)


def test_refresh_rejects_access_token(api, user):
    access = login(api, 'buyer@example.com').json()['access']
    response = api.post('/api/auth/refresh', {'refresh': access}, format='json')
    assert response.status_code == 401


def test_refresh_for_deleted_user(api, user):
    refresh = str(RefreshToken.for_user(user))
    user.delete()
    response = api.post('/api/auth/refresh', {'refresh': refresh}, format='json')
    assert response.status_code == 401
    assert response.json()['error']['code'] == 'invalid_token'


def test_refresh_for_deactivated_user(api, user):
    refresh = login(api, 'buyer@example.com').json()['refresh']
    user.is_active = False
    user.save()
    response = api.post('/api/auth/refresh', {'refresh': refresh}, format='json')
    assert response.status_code == 401


# --- logout ----------------------------------------------------------------

def test_logout_revokes_refresh_token(api, user):
    refresh = login(api, 'buyer@example.com').json()['refresh']
    response = api.post('/api/auth/logout', {'refresh': refresh}, format='json')
    assert response.status_code == 204
    after = api.post('/api/auth/refresh', {'refresh': refresh}, format='json')
    assert after.status_code == 401


def test_logout_with_bad_token(api):
    response = api.post('/api/auth/logout', {'refresh': 'garbage'}, format='json')
    assert response.status_code == 401


# --- docs ------------------------------------------------------------------

def test_auth_endpoints_are_in_openapi(api):
    paths = api.get('/api/schema/', HTTP_ACCEPT='application/json').json()['paths']
    for name in ('login', 'refresh', 'logout', 'me'):
        assert f'/api/auth/{name}' in paths
