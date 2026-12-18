"""Account creation and external sign-in. Views stay thin and call these."""

from __future__ import annotations

from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status

from apps.accounts.google import GoogleIdentity
from apps.accounts.models import SocialAccount, User, normalize_email
from apps.common.exceptions import ApiError

ACCOUNT_EXISTS_ACTIONS = ['login', 'reset_password']


def account_exists_error(conflicts: list[str]) -> ApiError:
    what = ' and '.join({'email': 'email', 'phone': 'phone number'}[c] for c in conflicts)
    return ApiError(
        'account_exists',
        f'An account with this {what} already exists. Sign in or reset your password.',
        status.HTTP_409_CONFLICT,
        conflicts=conflicts,
        actions=ACCOUNT_EXISTS_ACTIONS,
    )


def find_conflicts(email: str | None, phone: str | None) -> list[str]:
    conflicts = []
    if email and User.objects.filter(email=email).exists():
        conflicts.append('email')
    if phone and User.objects.filter(phone=phone).exists():
        conflicts.append('phone')
    return conflicts


def register_user(
    *,
    password: str,
    email: str | None = None,
    phone: str | None = None,
    first_name: str = '',
    last_name: str = '',
) -> User:
    """Create a buyer account. Contacts must already be normalized.

    Contacts are not verified yet (OTP is postponed): when it comes back,
    it goes between the request and this call.
    """
    conflicts = find_conflicts(email, phone)
    if conflicts:
        raise account_exists_error(conflicts)
    try:
        with transaction.atomic():
            return User.objects.create_user(
                email=email,
                phone=phone,
                password=password,
                first_name=first_name,
                last_name=last_name,
            )
    except IntegrityError:
        # Someone registered the same contact between the check and the insert.
        raise account_exists_error(find_conflicts(email, phone) or ['email', 'phone']) from None


@dataclass
class GoogleSignInResult:
    user: User
    created: bool


def sign_in_with_google(identity: GoogleIdentity) -> GoogleSignInResult:
    """Find or create the user behind a verified Google identity.

    1. Known Google account → its user.
    2. Otherwise a user with the same email → link Google to it. Google has
       proved the person owns that email, so this is the same person.
    3. Otherwise → a new buyer with a verified email and no password.
    """
    now = timezone.now()
    with transaction.atomic():
        social = (
            SocialAccount.objects.select_for_update()
            .select_related('user')
            .filter(provider=SocialAccount.Provider.GOOGLE, uid=identity.uid)
            .first()
        )
        if social is not None:
            social.email = identity.email or social.email
            social.last_login_at = now
            social.save(update_fields=['email', 'last_login_at'])
            return GoogleSignInResult(_active(social.user), created=False)

        if not identity.email or not identity.email_verified:
            raise ApiError(
                'google_email_unverified',
                'Your Google account has no verified email. '
                'Verify it in Google or register with a phone number.',
            )

        email = normalize_email(identity.email)
        user = User.objects.select_for_update().filter(email=email).first()
        created = user is None
        if created:
            user = User.objects.create_user(
                email=email,
                first_name=identity.first_name[:150],
                last_name=identity.last_name[:150],
            )
        _active(user)
        if user.email_verified_at is None:
            user.email_verified_at = now
            user.save(update_fields=['email_verified_at'])

        SocialAccount.objects.create(
            user=user,
            provider=SocialAccount.Provider.GOOGLE,
            uid=identity.uid,
            email=email,
            last_login_at=now,
        )
        return GoogleSignInResult(user, created=created)


def _active(user: User) -> User:
    if not user.is_active:
        raise ApiError(
            'account_disabled', 'This account is disabled.', status.HTTP_403_FORBIDDEN
        )
    return user
