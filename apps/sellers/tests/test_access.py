import json

import pytest
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.urls import path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.test import APIClient

from apps.accounts.tokens import issue_tokens
from apps.catalog.models import Seller as CatalogSeller
from apps.common.exceptions import ApiError
from apps.sellers import services
from apps.sellers.access import (
    IsActiveSeller,
    IsSeller,
    active_seller_required,
    require_publishing_seller,
)

User = get_user_model()


@api_view(['GET'])
@permission_classes([IsSeller])
def _cabinet(request):
    return Response({'shop': request.user.shop.name})


@api_view(['POST'])
@permission_classes([IsActiveSeller])
def _publish(request):
    return Response({'ok': True})


@active_seller_required
def _plain_publish(request):
    return JsonResponse({'seller': request.catalog_seller.id})


urlpatterns = [
    path('cabinet', _cabinet),
    path('publish', _publish),
    path('plain-publish', _plain_publish),
]

pytestmark = [pytest.mark.django_db, pytest.mark.urls(__name__)]


@pytest.fixture
def buyer(db):
    return User.objects.create_user(email='buyer@example.com', password='x')


def client_for(user):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
    return api


def make_shop(owner, complete_fop, moderator, status):
    shop = services.create_shop(owner, **complete_fop)
    if status in ('pending_verification', 'active'):
        shop = services.submit_shop(shop, owner)
    if status == 'active':
        shop = services.approve_shop(shop, moderator)
    if status == 'blocked':
        shop = services.block_shop(shop, moderator, 'Fraud reports')
    return shop


# --- cabinet (IsSeller): scenario 4 ------------------------------------------

def test_cabinet_anonymous_is_401():
    response = APIClient().get('/cabinet')
    assert response.status_code == 401


def test_cabinet_buyer_is_403(buyer):
    response = client_for(buyer).get('/cabinet')
    assert response.status_code == 403
    assert response.json()['error']['code'] == 'not_a_seller'


@pytest.mark.parametrize('status', ['draft', 'pending_verification', 'active', 'blocked'])
def test_cabinet_any_shop_status_is_allowed(owner, complete_fop, moderator, status):
    make_shop(owner, complete_fop, moderator, status)
    response = client_for(owner).get('/cabinet')
    assert response.status_code == 200
    assert response.json() == {'shop': 'Квіти Оленки'}


# --- publishing (IsActiveSeller) ------------------------------------------------

@pytest.mark.parametrize(('status', 'code'), [
    ('draft', 403), ('pending_verification', 403), ('active', 200), ('blocked', 403),
])
def test_publish_by_status(owner, complete_fop, moderator, status, code):
    make_shop(owner, complete_fop, moderator, status)
    response = client_for(owner).post('/publish')
    assert response.status_code == code
    if status in ('draft', 'pending_verification'):
        assert response.json()['error']['code'] == 'shop_not_active'
    if status == 'blocked':
        assert response.json()['error'] == {
            'code': 'shop_blocked',
            'message': 'Your shop is blocked and cannot publish products.',
            'reason': 'Fraud reports',
        }


@pytest.mark.parametrize(('status', 'code'), [
    ('draft', 200), ('pending_verification', 200), ('blocked', 403),
])
def test_draft_test_mode(owner, complete_fop, moderator, settings, status, code):
    settings.SELLER_DRAFT_CAN_PUBLISH = True
    make_shop(owner, complete_fop, moderator, status)
    assert client_for(owner).post('/publish').status_code == code


def test_publish_buyer_is_403(buyer):
    response = client_for(buyer).post('/publish')
    assert response.json()['error']['code'] == 'not_a_seller'


# --- require_publishing_seller ----------------------------------------------------

def test_require_publishing_seller_returns_catalog_seller(owner, complete_fop, moderator):
    shop = make_shop(owner, complete_fop, moderator, 'active')
    seller = require_publishing_seller(User.objects.get(pk=owner.pk))
    assert seller.id == shop.slug
    assert seller.verified is True


def test_draft_test_mode_creates_unverified_catalog_seller(owner, complete_fop, moderator,
                                                           settings):
    settings.SELLER_DRAFT_CAN_PUBLISH = True
    make_shop(owner, complete_fop, moderator, 'draft')
    seller = require_publishing_seller(User.objects.get(pk=owner.pk))
    assert seller.verified is False
    assert CatalogSeller.objects.count() == 1


def test_require_publishing_seller_for_buyer(buyer):
    with pytest.raises(ApiError) as exc:
        require_publishing_seller(buyer)
    assert exc.value.error_code == 'not_a_seller'


# --- decorator for plain Django views --------------------------------------------------

def test_decorator_active_seller(client, owner, complete_fop, moderator):
    shop = make_shop(owner, complete_fop, moderator, 'active')
    access = issue_tokens(owner)['access']
    response = client.get('/plain-publish', HTTP_AUTHORIZATION=f'Bearer {access}')
    assert response.status_code == 200
    assert response.json() == {'seller': shop.slug}


def test_decorator_without_token(client):
    response = client.get('/plain-publish')
    assert response.status_code == 401
    assert response.json()['error']['code'] == 'not_authenticated'


def test_decorator_bad_token(client):
    response = client.get('/plain-publish', HTTP_AUTHORIZATION='Bearer garbage')
    assert response.status_code == 401
    assert response.json()['error']['code'] == 'token_not_valid'


def test_decorator_not_active(client, owner, complete_fop, moderator):
    make_shop(owner, complete_fop, moderator, 'pending_verification')
    access = issue_tokens(owner)['access']
    response = client.get('/plain-publish', HTTP_AUTHORIZATION=f'Bearer {access}')
    assert response.status_code == 403
    body = json.loads(response.content)
    assert body['error']['code'] == 'shop_not_active'
    assert body['error']['shop_status'] == 'pending_verification'
