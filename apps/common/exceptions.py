"""DRF errors in the same shape the catalog API already uses.

Every error response looks like::

    {"error": {"code": "...", "message": "...", "fields": {...}}}

``fields`` is present only for validation errors and maps a field name to its
messages, so the frontend can highlight the exact inputs.
"""

from __future__ import annotations

import math
from typing import Any

from rest_framework import exceptions, serializers, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class ApiError(exceptions.APIException):
    """An error with an explicit code, status and optional extra payload.

    ``raise ApiError('account_exists', 'Account already exists.', status=409)``
    """

    def __init__(
        self,
        code: str,
        message: str,
        status: int = status.HTTP_400_BAD_REQUEST,
        **extra: Any,
    ) -> None:
        super().__init__(detail=message, code=code)
        self.status_code = status
        self.error_code = code
        self.extra = extra


def _first_code(codes: Any) -> str | None:
    if isinstance(codes, str):
        return codes
    if isinstance(codes, list) and codes:
        return _first_code(codes[0])
    if isinstance(codes, dict) and codes:
        return _first_code(next(iter(codes.values())))
    return None


def _messages(detail: Any) -> Any:
    if isinstance(detail, dict):
        return {key: _messages(value) for key, value in detail.items()}
    if isinstance(detail, list):
        return [_messages(item) for item in detail]
    return str(detail)


def api_exception_handler(exc: Exception, context: dict) -> Response | None:
    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # not an API error: let Django return a 500

    if isinstance(exc, ApiError):
        body = {'code': exc.error_code, 'message': str(exc.detail), **exc.extra}
    elif isinstance(exc, exceptions.ValidationError):
        detail = exc.detail
        if isinstance(detail, dict):
            fields = _messages(detail)
            non_field = fields.pop('non_field_errors', None)
            message = non_field[0] if non_field else 'Invalid input.'
            body = {'code': 'validation_error', 'message': message}
            if fields:
                body['fields'] = fields
        else:
            messages = _messages(detail)
            body = {
                'code': 'validation_error',
                'message': messages[0] if messages else 'Invalid input.',
            }
    elif isinstance(exc, exceptions.APIException):
        body = {
            'code': _first_code(exc.get_codes()) or 'error',
            'message': str(exc.detail),
        }
        if isinstance(exc, exceptions.Throttled) and exc.wait is not None:
            body['retry_after'] = math.ceil(exc.wait)  # seconds, for a UI timer
    else:  # Http404 / PermissionDenied from Django, already converted by DRF
        detail = response.data.get('detail', '') if isinstance(response.data, dict) else ''
        body = {
            'code': getattr(detail, 'code', None) or 'error',
            'message': str(detail),
        }

    response.data = {'error': body}
    return response


class ErrorDetailSerializer(serializers.Serializer):
    """OpenAPI description of the error body."""

    code = serializers.CharField()
    message = serializers.CharField()
    fields = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        required=False,
        help_text='Validation errors per field.',
    )
    retry_after = serializers.IntegerField(
        required=False, help_text='Seconds to wait (rate limits).'
    )


class ErrorSerializer(serializers.Serializer):
    error = ErrorDetailSerializer()
