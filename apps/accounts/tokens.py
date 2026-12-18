"""JWT issuing. Access tokens carry the user's roles for the frontend;
the backend still checks access against the database on every request."""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.roles import get_user_roles
from apps.common.exceptions import ApiError

INVALID_TOKEN = 'Token is invalid or expired. Please sign in again.'


def issue_tokens(user: Any) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    refresh['roles'] = get_user_roles(user)
    return {'access': str(refresh.access_token), 'refresh': str(refresh)}


def _load_refresh(raw: str) -> RefreshToken:
    try:
        return RefreshToken(raw)  # checks signature, expiry and blacklist
    except TokenError:
        raise ApiError('invalid_token', INVALID_TOKEN, status.HTTP_401_UNAUTHORIZED) from None


def rotate_refresh(raw: str) -> dict[str, str]:
    """Exchange a refresh token for a new pair; the old one stops working.

    A brand-new pair is issued instead of copying the old claims, so roles
    are always current (e.g. right after a buyer opens a shop).
    """
    refresh = _load_refresh(raw)
    User = get_user_model()
    user_id = refresh.payload.get(api_settings.USER_ID_CLAIM)
    user = User._default_manager.filter(**{api_settings.USER_ID_FIELD: user_id}).first()
    if user is None or not api_settings.USER_AUTHENTICATION_RULE(user):
        raise ApiError('invalid_token', INVALID_TOKEN, status.HTTP_401_UNAUTHORIZED)
    refresh.blacklist()
    return issue_tokens(user)


def revoke_refresh(raw: str) -> None:
    _load_refresh(raw).blacklist()
