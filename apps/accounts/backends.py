from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import ValidationError
from django.http import HttpRequest

from apps.accounts.models import normalize_email
from apps.accounts.phone import normalize_phone


def find_user_by_login(login: str | None) -> Any | None:
    """Find a user by an email or a phone number typed in any common format."""
    User = get_user_model()
    login = (login or '').strip()
    if not login:
        return None
    if '@' in login:
        return User._default_manager.filter(email=normalize_email(login)).first()
    try:
        phone = normalize_phone(login)
    except ValidationError:
        return None
    return User._default_manager.filter(phone=phone).first()


class EmailOrPhoneBackend(ModelBackend):
    """``authenticate(request, username=<email or phone>, password=...)``."""

    def authenticate(
        self,
        request: HttpRequest | None,
        username: str | None = None,
        password: str | None = None,
        **kwargs: Any,
    ) -> Any | None:
        User = get_user_model()
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if username is None or password is None:
            return None
        user = find_user_by_login(username)
        if user is None:
            # Same hashing work as a real check, so timing doesn't reveal
            # which logins exist.
            User().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
