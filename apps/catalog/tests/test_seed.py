"""Checks for ``seed_catalog``: the database must mirror the frontend mocks.

The expected numbers are duplicated as literals from
`torba-marketplace-frontend/src/data/catalog-filters.ts` and `data/home.ts`
instead of being imported from the command - otherwise the test would compare
the seed against itself.
"""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import call_command
from django.db.models import Count, Max, Min

from apps.catalog.models import Banner, Category, Location, Product

CATEGORY_TOTALS = {
    'furniture': 10,
    'clothing': 20,
    'electronics': 20,
    'lighting': 15,
    'power': 16,
    'garden': 18,
}

PRICE_BOUNDS = {
    'furniture': (80, 8750),
    'clothing': (250, 6900),
    'electronics': (499, 56000),
    'lighting': (180, 14800),
    'power': (390, 89900),
    'garden': (120, 24000),
}

SELLER_COUNTS = {
    'furniture': {'charge34': 3, 'superstore': 3, 'megamarty': 3, 'non-di': 1},
    'clothing': {'charge34': 6, 'superstore': 8, 'megamarty': 4, 'non-di': 2},
    'electronics': {'charge34': 7, 'superstore': 5, 'megamarty': 6, 'non-di': 2},
    'lighting': {'charge34': 4, 'superstore': 5, 'megamarty': 4, 'non-di': 2},
    'power': {'charge34': 8, 'superstore': 3, 'megamarty': 4, 'non-di': 1},
    'garden': {'charge34': 4, 'superstore': 7, 'megamarty': 5, 'non-di': 2},
}

OFFER_COUNTS = {
    'furniture': (3, 3),
    'clothing': (12, 5),
    'electronics': (14, 4),
    'lighting': (9, 3),
    'power': (11, 2),
    'garden': (10, 6),
}

SUBCATEGORY_COUNTS = {
    'furniture': {'chairs': 2, 'sofas': 2, 'beds': 2, 'storage': 2, 'tables': 2},
    'clothing': {'tshirts': 4, 'shirts': 3, 'trousers': 5, 'outerwear': 2, 'shoes': 6},
    'electronics': {'scooters': 3, 'kitchen': 4, 'laptops': 6, 'chargers': 5, 'smartwatches': 2},
    'lighting': {'lamps': 5, 'fixtures': 3, 'led': 4, 'chandeliers': 2, 'nightlights': 1},
    'power': {'stations': 4, 'generators': 2, 'powerbanks': 6, 'solar': 3, 'inverters': 1},
    'garden': {'equipment': 3, 'irrigation': 2, 'plants': 8, 'pools': 1, 'tools': 4},
}

FEATURED_CATEGORY_SLUGS = ('furniture', 'lighting', 'garden', 'electronics', 'clothing', 'power')

TOTAL_CATALOG_PRODUCTS = 99


def seed(*args: str) -> None:
    call_command('seed_catalog', *args, stdout=StringIO())


@pytest.fixture
def seeded(db) -> None:
    seed('--reset')


def grouped(**filters) -> dict[str, int]:
    rows = (
        Product.objects.filter(in_catalog=True, **filters)
        .values('category__parent')
        .order_by()
        .annotate(total=Count('id'))
    )
    return {row['category__parent']: row['total'] for row in rows}


def test_catalog_products_total(seeded: None) -> None:
    assert Product.objects.filter(in_catalog=True).count() == TOTAL_CATALOG_PRODUCTS


def test_products_per_category(seeded: None) -> None:
    assert grouped() == CATEGORY_TOTALS


def test_products_per_subcategory(seeded: None) -> None:
    rows = (
        Product.objects.filter(in_catalog=True)
        .values('category__parent', 'category')
        .order_by()
        .annotate(total=Count('id'))
    )
    actual: dict[str, dict[str, int]] = {}
    for row in rows:
        actual.setdefault(row['category__parent'], {})[row['category']] = row['total']

    assert actual == SUBCATEGORY_COUNTS


def test_price_bounds_per_category(seeded: None) -> None:
    rows = (
        Product.objects.filter(in_catalog=True)
        .values('category__parent')
        .order_by()
        .annotate(low=Min('price'), high=Max('price'))
    )
    actual = {row['category__parent']: (row['low'], row['high']) for row in rows}

    assert actual == PRICE_BOUNDS


