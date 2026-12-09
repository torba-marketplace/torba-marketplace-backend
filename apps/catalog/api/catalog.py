"""Catalog endpoints: the product page and the category facets.

``catalog_products`` repeats ``filterCatalogProducts`` + ``paginateCatalog``
(``src/lib/filter-catalog.ts``), ``catalog_filters`` returns the per-category
static ``CatalogCategoryFilters`` object from ``src/data/catalog-filters.ts``:
counters are computed over the whole category and do not depend on the active
filters.
"""

from __future__ import annotations

from math import ceil

from django.db.models import Count, Max, Min, Q, QuerySet
from django.http import HttpRequest, HttpResponse
from django.views.decorators.http import require_GET

from apps.catalog.api.http import error_response, json_response, read_locale
from apps.catalog.api.query import CatalogQuery, parse_catalog_query
from apps.catalog.contracts import (
    CATALOG_PAGE_SIZE,
    DELIVERY_OPTIONS,
    CatalogCategoryFilters,
    CatalogPageSlice,
    SortOption,
)
from apps.catalog.models import Category, Location, Product
from apps.catalog.serializers import CARD_RELATIONS, catalog_product

SORT_ORDERING: dict[SortOption, tuple[str, ...]] = {
    'recommended': ('position', 'id'),
    'price-asc': ('price', 'id'),
    'price-desc': ('-price', 'id'),
    'newest': ('-created_at', 'id'),
}

DELIVERY_FIELDS: dict[str, str] = {
    'delivery': 'has_delivery',
    'pickup': 'has_pickup',
}

CATEGORY_NOT_FOUND = 'category_not_found'


def in_root_category(slug: str) -> Q:
    """The product belongs to a root category through a subcategory or directly."""
    return Q(category__parent_id=slug) | Q(category_id=slug, category__parent__isnull=True)


def catalog_scope() -> QuerySet[Product]:
    return Product.objects.filter(in_catalog=True)


def price_bounds(scope: QuerySet[Product]) -> tuple[int, int]:
    """Price bounds of the selection; an empty selection yields ``(0, 0)``."""
    stats = scope.order_by().aggregate(low=Min('price'), high=Max('price'))
    return stats['low'] or 0, stats['high'] or 0


def price_window(query: CatalogQuery, bounds: tuple[int, int]) -> tuple[float, float]:
    """``priceWindow``: missing bounds come from the category, inverted ones are swapped."""
    low = bounds[0] if query.min is None else query.min
    high = bounds[1] if query.max is None else query.max
    return min(low, high), max(low, high)


def apply_filters(scope: QuerySet[Product], query: CatalogQuery) -> QuerySet[Product]:
    """Subcategory is an exact match, sellers are a union, delivery is an intersection."""
    items = scope
    if query.sub:
        items = items.filter(category_id=query.sub)
    low, high = price_window(query, price_bounds(scope))
    items = items.filter(price__gte=low, price__lte=high)
    if query.sellers:
        items = items.filter(seller_id__in=query.sellers)
    for option in query.delivery:
        items = items.filter(**{DELIVERY_FIELDS[option]: True})
    return items


def category_missing(slug: str) -> HttpResponse:
    return error_response(
        CATEGORY_NOT_FOUND, f'Category "{slug}" was not found.', 404, slug=slug
    )


@require_GET
def catalog_products(request: HttpRequest) -> HttpResponse:
    """``GET /api/catalog/products`` -> ``CatalogPageSlice``."""
    lang = read_locale(request)
    query = parse_catalog_query(request.GET)

    scope = catalog_scope()
    if query.category:
        if not Category.objects.filter(pk=query.category).exists():
            return category_missing(query.category)
        scope = scope.filter(in_root_category(query.category))

    items = apply_filters(scope, query).order_by(*SORT_ORDERING[query.sort])

    total = items.count()
    page_count = max(1, ceil(total / CATALOG_PAGE_SIZE))
    page = min(max(query.page, 1), page_count)
    start = 0 if total == 0 else (page - 1) * CATALOG_PAGE_SIZE
    rows = list(
        items.select_related(*CARD_RELATIONS).prefetch_related('images')[
            start : start + CATALOG_PAGE_SIZE
        ]
    )

    payload: CatalogPageSlice = {
        'items': [catalog_product(product, lang) for product in rows],
        'page': page,
        'pageCount': page_count,
        'from': 0 if total == 0 else start + 1,
        'to': start + len(rows),
        'total': total,
    }
    return json_response(payload)


def default_location_id() -> str:
    location_id = (
        Location.objects.filter(is_default=True).values_list('pk', flat=True).first()
    )
    return location_id or ''


def dominant_location_id(scope: QuerySet[Product]) -> str:
    """The most frequent location of the category; ties go to the lexicographically smaller id."""
    rows = (
        scope.exclude(location_id=None)
        .order_by()
        .values_list('location_id')
        .annotate(count=Count('pk'))
    )
    ranked = sorted(rows, key=lambda row: (-row[1], row[0]))
    return ranked[0][0] if ranked else default_location_id()


@require_GET
def catalog_filters(request: HttpRequest) -> HttpResponse:
    """``GET /api/catalog/filters`` -> ``CatalogCategoryFilters`` of the root category."""
    slug = (request.GET.get('category') or '').strip()
    category = Category.objects.filter(pk=slug).first() if slug else None
    if category is None or category.parent_id is not None:
        return category_missing(slug)

    scope = catalog_scope().filter(in_root_category(slug))
    stats = scope.order_by().aggregate(
        total=Count('pk'),
        low=Min('price'),
        high=Max('price'),
        delivery=Count('pk', filter=Q(has_delivery=True)),
        pickup=Count('pk', filter=Q(has_pickup=True)),
    )

    sub_counts = dict(
        scope.order_by().values_list('category_id').annotate(count=Count('pk'))
    )
    children = category.children.order_by('position', 'name_uk', 'slug')
    subcategories = [
        {'slug': child.slug, 'count': sub_counts.get(child.slug, 0)}
        for child in children
    ]

    seller_rows = (
        scope.order_by()
        .values('seller_id', 'seller__name', 'seller__position')
        .annotate(count=Count('pk'))
    )
    sellers = [
        {'id': row['seller_id'], 'name': row['seller__name'], 'count': row['count']}
        for row in sorted(
            seller_rows, key=lambda row: (row['seller__position'], row['seller_id'])
        )
    ]

    payload: CatalogCategoryFilters = {
        'categorySlug': slug,
        'totalCount': stats['total'],
        'price': {
            'min': stats['low'] or 0,
            'max': stats['high'] or 0,
            'currency': 'UAH',
        },
        'subcategories': subcategories,
        'sellers': sellers,
        'locationId': dominant_location_id(scope),
        'delivery': [
            {'id': option, 'count': stats[option]} for option in DELIVERY_OPTIONS
        ],
    }
    return json_response(payload)
