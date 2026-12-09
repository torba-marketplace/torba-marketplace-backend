"""Catalog query parameter parsing.

A mirror of ``src/lib/catalog-query.ts``: every function repeats the behaviour of
the matching ``readNumber``/``readList``/``readPage``/``readSort``/``readDelivery``
on the frontend. No invalid parameter is an error — it silently falls back to the
default, because the client does the same when parsing ``URLSearchParams``.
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
    """Normalized state of the catalog filters."""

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
    """``Number(value)`` with NaN and infinities filtered out."""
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
    """Comma-separated list without empty items or duplicates, order preserved."""
    if not raw:
        return ()
    seen: dict[str, None] = {}
    for item in raw.split(','):
        value = item.strip()
        if value:
            seen.setdefault(value, None)
    return tuple(seen)


def read_page(raw: str | None) -> int:
    """A non-integer, non-numeric or sub-one value yields the first page."""
    value = (raw or '').strip()
    try:
        parsed = float(value)
    except ValueError:
        return 1
    if not isfinite(parsed) or not parsed.is_integer() or parsed < 1:
        return 1
    return int(parsed)


def read_sort(raw: str | None) -> SortOption:
    """An unknown sort option falls back to ``recommended``."""
    value = (raw or '').strip()
    return value if value in SORT_OPTIONS else DEFAULT_SORT


def read_delivery(raw: str | None) -> tuple[DeliveryOption, ...]:
    """Keeps only known delivery options, preserving the request order."""
    return tuple(item for item in read_list(raw) if item in DELIVERY_OPTIONS)


def parse_catalog_query(params: Mapping[str, str]) -> CatalogQuery:
    """Builds a ``CatalogQuery`` from ``request.GET``."""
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
