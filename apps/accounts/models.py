from __future__ import annotations

from typing import Any

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.accounts.phone import normalize_phone, validate_phone


def normalize_email(value: str | None) -> str | None:
    """Emails are stored lowercased, so uniqueness is case-insensitive."""
    value = (value or '').strip().lower()
    return value or None


class UserManager(BaseUserManager['User']):
    use_in_migrations = True

    def _create_user(
        self,
        email: str | None,
        phone: str | None,
        password: str | None,
        **extra_fields: Any,
    ) -> User:
        email = normalize_email(email)
        phone = normalize_phone(phone) if phone else None
        if not email and not phone:
            raise ValueError('A user needs an email or a phone number.')
        user = self.model(email=email, phone=phone, **extra_fields)
        user.set_password(password)  # None → unusable password (OAuth users)
        user.save(using=self._db)
        return user

    def create_user(
        self,
        email: str | None = None,
        phone: str | None = None,
        password: str | None = None,
        **extra_fields: Any,
    ) -> User:
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, phone, password, **extra_fields)

    def create_superuser(
        self, email: str, password: str | None = None, **extra_fields: Any
    ) -> User:
        extra_fields['is_staff'] = True
        extra_fields['is_superuser'] = True
        return self._create_user(email, extra_fields.pop('phone', None), password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Marketplace account. Signs in with an email or a Ukrainian phone number.

    Both contacts are optional on their own, but at least one is required.
    Roles are not stored here: everyone is a buyer, and a user is a seller
    when they own a shop.
    """

    email = models.EmailField('email', unique=True, null=True, blank=True)
    phone = models.CharField(
        'phone',
        max_length=13,
        unique=True,
        null=True,
        blank=True,
        validators=[validate_phone],
        help_text='E.164 format: +380XXXXXXXXX.',
    )
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)

    first_name = models.CharField('first name', max_length=150, blank=True)
    last_name = models.CharField('last name', max_length=150, blank=True)

    is_active = models.BooleanField('active', default=True)
    is_staff = models.BooleanField('staff status', default=False)
    date_joined = models.DateTimeField('date joined', default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    EMAIL_FIELD = 'email'
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        verbose_name = 'user'
        verbose_name_plural = 'users'
        constraints = [
            models.CheckConstraint(
                condition=Q(email__isnull=False) | Q(phone__isnull=False),
                name='accounts_user_email_or_phone',
            ),
        ]

    def __str__(self) -> str:
        return self.email or self.phone or f'user #{self.pk}'

    def clean(self) -> None:
        super().clean()
        self.email = normalize_email(self.email)
        self.phone = self.phone or None

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.email = normalize_email(self.email)
        self.phone = self.phone or None
        super().save(*args, **kwargs)

    def get_full_name(self) -> str:
        return f'{self.first_name} {self.last_name}'.strip()

    def get_short_name(self) -> str:
        return self.first_name


class SocialAccount(models.Model):
    """A sign-in through an external provider, linked to a user.

    The provider's user id (``uid``, e.g. Google's ``sub``) is the identity:
    the email can change on the provider side, the id never does.
    """

    class Provider(models.TextChoices):
        GOOGLE = 'google', 'Google'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='social_accounts')
    provider = models.CharField(max_length=20, choices=Provider.choices)
    uid = models.CharField('provider user id', max_length=255)
    email = models.EmailField(blank=True, help_text='Email from the provider at last sign-in.')
    created_at = models.DateTimeField(auto_now_add=True)
    last_login_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'social account'
        verbose_name_plural = 'social accounts'
        constraints = [
            models.UniqueConstraint(
                fields=['provider', 'uid'], name='accounts_social_provider_uid_unique'
            ),
        ]

    def __str__(self) -> str:
        return f'{self.get_provider_display()}: {self.email or self.uid}'
