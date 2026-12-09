"""Tests for the home endpoints: ``/api/home``, ``/api/categories``, ``/api/locations``.

Data is created by fixtures in this file; there is no shared conftest with data.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from apps.catalog.models import (
    Banner,
    Category,
    Location,
    Product,
    ProductImage,
    Seller,
)

pytestmark = pytest.mark.django_db


def created(day: int) -> datetime:
    return datetime(2025, 1, day, 12, 0, tzinfo=UTC)


@pytest.fixture
def locations() -> dict[str, Location]:
    kyiv = Location.objects.create(
        id='kyiv',
        city_uk='Київ',
        city_en='Kyiv',
        region_uk='Київська область',
        region_en='Kyiv region',
        popular_position=2,
        is_default=True,
        position=0,
    )
    lviv = Location.objects.create(
        id='lviv',
        city_uk='Львів',
        city_en='Lviv',
        region_uk='Львівська область',
        region_en='Lviv region',
        popular_position=1,
        position=1,
    )
    dnipro = Location.objects.create(
        id='dnipro',
        city_uk='Дніпро',
        city_en='Dnipro',
        region_uk='Дніпропетровська область',
        region_en='Dnipropetrovsk region',
        popular_position=None,
        position=1,
    )
    return {'kyiv': kyiv, 'lviv': lviv, 'dnipro': dnipro}


@pytest.fixture
def categories() -> dict[str, Category]:
    furniture = Category.objects.create(
        slug='furniture',
        name_uk='Меблі',
        name_en='Furniture',
        position=0,
        icon_url='/icons/Home/furniture.svg',
        featured_position=1,
    )
    electronics = Category.objects.create(
        slug='electronics',
        name_uk='Електроніка',
        name_en='Electronics',
        position=1,
        icon_url='/icons/Home/electronics.svg',
        featured_position=0,
    )
    garden = Category.objects.create(
        slug='garden',
        name_uk='Сад і город',
        name_en='Garden',
        position=2,
        icon_url='/icons/Home/garden.svg',
        featured_position=1,
    )
    lighting = Category.objects.create(
        slug='lighting',
        name_uk='Освітлення',
        name_en='Lighting',
        position=2,
        icon_url='/icons/Home/lighting.svg',
    )
    chairs = Category.objects.create(
        slug='chairs',
        name_uk='Стільці та сидіння',
        name_en='Chairs & seating',
        parent=furniture,
        position=1,
        featured_position=0,
    )
    beds = Category.objects.create(
        slug='beds',
        name_uk='Ліжка та спальні',
        name_en='Beds & bedrooms',
        parent=furniture,
        position=0,
    )
    laptops = Category.objects.create(
        slug='laptops',
        name_uk='Ноутбуки',
        name_en='Laptops',
        parent=electronics,
        position=0,
    )
    return {
        'furniture': furniture,
        'electronics': electronics,
        'garden': garden,
        'lighting': lighting,
        'chairs': chairs,
        'beds': beds,
        'laptops': laptops,
    }


@pytest.fixture
def sellers(locations) -> dict[str, Seller]:
    return {
        'woodhouse': Seller.objects.create(
            id='woodhouse', name='WoodHouse', location=locations['kyiv']
        ),
        'techno': Seller.objects.create(
            id='techno', name='Techno', location=locations['lviv']
        ),
    }


@pytest.fixture
def banners() -> None:
    Banner.objects.create(
        id='winter',
        title_uk='Зима близько',
        title_en='Winter is coming',
        subtitle_uk='Замовляй різдвяні подарунки',
        subtitle_en='Order Christmas gifts',
        href='/catalog',
        image_url='/image/home/banner1.png',
        variant='wide',
        position=1,
    )
    Banner.objects.create(
        id='black-friday',
        title_uk='Лови момент!',
        title_en='Seize the moment!',
        href='/catalog',
        image_url='/image/home/banner3.png',
        variant='wide',
        text_tone='light',
        position=0,
    )
    Banner.objects.create(
        id='sale',
        title_uk='Знижки до 50%',
        title_en='Up to 50% off',
        href='/catalog?category=power',
        image_url='/image/home/campaign-copy.png',
        variant='side',
        position=1,
    )
    Banner.objects.create(
        id='archived',
        title_uk='Архів',
        title_en='Archived',
        href='/catalog',
        image_url='/image/home/old.png',
        variant='side',
        position=0,
        is_active=False,
    )


@pytest.fixture
def products(categories, sellers, locations) -> dict[str, Product]:
    chair = Product.objects.create(
        id='oak-chair',
        title_uk='Дубовий стілець',
        title_en='Oak chair',
        category=categories['chairs'],
        seller=sellers['woodhouse'],
        location=locations['kyiv'],
        price=2400,
        old_price=3200,
        badge='trend',
        availability='in_stock',
        home_position=1,
        position=0,
        created_at=created(5),
    )
    ProductImage.objects.create(product=chair, url='/image/chair.png', position=0)
    bed = Product.objects.create(
        id='soft-bed',
        title_uk='Мʼяке ліжко',
        title_en='Soft bed',
        category=categories['beds'],
        seller=sellers['woodhouse'],
        location=locations['dnipro'],
        price=18000,
        availability='in_stock',
        home_position=0,
        position=1,
        created_at=created(6),
    )
    ProductImage.objects.create(product=bed, url='/image/bed.png', position=0)
    laptop = Product.objects.create(
        id='alpha-laptop',
        title_uk='Ноутбук Альфа',
        title_en='Alpha laptop',
        category=categories['laptops'],
        seller=sellers['techno'],
        location=locations['lviv'],
        price=42000,
        availability='in_stock',
        home_position=1,
        position=2,
        created_at=created(7),
    )
    ProductImage.objects.create(product=laptop, url='/image/laptop.png', position=0)
    hidden = Product.objects.create(
        id='hidden-lamp',
        title_uk='Прихована лампа',
        title_en='Hidden lamp',
        category=categories['laptops'],
        seller=sellers['techno'],
        location=locations['lviv'],
        price=900,
        availability='in_stock',
        position=3,
        created_at=created(8),
    )
    return {'chair': chair, 'bed': bed, 'laptop': laptop, 'hidden': hidden}


def test_banners_order_and_active_filter(client, banners):
    payload = client.get('/api/home').json()
    assert [item['id'] for item in payload['banners']] == [
        'black-friday',
        'sale',
        'winter',
    ]


def test_banner_shape_and_optional_keys(client, banners):
    payload = client.get('/api/home').json()
    by_id = {item['id']: item for item in payload['banners']}
    assert by_id['winter'] == {
        'id': 'winter',
        'title': {'uk': 'Зима близько', 'en': 'Winter is coming'},
        'subtitle': {
            'uk': 'Замовляй різдвяні подарунки',
            'en': 'Order Christmas gifts',
        },
        'href': '/catalog',
        'imageUrl': '/image/home/banner1.png',
        'variant': 'wide',
    }
    assert 'subtitle' not in by_id['black-friday']
    assert by_id['black-friday']['textTone'] == 'light'
    assert 'textTone' not in by_id['sale']


def test_popular_categories_only_featured_roots(client, categories):
    payload = client.get('/api/home').json()
    assert [item['slug'] for item in payload['popularCategories']] == [
        'electronics',
        'furniture',
        'garden',
    ]
    assert payload['popularCategories'][1] == {
        'id': 'furniture',
        'slug': 'furniture',
        'name': {'uk': 'Меблі', 'en': 'Furniture'},
        'imageUrl': '/icons/Home/furniture.svg',
    }


def test_trending_order_and_home_position_filter(client, products):
    payload = client.get('/api/home').json()
    assert [item['id'] for item in payload['trending']] == [
        'soft-bed',
        'alpha-laptop',
        'oak-chair',
    ]


def test_trending_product_shape(client, products):
    payload = client.get('/api/home').json()
    card = next(item for item in payload['trending'] if item['id'] == 'oak-chair')
    assert card == {
        'id': 'oak-chair',
        'title': 'Дубовий стілець',
        'price': {'amount': 2400, 'currency': 'UAH'},
        'oldPrice': {'amount': 3200, 'currency': 'UAH'},
        'imageUrl': '/image/chair.png',
        'location': 'Київ',
        'createdAt': '2025-01-05T12:00:00.000Z',
        'categoryName': {'uk': 'Меблі', 'en': 'Furniture'},
        'availability': {'uk': 'В наявності', 'en': 'In stock'},
        'sellerName': 'WoodHouse',
        'badge': 'trend',
    }


def test_trending_respects_lang_query(client, products):
    payload = client.get('/api/home?lang=en').json()
    card = next(item for item in payload['trending'] if item['id'] == 'oak-chair')
    assert card['title'] == 'Oak chair'
    assert card['location'] == 'Kyiv'
    assert card['categoryName'] == {'uk': 'Меблі', 'en': 'Furniture'}


def test_home_feed_has_no_n_plus_one(
    client, banners, products, django_assert_max_num_queries
):
    with django_assert_max_num_queries(5):
        response = client.get('/api/home')
    assert len(response.json()['trending']) == 3


def test_categories_tree_is_two_level(client, categories):
    payload = client.get('/api/categories').json()
    assert [item['slug'] for item in payload] == [
        'furniture',
        'electronics',
        'garden',
        'lighting',
    ]
    assert payload[0] == {
        'slug': 'furniture',
        'name': {'uk': 'Меблі', 'en': 'Furniture'},
        'children': [
            {
                'slug': 'beds',
                'name': {'uk': 'Ліжка та спальні', 'en': 'Beds & bedrooms'},
            },
            {
                'slug': 'chairs',
                'name': {'uk': 'Стільці та сидіння', 'en': 'Chairs & seating'},
            },
        ],
    }
    assert payload[2]['children'] == []


def test_categories_have_no_n_plus_one(
    client, categories, django_assert_max_num_queries
):
    with django_assert_max_num_queries(2):
        response = client.get('/api/categories')
    assert len(response.json()) == 4


def test_locations_order_popular_and_default(client, locations):
    payload = client.get('/api/locations').json()
    assert [item['id'] for item in payload['locations']] == ['kyiv', 'dnipro', 'lviv']
    assert [item['id'] for item in payload['popular']] == ['lviv', 'kyiv']
    assert payload['defaultLocationId'] == 'kyiv'
    assert payload['locations'][0] == {
        'id': 'kyiv',
        'city': {'uk': 'Київ', 'en': 'Kyiv'},
        'region': {'uk': 'Київська область', 'en': 'Kyiv region'},
    }


def test_locations_without_default_return_empty_id(client):
    Location.objects.create(
        id='poltava',
        city_uk='Полтава',
        city_en='Poltava',
        region_uk='Полтавська область',
        region_en='Poltava region',
    )
    payload = client.get('/api/locations').json()
    assert payload['defaultLocationId'] == ''
    assert payload['popular'] == []


def test_empty_database_returns_empty_feed(client):
    payload = client.get('/api/home').json()
    assert payload == {'banners': [], 'popularCategories': [], 'trending': []}
