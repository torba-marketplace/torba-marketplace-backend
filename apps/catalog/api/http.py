from __future__ import annotations

from django.http import HttpRequest, JsonResponse

from apps.catalog.contracts import DEFAULT_LOCALE, LOCALES, AppLocale

JSON_PARAMS = {'ensure_ascii': False}


def json_response(payload: object, status: int = 200) -> JsonResponse:
    return JsonResponse(
        payload, status=status, safe=False, json_dumps_params=JSON_PARAMS
    )


def error_response(
    code: str, message: str, status: int, **extra: object
) -> JsonResponse:
    return json_response({'error': {'code': code, 'message': message, **extra}}, status)


def read_locale(request: HttpRequest) -> AppLocale:
    value = (request.GET.get('lang') or '').strip()
    return value if value in LOCALES else DEFAULT_LOCALE
