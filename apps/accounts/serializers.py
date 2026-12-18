from __future__ import annotations

from typing import Any

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers, status
from rest_framework.exceptions import Throttled

from apps.accounts import throttling
from apps.accounts.models import User, normalize_email
from apps.accounts.phone import normalize_phone
from apps.accounts.roles import get_user_roles
from apps.common.exceptions import ApiError


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    email_verified = serializers.SerializerMethodField()
    phone_verified = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'email',
            'phone',
            'first_name',
            'last_name',
            'email_verified',
            'phone_verified',
            'roles',
            'date_joined',
        )
        read_only_fields = fields

    def get_roles(self, user: User) -> list[str]:
        return get_user_roles(user)

    def get_email_verified(self, user: User) -> bool:
        return user.email_verified_at is not None

    def get_phone_verified(self, user: User) -> bool:
        return user.phone_verified_at is not None


class LoginSerializer(serializers.Serializer):
    login = serializers.CharField(
        max_length=254, help_text='Email or Ukrainian phone number (+380...).'
    )
    password = serializers.CharField(max_length=128, trim_whitespace=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        login = attrs['login']
        locked_for = throttling.login_locked_for(login)
        if locked_for:
            raise Throttled(wait=locked_for, detail='Too many failed attempts. Try again later.')

        user = authenticate(
            self.context.get('request'), username=login, password=attrs['password']
        )
        if user is None:
            throttling.register_failed_login(login)
        
            raise ApiError(
                'invalid_credentials',
                'Incorrect login or password.',
                status.HTTP_401_UNAUTHORIZED,
            )
        throttling.reset_failed_logins(login)
        attrs['user'] = user
        return attrs


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField(help_text='Short-lived token for the Authorization header.')
    refresh = serializers.CharField(help_text='Long-lived token to get a new pair.')


class AuthResponseSerializer(TokenPairSerializer):
    user = UserSerializer()


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=32,
        help_text='Ukrainian number in any common format; stored as +380XXXXXXXXX.',
    )
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)

    def validate_email(self, value: str | None) -> str | None:
        return normalize_email(value)

    def validate_phone(self, value: str | None) -> str | None:
        if not value:
            return None
        try:
            return normalize_phone(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from None

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs.get('email') and not attrs.get('phone'):
            raise serializers.ValidationError('Enter an email or a phone number.')
        candidate = User(
            email=attrs.get('email'),
            phone=attrs.get('phone'),
            first_name=attrs.get('first_name', ''),
            last_name=attrs.get('last_name', ''),
        )
        try:
            validate_password(attrs['password'], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': exc.messages}) from None
        return attrs


class GoogleSignInSerializer(serializers.Serializer):
    id_token = serializers.CharField(
        help_text='The "credential" string from Google Identity Services on the frontend.'
    )


class GoogleAuthResponseSerializer(AuthResponseSerializer):
    created = serializers.BooleanField(help_text='True if the account was just created.')