def test_seller_counts_per_category(seeded: None) -> None:
    rows = (
        Product.objects.filter(in_catalog=True)
        .values('category__parent', 'seller')
        .order_by()
        .annotate(total=Count('id'))
    )
    actual: dict[str, dict[str, int]] = {}
    for row in rows:
        actual.setdefault(row['category__parent'], {})[row['seller']] = row['total']

    assert actual == SELLER_COUNTS


def test_delivery_and_pickup_counts(seeded: None) -> None:
    delivery = grouped(has_delivery=True)
    pickup = grouped(has_pickup=True)
    actual = {slug: (delivery[slug], pickup[slug]) for slug in OFFER_COUNTS}

    assert actual == OFFER_COUNTS


def test_catalog_products_are_leaves(seeded: None) -> None:
    assert not Product.objects.filter(category__parent__isnull=True).exists()


def test_catalog_product_matches_mock_formula(seeded: None) -> None:
    first = Product.objects.get(id='furniture-chairs-1')

    assert first.title_uk == 'Стільці та сидіння 1'
    assert (first.price, first.old_price) == (80, 108)
    assert first.badge == ''
    assert first.availability == 'delivery_date'
    assert first.available_from.isoformat() == '2027-01-20'
    assert first.created_at.isoformat() == '2026-10-28T00:00:00+00:00'
    assert [image.url for image in first.images.all()] == ['/image/home/product-1.png']


def test_featured_product(seeded: None) -> None:
    product = Product.objects.get(id='kreslo-laguna')

    assert product.title_uk == 'Крісло Лагуна'
    assert product.price == 32000
    assert product.old_price == 68500
    assert product.in_catalog is False
    assert product.images.count() == 5
    assert product.specs.count() == 6
    assert product.seller_id == 'charge34'
    assert product.delivery_eta.isoformat() == '2027-01-27'


def test_designer_cards(seeded: None) -> None:
    cards = Product.objects.filter(
        id__in=(
            'divan-artemis',
            'krislo-viktoriia',
            'divan-olimp',
            'krislo-sirius',
            'divan-elehiia',
            'krislo-rio',
            'divan-kaskad',
            'krislo-mirazh',
            'namet-3',
            'krislo-bonro',
        )
    )

    assert cards.count() == 10
    assert cards.filter(in_catalog=True).count() == 0


def test_home_products(seeded: None) -> None:
    products = Product.objects.filter(home_position__isnull=False).order_by('home_position')

    assert [product.id for product in products] == ['p1', 'p2', 'p3', 'p4', 'p5', 'p6', 'p7', 'p8']
    assert [product.home_position for product in products] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert products.filter(in_catalog=True).count() == 0


def test_banners(seeded: None) -> None:
    banners = Banner.objects.order_by('position')

    assert [banner.id for banner in banners] == ['winter', 'holiday', 'black-friday', 'sale']
    assert [banner.variant for banner in banners] == ['wide', 'wide', 'wide', 'side']


def test_featured_categories(seeded: None) -> None:
    categories = Category.objects.filter(featured_position__isnull=False).order_by('featured_position')

    assert [category.slug for category in categories] == list(FEATURED_CATEGORY_SLUGS)
    assert all(category.icon_url for category in categories)


def test_category_tree(seeded: None) -> None:
    assert Category.objects.filter(parent__isnull=True).count() == 6
    assert Category.objects.filter(parent__isnull=False).count() == 30


def test_single_default_location(seeded: None) -> None:
    defaults = Location.objects.filter(is_default=True)

    assert [location.id for location in defaults] == ['kyiv']
    assert Location.objects.count() == 49
    popular = Location.objects.filter(popular_position__isnull=False).order_by(
        'popular_position'
    )
    assert [location.id for location in popular] == [
        'kryvyi-rih',
        'mykolaiv',
        'boyarka',
        'zhytomyr',
        'ivano-frankivsk',
    ]


def test_seed_is_idempotent(seeded: None) -> None:
    before = (
        Product.objects.count(),
        Category.objects.count(),
        Location.objects.count(),
        Banner.objects.count(),
    )

    seed()

    after = (
        Product.objects.count(),
        Category.objects.count(),
        Location.objects.count(),
        Banner.objects.count(),
    )

    assert before == after
    assert Product.objects.filter(in_catalog=True).count() == TOTAL_CATALOG_PRODUCTS
    assert Product.objects.get(id='kreslo-laguna').images.count() == 5
