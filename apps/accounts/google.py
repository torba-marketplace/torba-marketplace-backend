"""Verification of Google ID tokens sent by the frontend (Google Identity Services)."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from rest_framework import status

from apps.common.exceptions import ApiError

GOOGLE_ISSUERS = {'accounts.google.com', 'https://accounts.google.com'}

# Reused between calls: keeps the HTTP session and caches Google's public keys.
_transport = google_requests.Request()


@dataclass(frozen=True)
class GoogleIdentity:
    uid: str  # Google's stable user id ("sub")
    email: str
    email_verified: bool
    first_name: str
    last_name: str


def verify_google_id_token(token: str) -> GoogleIdentity:
    client_ids = settings.GOOGLE_CLIENT_IDS
    if not client_ids:
        raise ApiError(
            'google_not_configured',
            'Google sign-in is not configured on the server.',
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    try:
        # Checks the signature with Google's keys, expiry and the audience.
        claims = id_token.verify_oauth2_token(token, _transport, audience=client_ids)
    except google_exceptions.TransportError:
        # Google's public keys could not be downloaded: not the user's fault.
        raise ApiError(
            'google_unavailable',
            'Google sign-in is temporarily unavailable. Try again later.',
            status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from None
    except (ValueError, google_exceptions.GoogleAuthError):
        raise ApiError(
            'invalid_google_token',
            'Google token is invalid or expired.',
            status.HTTP_401_UNAUTHORIZED,
        ) from None
    if claims.get('iss') not in GOOGLE_ISSUERS or not claims.get('sub'):
        raise ApiError(
            'invalid_google_token', 'Google token is invalid.', status.HTTP_401_UNAUTHORIZED
        )
    return GoogleIdentity(
        uid=str(claims['sub']),
        email=claims.get('email', ''),
        email_verified=bool(claims.get('email_verified')),
        first_name=claims.get('given_name', ''),
        last_name=claims.get('family_name', ''),
    )
