"""Розбір і валідація query-параметрів ``GET /api/catalog``."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.http import QueryDict

from apps.catalog.contracts import (
    DEFAULT_LIMIT,
    DEFAULT_PAGE,
    DEFAULT_SORT,
    DELIVERY_OPTIONS,
    MAX_LIMIT,
    SORT_OPTIONS,
)


class QueryValidationError(Exception):
    """Кілька помилок валідації одразу, щоб фронт бачив усі поля за один запит."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__('invalid catalog query')
        self.errors = errors


@dataclass(frozen=True, slots=True)
class CatalogQueryParams:
    category: str | None = None
    subcategory: tuple[str, ...] = ()
    price_min: Decimal | None = None
    price_max: Decimal | None = None
    sellers: tuple[str, ...] = ()
    location: tuple[str, ...] = ()
    delivery: tuple[str, ...] = ()
    sort: str = DEFAULT_SORT
    page: int = DEFAULT_PAGE
    limit: int = DEFAULT_LIMIT

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit


def _multi_values(params: QueryDict, key: str) -> tuple[str, ...]:
    """``?a=x,y&a=z`` -> ``('x', 'y', 'z')`` зі збереженням порядку й без дублів."""
    seen: dict[str, None] = {}
    for raw in params.getlist(key):
        for chunk in raw.split(','):
            value = chunk.strip()
            if value:
                seen.setdefault(value, None)
    return tuple(seen)


def _single_value(params: QueryDict, key: str) -> str | None:
    value = (params.get(key) or '').strip()
    return value or None


def _parse_decimal(raw: str, key: str, errors: dict[str, str]) -> Decimal | None:
    try:
        value = Decimal(raw)
    except (InvalidOperation, ValueError):
        errors[key] = 'Очікується число.'
        return None
    if not value.is_finite():
        errors[key] = 'Очікується скінченне число.'
        return None
    if value < 0:
        errors[key] = 'Значення не може бути відʼємним.'
        return None
    return value


def _parse_int(
    raw: str,
    key: str,
    errors: dict[str, str],
    *,
    minimum: int,
    maximum: int | None = None,
) -> int | None:
    try:
        value = int(raw)
    except ValueError:
        errors[key] = 'Очікується ціле число.'
        return None
    if value < minimum:
        errors[key] = f'Мінімальне значення — {minimum}.'
        return None
    if maximum is not None and value > maximum:
        errors[key] = f'Максимальне значення — {maximum}.'
        return None
    return value


def parse_catalog_query(params: QueryDict) -> CatalogQueryParams:
    """Повертає нормалізовані параметри або кидає :class:`QueryValidationError`."""
    errors: dict[str, str] = {}

    price_min = price_max = None
    if (raw := _single_value(params, 'priceMin')) is not None:
        price_min = _parse_decimal(raw, 'priceMin', errors)
    if (raw := _single_value(params, 'priceMax')) is not None:
        price_max = _parse_decimal(raw, 'priceMax', errors)
    if price_min is not None and price_max is not None and price_min > price_max:
        errors['priceMin'] = 'priceMin не може бути більшим за priceMax.'

    page = DEFAULT_PAGE
    if (raw := _single_value(params, 'page')) is not None:
        parsed = _parse_int(raw, 'page', errors, minimum=1)
        page = parsed if parsed is not None else DEFAULT_PAGE

    limit = DEFAULT_LIMIT
    if (raw := _single_value(params, 'limit')) is not None:
        parsed = _parse_int(raw, 'limit', errors, minimum=1, maximum=MAX_LIMIT)
        limit = parsed if parsed is not None else DEFAULT_LIMIT

    sort = DEFAULT_SORT
    if (raw := _single_value(params, 'sort')) is not None:
        if raw not in SORT_OPTIONS:
            errors['sort'] = f'Дозволені значення: {", ".join(SORT_OPTIONS)}.'
        else:
            sort = raw

    delivery = _multi_values(params, 'delivery')
    if unknown := [value for value in delivery if value not in DELIVERY_OPTIONS]:
        errors['delivery'] = (
            f'Невідомі значення: {", ".join(unknown)}. '
            f'Дозволені: {", ".join(DELIVERY_OPTIONS)}.'
        )

    if errors:
        raise QueryValidationError(errors)

    return CatalogQueryParams(
        category=_single_value(params, 'category'),
        subcategory=_multi_values(params, 'subcategory'),
        price_min=price_min,
        price_max=price_max,
        sellers=_multi_values(params, 'sellers'),
        location=_multi_values(params, 'location'),
        delivery=delivery,
        sort=sort,
        page=page,
        limit=limit,
    )
