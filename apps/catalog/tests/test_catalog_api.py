"""Tests for the catalog endpoints.

The fixtures are local to this file: the project has no shared conftest with data.
Expectations are cross-checked against the frontend ``src/lib/catalog-query.ts``,
``src/lib/filter-catalog.ts`` and ``src/types/catalog-filters.ts``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from apps.catalog.models import Category, Location, Product, ProductImage, Seller

pytestmark = pytest.mark.django_db

PRODUCTS_URL = '/api/catalog/products'
FILTERS_URL = '/api/catalog/filters'

START = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

FURNITURE = (
    ('p01', 'sofas', 's-alpha', 1000, True, False, 'kyiv', 5),
    ('p02', 'sofas', 's-beta', 2000, True, True, 'kyiv', 1),
    ('p03', 'chairs', 's-gamma', 3000, False, True, 'lviv', 2),
    ('p04', 'chairs', 's-alpha', 1500, True, True, 'lviv', 3),
    ('p05', 'sofas', 's-beta', 2500, False, False, 'kyiv', 4),
    ('p06', 'chairs', 's-gamma', 4000, True, True, 'kyiv', 0),
    ('p07', 'sofas', 's-alpha', 500, True, False, 'lviv', 6),
    ('p08', 'chairs', 's-beta', 5000, True, True, 'kyiv', 7),
    ('p09', 'sofas', 's-gamma', 1200, False, True, 'kyiv', 8),
    ('p10', 'chairs', 's-alpha', 1800, True, False, 'kyiv', 9),
    ('p11', 'sofas', 's-beta', 2200, True, True, 'lviv', 9),
    ('p12', 'chairs', 's-gamma', 900, False, False, 'kyiv', 12),
    ('p13', 'chairs', 's-alpha', 3000, True, False, 'kyiv', 13),
)

DECOR = (
    ('d01', 'rugs', 's-alpha', 700, True, True, 'kyiv', 0),
    ('d02', 'rugs', 's-beta', 7000, False, False, 'lviv', 1),
)


def make_category(
    slug: str, name_uk: str, name_en: str, position: int, parent: Category | None = None
):
    return Category.objects.create(
        slug=slug,
        name_uk=name_uk,
        name_en=name_en,
        parent=parent,
        position=position,
    )


def make_product(spec: tuple, order: int, **overrides) -> Product:
    product_id, category_id, seller_id, price, delivery, pickup, location_id, position = spec
    fields = {
        'id': product_id,
        'title_uk': f'Товар {product_id}',
        'title_en': f'Product {product_id}',
        'category_id': category_id,
        'seller_id': seller_id,
        'location_id': location_id,
        'price': price,
        'has_delivery': delivery,
        'has_pickup': pickup,
        'position': position,
        'created_at': START + timedelta(days=order),
    }
    fields.update(overrides)
    return Product.objects.create(**fields)


@pytest.fixture(autouse=True)
def catalog_data() -> None:
    Location.objects.create(
        id='kyiv',
        city_uk='Київ',
        city_en='Kyiv',
        region_uk='Київська область',
        region_en='Kyiv region',
        is_default=True,
        position=0,
    )
    Location.objects.create(
        id='lviv',
        city_uk='Львів',
        city_en='Lviv',
        region_uk='Львівська область',
        region_en='Lviv region',
        position=1,
    )
    for position, (seller_id, name) in enumerate(
        (
            ('s-gamma', 'Gamma'),
            ('s-alpha', 'Alpha'),
            ('s-beta', 'Beta'),
        )
    ):
        Seller.objects.create(id=seller_id, name=name, position=position)

    furniture = make_category('furniture', 'Меблі', 'Furniture', 0)
    make_category('sofas', 'Дивани', 'Sofas', 0, furniture)
    make_category('chairs', 'Стільці', 'Chairs', 1, furniture)
    make_category('tables', 'Столи', 'Tables', 2, furniture)
    decor = make_category('decor', 'Декор', 'Decor', 1)
    make_category('rugs', 'Килими', 'Rugs', 0, decor)

    for order, spec in enumerate(FURNITURE + DECOR, start=1):
        make_product(spec, order)

    make_product(
        ('p-hidden', 'sofas', 's-alpha', 50, True, True, 'kyiv', 0),
        99,
        in_catalog=False,
    )
    ProductImage.objects.create(product_id='p01', url='/images/p01.webp', position=0)


def page(client, **params) -> dict:
    response = client.get(PRODUCTS_URL, params)
    assert response.status_code == 200
    return response.json()


def ids(payload: dict) -> list[str]:
    return [item['id'] for item in payload['items']]


def all_ids(client, **params) -> list[str]:
    first = page(client, **params)
    collected = ids(first)
    for number in range(2, first['pageCount'] + 1):
        collected += ids(page(client, page=number, **params))
    return collected


def test_card_shape(client):
    payload = page(client, category='furniture', sub='sofas', sort='price-asc')
    card = payload['items'][0]

    assert card['id'] == 'p07'
    assert card['price'] == {'amount': 500, 'currency': 'UAH'}
    assert card['categorySlug'] == 'furniture'
    assert card['subcategorySlug'] == 'sofas'
    assert card['sellerId'] == 's-alpha'
    assert card['sellerName'] == 'Alpha'
    assert card['offers'] == ['delivery']
    assert card['location'] == 'Львів'
    assert card['categoryName'] == {'uk': 'Меблі', 'en': 'Furniture'}


def test_card_offers_both_and_cover(client):
    payload = page(client, category='furniture', sellers='s-beta', sort='price-asc')
    cards = {item['id']: item for item in payload['items']}

    assert cards['p02']['offers'] == ['delivery', 'pickup']
    assert cards['p05']['offers'] == []

    cover = page(client, category='furniture', sellers='s-alpha', sub='sofas')
    assert next(item for item in cover['items'] if item['id'] == 'p01')['imageUrl'] == (
        '/images/p01.webp'
    )


def test_locale_switches_titles(client):
    payload = page(client, category='furniture', sub='sofas', sort='price-asc', lang='en')
    card = payload['items'][0]

    assert card['title'] == 'Product p07'
    assert card['location'] == 'Lviv'


def test_category_filter_is_root_based(client):
    payload = page(client, category='furniture')

    assert payload['total'] == 13
    assert 'd01' not in all_ids(client, category='furniture')
    assert sorted(all_ids(client, category='decor')) == ['d01', 'd02']


def test_hidden_products_excluded(client):
    assert 'p-hidden' not in all_ids(client)


def test_sub_is_exact_match(client):
    payload = page(client, category='furniture', sub='sofas')

    assert payload['total'] == 6
    assert set(all_ids(client, category='furniture', sub='sofas')) == {
        'p01',
        'p02',
        'p05',
        'p07',
        'p09',
        'p11',
    }
    assert page(client, category='furniture', sub='tables')['total'] == 0


def test_delivery_is_intersection(client):
    both = page(client, category='furniture', delivery='delivery,pickup')

    assert both['total'] == 5
    assert set(all_ids(client, category='furniture', delivery='delivery,pickup')) == {
        'p02',
        'p04',
        'p06',
        'p08',
        'p11',
    }
    assert page(client, category='furniture', delivery='delivery')['total'] == 9
    assert page(client, category='furniture', delivery='pickup')['total'] == 7
    assert page(client, category='furniture', delivery='pickup,unknown')['total'] == 7
    assert page(client, category='furniture', delivery='')['total'] == 13


def test_sellers_are_union(client):
    payload = page(client, category='furniture', sellers='s-beta,s-gamma')

    assert payload['total'] == 8
    assert page(client, category='furniture', sellers='s-gamma')['total'] == 4
    assert page(client, category='furniture', sellers='s-missing')['total'] == 0


def test_price_bounds_are_inclusive(client):
    payload = page(client, category='furniture', min=1000, max=2000)

    assert set(all_ids(client, category='furniture', min=1000, max=2000)) == {
        'p01',
        'p02',
        'p09',
        'p04',
        'p10',
    }
    assert payload['total'] == 5
    assert page(client, category='furniture', min=500, max=500)['total'] == 1


def test_swapped_price_bounds(client):
    straight = page(client, category='furniture', min=1000, max=2000)
    swapped = page(client, category='furniture', min=2000, max=1000)

    assert ids(swapped) == ids(straight)
    assert swapped['total'] == straight['total']


def test_single_bound_falls_back_to_category_range(client):
    low_only = page(client, category='furniture', min=3000)
    high_only = page(client, category='furniture', max=1000)

    assert low_only['total'] == 4
    assert high_only['total'] == 3
    assert page(client, category='furniture', min='', max='nonsense')['total'] == 13


def test_bounds_without_category_cover_whole_catalog(client):
    payload = page(client)

    assert payload['total'] == 15
    assert payload['pageCount'] == 2
    assert 'd02' in all_ids(client)


def test_sort_recommended_is_default_and_stable(client):
    default = all_ids(client, category='furniture')

    assert default == all_ids(client, category='furniture', sort='recommended')
    assert default == all_ids(client, category='furniture', sort='unknown-sort')
    assert default == [
        'p06',
        'p02',
        'p03',
        'p04',
        'p05',
        'p01',
        'p07',
        'p08',
        'p09',
        'p10',
        'p11',
        'p12',
        'p13',
    ]


def test_sort_price_asc_breaks_ties_by_id(client):
    assert all_ids(client, category='furniture', sort='price-asc') == [
        'p07',
        'p12',
        'p01',
        'p09',
        'p04',
        'p10',
        'p02',
        'p11',
        'p05',
        'p03',
        'p13',
        'p06',
        'p08',
    ]


def test_sort_price_desc(client):
    ordered = all_ids(client, category='furniture', sort='price-desc')

    assert ordered[:4] == ['p08', 'p06', 'p03', 'p13']
    assert ordered[-1] == 'p07'


def test_sort_newest(client):
    assert all_ids(client, category='furniture', sort='newest') == [
        f'p{number:02d}' for number in range(13, 0, -1)
    ]


def test_pagination_slice(client):
    first = page(client, category='furniture')
    second = page(client, category='furniture', page=2)

    assert (first['page'], first['pageCount'], first['from'], first['to']) == (1, 2, 1, 9)
    assert len(first['items']) == 9
    assert (second['page'], second['from'], second['to'], second['total']) == (2, 10, 13, 13)
    assert len(second['items']) == 4
    assert set(ids(first)) & set(ids(second)) == set()


def test_page_is_clamped(client):
    beyond = page(client, category='furniture', page=99)
    zero = page(client, category='furniture', page=0)
    broken = page(client, category='furniture', page='2.5')

    assert beyond['page'] == 2
    assert ids(beyond) == ids(page(client, category='furniture', page=2))
    assert zero['page'] == 1
    assert broken['page'] == 1


def test_empty_result_slice(client):
    payload = page(client, category='furniture', sellers='s-missing')

    assert payload == {
        'items': [],
        'page': 1,
        'pageCount': 1,
        'from': 0,
        'to': 0,
        'total': 0,
    }


def test_unknown_category_returns_404(client):
    response = client.get(PRODUCTS_URL, {'category': 'ghost'})

    assert response.status_code == 404
    assert response.json()['error']['code'] == 'category_not_found'


def test_query_count_does_not_grow(client, django_assert_max_num_queries):
    with django_assert_max_num_queries(6):
        client.get(PRODUCTS_URL, {'category': 'furniture', 'sub': 'tables'})

    with django_assert_max_num_queries(6):
        client.get(PRODUCTS_URL, {'category': 'furniture'})

    with django_assert_max_num_queries(6):
        client.get(PRODUCTS_URL, {'category': 'furniture', 'page': 2})

    for number in range(100, 160):
        make_product(
            (f'x{number}', 'sofas', 's-beta', 1000 + number, True, True, 'lviv', number),
            number,
        )

    with django_assert_max_num_queries(6):
        response = client.get(PRODUCTS_URL, {'category': 'furniture'})

    assert response.json()['total'] == 73
    assert len(response.json()['items']) == 9

    with django_assert_max_num_queries(6):
        client.get(FILTERS_URL, {'category': 'furniture'})


def filters(client, **params) -> dict:
    response = client.get(FILTERS_URL, params)
    assert response.status_code == 200
    return response.json()


def test_filters_payload(client):
    payload = filters(client, category='furniture')

    assert payload['categorySlug'] == 'furniture'
    assert payload['totalCount'] == 13
    assert payload['price'] == {'min': 500, 'max': 5000, 'currency': 'UAH'}
    assert payload['subcategories'] == [
        {'slug': 'sofas', 'count': 6},
        {'slug': 'chairs', 'count': 7},
        {'slug': 'tables', 'count': 0},
    ]
    assert payload['sellers'] == [
        {'id': 's-gamma', 'name': 'Gamma', 'count': 4},
        {'id': 's-alpha', 'name': 'Alpha', 'count': 5},
        {'id': 's-beta', 'name': 'Beta', 'count': 4},
    ]
    assert payload['locationId'] == 'kyiv'
    assert payload['delivery'] == [
        {'id': 'delivery', 'count': 9},
        {'id': 'pickup', 'count': 7},
    ]


def test_filters_ignore_other_params(client):
    plain = filters(client, category='furniture')
    noisy = filters(
        client,
        category='furniture',
        sub='sofas',
        sellers='s-beta',
        delivery='pickup',
        min=1000,
        max=1200,
        page=2,
        sort='price-desc',
    )

    assert noisy == plain


def test_filters_empty_category(client):
    Product.objects.filter(category__parent_id='decor').delete()
    payload = filters(client, category='decor')

    assert payload['totalCount'] == 0
    assert payload['price'] == {'min': 0, 'max': 0, 'currency': 'UAH'}
    assert payload['subcategories'] == [{'slug': 'rugs', 'count': 0}]
    assert payload['sellers'] == []
    assert payload['locationId'] == 'kyiv'
    assert payload['delivery'] == [
        {'id': 'delivery', 'count': 0},
        {'id': 'pickup', 'count': 0},
    ]


def test_filters_reject_subcategory_and_missing_slug(client):
    for params in ({'category': 'sofas'}, {'category': 'ghost'}, {}):
        response = client.get(FILTERS_URL, params)

        assert response.status_code == 404
        assert response.json()['error']['code'] == 'category_not_found'
