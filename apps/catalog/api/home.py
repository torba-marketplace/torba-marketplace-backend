"""Ендпоінти головної сторінки та довідників.

``GET /api/home`` віддає ``HomeFeed`` (``src/types/home.ts``),
``GET /api/categories`` — дерево ``CatalogCategory[]`` (``src/config/categories.ts``),
``GET /api/locations`` — ``LocationsResponse`` для перемикача міст
(``src/config/locations.ts``).
"""

from __future__ import annotations

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

from apps.catalog import localization as loc
from apps.catalog import serializers
from apps.catalog.api.http import json_response, read_locale
from apps.catalog.contracts import (
    AppLocale,
    CatalogCategory,
    CatalogLink,
    HomeBanner,
    HomeCategory,
    HomeFeed,
    HomeProduct,
    LocationsResponse,
)
from apps.catalog.models import Banner, Category, Location, Product


def home_banner(banner: Banner) -> HomeBanner:
    """``subtitle`` і ``textTone`` — опційні: порожнє значення не стає ключем
    із ``null``, а зникає з відповіді."""
    payload: HomeBanner = {
        'id': banner.id,
        'title': loc.field(banner, 'title'),
        'href': banner.href,
        'imageUrl': banner.image_url,
        'variant': banner.variant,
    }
    subtitle = loc.optional_field(banner, 'subtitle')
    if subtitle is not None:
        payload['subtitle'] = subtitle
    if banner.text_tone:
        payload['textTone'] = banner.text_tone
    return payload


def home_category(category: Category) -> HomeCategory:
    """``id`` дорівнює слагу: фронт тримає обидва ключі в ``HomeCategory``."""
    return {
        'id': category.slug,
        'slug': category.slug,
        'name': loc.field(category, 'name'),
        'imageUrl': category.icon_url,
    }


def active_banners() -> list[HomeBanner]:
    rows = Banner.objects.filter(is_active=True).order_by('position', 'id')
    return [home_banner(row) for row in rows]


def popular_categories() -> list[HomeCategory]:
    rows = Category.objects.filter(
        parent__isnull=True, featured_position__isnull=False
    ).order_by('featured_position', 'slug')
    return [home_category(row) for row in rows]


def trending_products(lang: AppLocale) -> list[HomeProduct]:
    rows = (
        Product.objects.filter(home_position__isnull=False)
        .select_related(*serializers.CARD_RELATIONS)
        .prefetch_related('images')
        .order_by('home_position', 'id')
    )
    return [serializers.home_product(row, lang) for row in rows]


@require_GET
def home_feed(request: HttpRequest) -> JsonResponse:
    """``GET /api/home`` -> ``HomeFeed``."""
    lang = read_locale(request)
    payload: HomeFeed = {
        'banners': active_banners(),
        'popularCategories': popular_categories(),
        'trending': trending_products(lang),
    }
    return json_response(payload)


@require_GET
def categories(request: HttpRequest) -> JsonResponse:
    """``GET /api/categories`` -> ``CatalogCategory[]``.

    Дерево збирається в памʼяті з одного запиту, тому діти не тягнуть
    окремий SELECT на кожен корінь.
    """
    rows = list(Category.objects.order_by('position', 'slug'))
    roots: list[CatalogCategory] = []
    children: dict[str, list[CatalogLink]] = {}
    for row in rows:
        if row.parent_id is None:
            node: CatalogCategory = {**serializers.category_link(row), 'children': []}
            children[row.slug] = node['children']
            roots.append(node)
    for row in rows:
        bucket = children.get(row.parent_id) if row.parent_id else None
        if bucket is not None:
            bucket.append(serializers.category_link(row))
    return json_response(roots)


@require_GET
def locations(request: HttpRequest) -> JsonResponse:
    """``GET /api/locations`` -> ``LocationsResponse``.

    ``popular`` і ``defaultLocationId`` рахуються з того самого набору рядків,
    щоб не робити три запити заради одного довідника.
    """
    rows = list(Location.objects.order_by('position', 'city_uk'))
    default_id = next((row.id for row in rows if row.is_default), '')
    payload: LocationsResponse = {
        'locations': [serializers.city_location(row) for row in rows],
        'popular': [
            serializers.city_location(row)
            for row in sorted(
                (row for row in rows if row.popular_position is not None),
                key=lambda row: (row.popular_position, row.id),
            )
        ],
        'defaultLocationId': default_id,
    }
    return json_response(payload)
