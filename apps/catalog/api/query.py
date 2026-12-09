"""Розбір query-параметрів каталогу.

Дзеркало ``src/lib/catalog-query.ts``: кожна функція повторює поведінку
однойменного ``readNumber``/``readList``/``readPage``/``readSort``/``readDelivery``
з фронтенду. Жоден некоректний параметр не є помилкою — він тихо зводиться
до дефолту, бо так само робить клієнт при розборі ``URLSearchParams``.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Mapping

from apps.catalog.contracts import (
    DEFAULT_SORT,
    DELIVERY_OPTIONS,
    SORT_OPTIONS,
    DeliveryOption,
    SortOption,
)

Number = int | float


@dataclass(frozen=True)
class CatalogQuery:
    """Нормалізований стан фільтрів каталогу."""

    category: str | None
    sub: str | None
    min: Number | None
    max: Number | None
    sellers: tuple[str, ...]
    delivery: tuple[DeliveryOption, ...]
    page: int
    sort: SortOption


def read_text(raw: str | None) -> str | None:
    """``params.get(name)?.trim() || null``."""
    value = (raw or '').strip()
    return value or None


def read_number(raw: str | None) -> Number | None:
    """``Number(value)`` з відсіюванням NaN та нескінченностей."""
    value = (raw or '').strip()
    if not value:
        return None
    try:
        parsed = float(value)
    except ValueError:
        return None
    if not isfinite(parsed):
        return None
    return int(parsed) if parsed.is_integer() else parsed


def read_list(raw: str | None) -> tuple[str, ...]:
    """Список через кому без порожніх елементів і без дублікатів, порядок збережено."""
    if not raw:
        return ()
    seen: dict[str, None] = {}
    for item in raw.split(','):
        value = item.strip()
        if value:
            seen.setdefault(value, None)
    return tuple(seen)


def read_page(raw: str | None) -> int:
    """Неціле, нечислове або менше за одиницю значення дає першу сторінку."""
    value = (raw or '').strip()
    try:
        parsed = float(value)
    except ValueError:
        return 1
    if not isfinite(parsed) or not parsed.is_integer() or parsed < 1:
        return 1
    return int(parsed)


def read_sort(raw: str | None) -> SortOption:
    """Невідоме сортування зводиться до ``recommended``."""
    value = (raw or '').strip()
    return value if value in SORT_OPTIONS else DEFAULT_SORT


def read_delivery(raw: str | None) -> tuple[DeliveryOption, ...]:
    """Лишає тільки відомі опції доставки, зберігаючи порядок запиту."""
    return tuple(item for item in read_list(raw) if item in DELIVERY_OPTIONS)


def parse_catalog_query(params: Mapping[str, str]) -> CatalogQuery:
    """Збирає ``CatalogQuery`` з ``request.GET``."""
    return CatalogQuery(
        category=read_text(params.get('category')),
        sub=read_text(params.get('sub')),
        min=read_number(params.get('min')),
        max=read_number(params.get('max')),
        sellers=read_list(params.get('sellers')),
        delivery=read_delivery(params.get('delivery')),
        page=read_page(params.get('page')),
        sort=read_sort(params.get('sort')),
    )
