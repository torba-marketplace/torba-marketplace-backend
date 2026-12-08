from __future__ import annotations

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

from apps.catalog.query import QueryValidationError, parse_catalog_query
from apps.catalog.selectors import CategoryNotFound, build_catalog_page

_JSON_PARAMS = {'ensure_ascii': False}


def _error(code: str, message: str, status: int, **extra: object) -> JsonResponse:
    payload = {'error': {'code': code, 'message': message, **extra}}
    return JsonResponse(payload, status=status, json_dumps_params=_JSON_PARAMS)


@require_GET
def catalog(request: HttpRequest) -> JsonResponse:
    """``GET /api/catalog`` — товари категорії з фільтрами, сортуванням, пагінацією."""
    try:
        params = parse_catalog_query(request.GET)
    except QueryValidationError as exc:
        return _error(
            'invalid_query',
            'Некоректні параметри запиту.',
            400,
            fields=exc.errors,
        )

    try:
        payload = build_catalog_page(params)
    except CategoryNotFound as exc:
        return _error(
            'category_not_found',
            f'Категорію «{exc.slug}» не знайдено.',
            404,
        )

    return JsonResponse(payload, json_dumps_params=_JSON_PARAMS)
