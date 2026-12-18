"""Acceptance criteria of the task "Registration and sign-in".

OTP confirmation is postponed by decision: in scenario 1 the account is
created right after registration, without a code.
"""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.google import GoogleIdentity

pytestmark = pytest.mark.django_db

PASSWORD = 'Strong-pass-123'


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


def test_scenario_1_successful_registration(api):
    """Valid phone/email and password → user created, token pair returned (201)."""
    for payload in ({'phone': '+380501234567'}, {'email': 'buyer@example.com'}):
        response = api.post('/api/auth/register', {**payload, 'password': PASSWORD},
                            format='json')
        assert response.status_code == 201
        body = response.json()
        assert body['access'] and body['refresh']
        assert body['user']['roles'] == ['buyer']


def test_scenario_2_duplicate_account(api):
    """Phone or email already registered → 409 with a hint to sign in or reset."""
    api.post('/api/auth/register', {'phone': '+380501234567', 'password': PASSWORD},
             format='json')
    response = api.post('/api/auth/register', {'phone': '0501234567', 'password': PASSWORD},
                        format='json')
    assert response.status_code == 409
    error = response.json()['error']
    assert error['code'] == 'account_exists'
    assert error['actions'] == ['login', 'reset_password']
    assert 'Sign in or reset your password' in error['message']


@pytest.mark.parametrize('payload', [
    {'phone': '+12025550123', 'password': PASSWORD},
    {'email': 'not-an-email', 'password': PASSWORD},
    {'phone': '+380501234567', 'password': '123'},
])
def test_scenario_3_invalid_data(api, payload):
    """Wrong phone/email format or weak password → 400 with the validation details."""
    response = api.post('/api/auth/register', payload, format='json')
    assert response.status_code == 400
    error = response.json()['error']
    assert error['code'] == 'validation_error'
    assert error['fields']


def test_scenario_4_google(api, monkeypatch, settings):
    """First Google sign-in creates a buyer; a repeat one is a normal sign-in (200)."""
    settings.GOOGLE_CLIENT_IDS = ['test-client']
    monkeypatch.setattr(
        'apps.accounts.views.verify_google_id_token',
        lambda token: GoogleIdentity('sub-1', 'olena@gmail.com', True, 'Olena', 'K'),
    )
    first = api.post('/api/auth/google', {'id_token': 't'}, format='json')
    assert first.status_code == 201
    assert first.json()['user']['roles'] == ['buyer']
    again = api.post('/api/auth/google', {'id_token': 't'}, format='json')
    assert again.status_code == 200
    assert again.json()['user']['id'] == first.json()['user']['id']


def test_login_and_refresh(api):
    """The rest of the flow: sign in by phone or email, refresh the pair."""
    api.post('/api/auth/register', {'phone': '+380501234567', 'email': 'a@example.com',
                                    'password': PASSWORD}, format='json')
    for login in ('050 123 45 67', 'A@example.com'):
        response = api.post('/api/auth/login', {'login': login, 'password': PASSWORD},
                            format='json')
        assert response.status_code == 200
    refreshed = api.post('/api/auth/refresh', {'refresh': response.json()['refresh']},
                         format='json')
    assert refreshed.status_code == 200


def test_documentation(api):
    """All task endpoints are in Swagger / OpenAPI."""
    paths = api.get('/api/schema/', HTTP_ACCEPT='application/json').json()['paths']
    for endpoint in ('register', 'login', 'refresh', 'google', 'logout', 'me'):
        assert f'/api/auth/{endpoint}' in paths
