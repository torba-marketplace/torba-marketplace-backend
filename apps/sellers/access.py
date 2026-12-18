"""Who may use the seller cabinet and who may publish products.

* Seller cabinet — any user who owns a shop, whatever its status
  (a blocked seller still sees the shop and the reason).
* Publishing — only an active shop; draft and pending too when
  ``SELLER_DRAFT_CAN_PUBLISH`` is on (test mode); never a blocked one.

Three ways to use it:
* DRF views: ``permission_classes = [IsSeller]`` / ``[IsActiveSeller]``;
* plain Django views (the catalog): ``@active_seller_required``;
* anywhere: ``require_publishing_seller(user)`` → the ``catalog.Seller``
  to put on a new product.
"""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpRequest, JsonResponse
from rest_framework import status as http
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.catalog.models import Seller as CatalogSeller
from apps.common.exceptions import ApiError
from apps.sellers.catalog_sync import ensure_catalog_seller
from apps.sellers.models import Shop

Status = Shop.Status


def get_shop(user: Any) -> Shop | None:
    if not getattr(user, 'is_authenticated', False):
        return None
    try:
        return user.shop
    except ObjectDoesNotExist:
        return None


def require_shop(user: Any) -> Shop:
    shop = get_shop(user)
    if shop is None:
        raise ApiError(
            'not_a_seller',
            'This is only for sellers. Create a shop to become a seller.',
            http.HTTP_403_FORBIDDEN,
        )
    return shop


def check_can_publish(shop: Shop) -> None:
    if shop.status == Status.ACTIVE:
        return
    if shop.status == Status.BLOCKED:
        raise ApiError(
            'shop_blocked',
            'Your shop is blocked and cannot publish products.',
            http.HTTP_403_FORBIDDEN,
            reason=shop.moderation_comment,
        )
    if settings.SELLER_DRAFT_CAN_PUBLISH:
        return
    raise ApiError(
        'shop_not_active',
        'Your shop is not active yet. Products can be published after verification.',
        http.HTTP_403_FORBIDDEN,
        shop_status=shop.status,
    )


def require_publishing_seller(user: Any) -> CatalogSeller:
    """The catalog seller to put on a new product, or a 403 ``ApiError``."""
    shop = require_shop(user)
    check_can_publish(shop)
    return ensure_catalog_seller(shop)


# --- DRF ----------------------------------------------------------------------

class IsSeller(BasePermission):
    """Owns a shop in any status. Anonymous → 401, buyer → 403 not_a_seller."""

    def has_permission(self, request, view) -> bool:
        if not getattr(request.user, 'is_authenticated', False):
            return False
        require_shop(request.user)
        return True


class IsActiveSeller(BasePermission):
    """May publish products (see ``check_can_publish``)."""

    def has_permission(self, request, view) -> bool:
        if not getattr(request.user, 'is_authenticated', False):
            return False
        check_can_publish(require_shop(request.user))
        return True


# --- plain Django views ---------------------------------------------------------

def _error(code: str, message: str, status: int, **extra: Any) -> JsonResponse:
    """Same body as the catalog's ``error_response``."""
    return JsonResponse(
        {'error': {'code': code, 'message': message, **extra}},
        status=status,
        json_dumps_params={'ensure_ascii': False},
    )


def active_seller_required(view: Callable) -> Callable:
    """For function views outside DRF.

    Reads the JWT from ``Authorization: Bearer ...`` and sets
    ``request.user`` and ``request.catalog_seller`` (the seller to put on
    the product). Answers 401/403 in the catalog's error format.
    """

    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any):
        try:
            result = JWTAuthentication().authenticate(request)
        except AuthenticationFailed:
            return _error('token_not_valid', 'Token is invalid or expired.',
                          http.HTTP_401_UNAUTHORIZED)
        if result is None:
            return _error('not_authenticated', 'Sign in to continue.',
                          http.HTTP_401_UNAUTHORIZED)
        request.user = result[0]
        try:
            request.catalog_seller = require_publishing_seller(request.user)
        except ApiError as exc:
            return _error(exc.error_code, str(exc.detail), exc.status_code, **exc.extra)
        return view(request, *args, **kwargs)

    return wrapper
