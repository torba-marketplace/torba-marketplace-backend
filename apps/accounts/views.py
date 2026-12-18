from __future__ import annotations

from django.contrib.auth.models import update_last_login
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.google import verify_google_id_token
from apps.accounts.models import User
from apps.accounts.serializers import (
    AuthResponseSerializer,
    GoogleAuthResponseSerializer,
    GoogleSignInSerializer,
    LoginSerializer,
    RefreshSerializer,
    RegisterSerializer,
    TokenPairSerializer,
    UserSerializer,
)
from apps.accounts.services import register_user, sign_in_with_google
from apps.accounts.tokens import issue_tokens, revoke_refresh, rotate_refresh
from apps.common.exceptions import ErrorSerializer

TAG = ['Auth']


def auth_payload(user: User) -> dict:
    """Tokens + user: the body of every successful sign-in or sign-up."""
    update_last_login(None, user)
    return {**issue_tokens(user), 'user': UserSerializer(user).data}


class RegisterView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_scope = 'auth_register'

    @extend_schema(
        tags=TAG,
        summary='Register a buyer with an email and/or phone number and a password',
        description=(
            'Creates the account right away and signs the user in. '
            'Contacts are not verified yet (OTP comes later). '
            'To register as a seller, use /seller/register.'
        ),
        request=RegisterSerializer,
        responses={
            201: AuthResponseSerializer,
            400: ErrorSerializer,
            409: ErrorSerializer,
            429: ErrorSerializer,
        },
        examples=[
            OpenApiExample(
                'By phone',
                value={'phone': '+380501234567', 'password': 'my-secret-pass',
                       'first_name': 'Olena'},
                request_only=True,
            ),
            OpenApiExample(
                'By email',
                value={'email': 'buyer@example.com', 'password': 'my-secret-pass'},
                request_only=True,
            ),
            OpenApiExample(
                'Already registered',
                value={'error': {
                    'code': 'account_exists',
                    'message': 'An account with this phone number already exists. '
                               'Sign in or reset your password.',
                    'conflicts': ['phone'],
                    'actions': ['login', 'reset_password'],
                }},
                response_only=True, status_codes=['409'],
            ),
            OpenApiExample(
                'Invalid data',
                value={'error': {
                    'code': 'validation_error',
                    'message': 'Invalid input.',
                    'fields': {
                        'phone': ['Enter a valid Ukrainian phone number, e.g. +380501234567.'],
                        'password': ['This password is too short. '
                                     'It must contain at least 8 characters.'],
                    },
                }},
                response_only=True, status_codes=['400'],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = register_user(**serializer.validated_data)
        return Response(auth_payload(user), status=status.HTTP_201_CREATED)


class GoogleSignInView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_scope = 'auth_google'

    @extend_schema(
        tags=TAG,
        summary='Sign in or sign up with Google',
        description=(
            'Send the ID token from Google Identity Services. '
            'First sign-in creates a buyer (201); later sign-ins return 200. '
            'If an account with the same email exists, Google is linked to it.'
        ),
        request=GoogleSignInSerializer,
        responses={
            200: GoogleAuthResponseSerializer,
            201: GoogleAuthResponseSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
            503: ErrorSerializer,
        },
    )
    def post(self, request: Request) -> Response:
        serializer = GoogleSignInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identity = verify_google_id_token(serializer.validated_data['id_token'])
        result = sign_in_with_google(identity)
        return Response(
            {**auth_payload(result.user), 'created': result.created},
            status=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK,
        )


class LoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_scope = 'auth_login'

    @extend_schema(
        tags=TAG,
        summary='Sign in with an email or phone number and a password',
        request=LoginSerializer,
        responses={
            200: AuthResponseSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            429: ErrorSerializer,
        },
        examples=[
            OpenApiExample(
                'By phone', value={'login': '+380501234567', 'password': 'my-secret-pass'},
                request_only=True,
            ),
            OpenApiExample(
                'By email', value={'login': 'buyer@example.com', 'password': 'my-secret-pass'},
                request_only=True,
            ),
            OpenApiExample(
                'Wrong login or password',
                value={'error': {'code': 'invalid_credentials',
                                 'message': 'Incorrect login or password.'}},
                response_only=True, status_codes=['401'],
            ),
            OpenApiExample(
                'Too many attempts',
                value={'error': {'code': 'throttled',
                                 'message': 'Too many failed attempts. Try again later. '
                                            'Expected available in 900 seconds.',
                                 'retry_after': 900}},
                response_only=True, status_codes=['429'],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        return Response(auth_payload(serializer.validated_data['user']))


class RefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_scope = 'auth_refresh'

    @extend_schema(
        tags=TAG,
        summary='Get a new token pair; the sent refresh token stops working',
        request=RefreshSerializer,
        responses={200: TokenPairSerializer, 400: ErrorSerializer, 401: ErrorSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(rotate_refresh(serializer.validated_data['refresh']))


class LogoutView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]  # the refresh token itself proves ownership
    throttle_scope = 'auth_refresh'

    @extend_schema(
        tags=TAG,
        summary='Sign out: revoke the refresh token',
        request=RefreshSerializer,
        responses={204: None, 400: ErrorSerializer, 401: ErrorSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        revoke_refresh(serializer.validated_data['refresh'])
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=TAG,
        summary='Current user',
        responses={200: UserSerializer, 401: ErrorSerializer},
    )
    def get(self, request: Request) -> Response:
        return Response(UserSerializer(request.user).data)
