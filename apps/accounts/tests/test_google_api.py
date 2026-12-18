import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts import google
from apps.accounts.google import GoogleIdentity
from apps.accounts.models import SocialAccount

pytestmark = pytest.mark.django_db

User = get_user_model()
URL = '/api/auth/google'


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def google_identity(monkeypatch, settings):
    """Pretend Google verified the token and returned this identity."""
    settings.GOOGLE_CLIENT_IDS = ['test-client.apps.googleusercontent.com']
    identity = {
        'value': GoogleIdentity(
            uid='google-sub-1',
            email='olena@gmail.com',
            email_verified=True,
            first_name='Olena',
            last_name='Kovalenko',
        )
    }

    def fake_verify(token):
        assert token == 'google-id-token'
        return identity['value']

    monkeypatch.setattr('apps.accounts.views.verify_google_id_token', fake_verify)
    return identity


def sign_in(api):
    return api.post(URL, {'id_token': 'google-id-token'}, format='json')


def test_first_sign_in_creates_buyer(api, google_identity):
    response = sign_in(api)
    assert response.status_code == 201
    body = response.json()
    assert body['created'] is True
    assert set(body) == {'access', 'refresh', 'user', 'created'}
    assert body['user']['email'] == 'olena@gmail.com'
    assert body['user']['email_verified'] is True
    assert body['user']['first_name'] == 'Olena'
    assert body['user']['roles'] == ['buyer']

    user = User.objects.get()
    assert not user.has_usable_password()
    social = SocialAccount.objects.get()
    assert (social.user, social.provider, social.uid) == (user, 'google', 'google-sub-1')


def test_second_sign_in_returns_200_same_user(api, google_identity):
    first = sign_in(api).json()
    response = sign_in(api)
    assert response.status_code == 200
    assert response.json()['created'] is False
    assert response.json()['user']['id'] == first['user']['id']
    assert User.objects.count() == 1
    assert SocialAccount.objects.count() == 1


def test_sign_in_follows_google_id_not_email(api, google_identity):
    sign_in(api)
    # The person changed their Gmail address: same Google id → same account.
    google_identity['value'] = GoogleIdentity('google-sub-1', 'new@gmail.com', True, 'O', 'K')
    response = sign_in(api)
    assert response.status_code == 200
    assert User.objects.count() == 1
    assert SocialAccount.objects.get().email == 'new@gmail.com'


def test_links_google_to_existing_account_with_same_email(api, google_identity):
    existing = User.objects.create_user(email='Olena@Gmail.com', password='Strong-pass-123')
    response = sign_in(api)
    assert response.status_code == 200
    assert response.json()['created'] is False
    assert response.json()['user']['id'] == existing.id
    existing.refresh_from_db()
    assert existing.email_verified_at is not None
    assert existing.check_password('Strong-pass-123')  # password sign-in still works
    assert SocialAccount.objects.get().user == existing


def test_unverified_google_email_is_rejected(api, google_identity):
    google_identity['value'] = GoogleIdentity('google-sub-2', 'x@example.com', False, '', '')
    response = sign_in(api)
    assert response.status_code == 400
    assert response.json()['error']['code'] == 'google_email_unverified'
    assert User.objects.count() == 0


def test_disabled_account_cannot_sign_in(api, google_identity):
    sign_in(api)
    User.objects.update(is_active=False)
    response = sign_in(api)
    assert response.status_code == 403
    assert response.json()['error']['code'] == 'account_disabled'


def test_disabled_account_is_not_linked(api, google_identity):
    User.objects.create_user(email='olena@gmail.com', password='x', is_active=False)
    response = sign_in(api)
    assert response.status_code == 403
    assert SocialAccount.objects.count() == 0


def test_missing_token_is_400(api, google_identity):
    response = api.post(URL, {}, format='json')
    assert response.status_code == 400
    assert 'id_token' in response.json()['error']['fields']


# --- the real verifier, without network -------------------------------------

def test_not_configured_is_503(api, settings):
    settings.GOOGLE_CLIENT_IDS = []
    response = sign_in(api)
    assert response.status_code == 503
    assert response.json()['error']['code'] == 'google_not_configured'


def test_forged_token_is_rejected(api, settings):
    settings.GOOGLE_CLIENT_IDS = ['test-client.apps.googleusercontent.com']
    response = api.post(URL, {'id_token': 'not.a.jwt'}, format='json')
    assert response.status_code == 401
    assert response.json()['error']['code'] == 'invalid_google_token'


def test_google_keys_unreachable_is_503(api, settings, monkeypatch):
    from google.auth import exceptions

    settings.GOOGLE_CLIENT_IDS = ['test-client.apps.googleusercontent.com']

    def unreachable(*args, **kwargs):
        raise exceptions.TransportError('network down')

    monkeypatch.setattr(google.id_token, 'verify_oauth2_token', unreachable)
    response = sign_in(api)
    assert response.status_code == 503
    assert response.json()['error']['code'] == 'google_unavailable'


def test_wrong_issuer_is_rejected(api, settings, monkeypatch):
    settings.GOOGLE_CLIENT_IDS = ['test-client.apps.googleusercontent.com']
    monkeypatch.setattr(
        google.id_token, 'verify_oauth2_token',
        lambda *a, **k: {'iss': 'https://evil.example.com', 'sub': '1',
                         'email': 'a@b.com', 'email_verified': True},
    )
    response = sign_in(api)
    assert response.status_code == 401


def test_audience_is_our_client_ids(settings, monkeypatch):
    settings.GOOGLE_CLIENT_IDS = ['web-id', 'ios-id']
    seen = {}

    def fake(token, request, audience=None):
        seen['audience'] = audience
        return {'iss': 'accounts.google.com', 'sub': '42', 'email': 'a@b.com',
                'email_verified': True, 'given_name': 'A', 'family_name': 'B'}

    monkeypatch.setattr(google.id_token, 'verify_oauth2_token', fake)
    identity = google.verify_google_id_token('token')
    assert seen['audience'] == ['web-id', 'ios-id']
    assert identity == GoogleIdentity('42', 'a@b.com', True, 'A', 'B')


def test_endpoints_in_openapi(api):
    paths = api.get('/api/schema/', HTTP_ACCEPT='application/json').json()['paths']
    assert '/api/auth/register' in paths
    assert '/api/auth/google' in paths
