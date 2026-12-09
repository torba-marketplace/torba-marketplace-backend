"""Tests for the product page and bulk card endpoints."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.catalog.models import (
    Category,
    Location,
    Product,
    ProductImage,
    ProductSpec,
    Seller,
)

pytestmark = pytest.mark.django_db

CREATED = datetime(2025, 5, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def kyiv() -> Location:
    return Location.objects.create(
        id='kyiv',
        city_uk='Київ',
        city_en='Kyiv',
        region_uk='Київська область',
        region_en='Kyiv region',
        is_default=True,
    )


@pytest.fixture
def furniture() -> Category:
    return Category.objects.create(slug='furniture', name_uk='Меблі', name_en='Furniture')


@pytest.fixture
def chairs(furniture: Category) -> Category:
    return Category.objects.create(
        slug='chairs', name_uk='Крісла', name_en='Chairs', parent=furniture
    )


@pytest.fixture
def seller(kyiv: Location) -> Seller:
    return Seller.objects.create(
        id='charge34',
        name='CHARGE34',
        avatar_url='/image/seller/charge34.png',
        verified=True,
        location=kyiv,
        joined_year=2019,
        sold_count=255,
        dispatch_days=3,
    )


@pytest.fixture
def bare_seller() -> Seller:
    return Seller.objects.create(id='non-di', name='Non DI')


def make_product(product_id: str, category: Category, seller: Seller, **kwargs) -> Product:
    data = {
        'title_uk': f'Товар {product_id}',
        'title_en': f'Product {product_id}',
        'price': 32000,
        'created_at': CREATED,
    }
    data.update(kwargs)
    return Product.objects.create(
        id=product_id, category=category, seller=seller, **data
    )


@pytest.fixture
def full_product(chairs: Category, seller: Seller, kyiv: Location) -> Product:
    product = make_product(
        'kreslo-laguna',
        chairs,
        seller,
        title_uk='Крісло Лагуна',
        title_en='Laguna armchair',
        brand='CHARGE34',
        variant_uk='Жовтий, тканина',
        variant_en='Yellow, fabric',
        location=kyiv,
        price=32000,
        old_price=68500,
        badge='trend',
        availability='in_stock',
        has_delivery=True,
        has_pickup=True,
        free_delivery_from=599,
        delivery_eta=date(2026, 1, 20),
        description_title_uk='Скандинавський спокій',
        description_title_en='Scandinavian calm',
        description_lead_uk='Яскравий акцент.',
        description_lead_en='A bright accent.',
        description_rest_uk='Деталі.',
        description_rest_en='Details.',
        position=1,
    )
    for index, url in enumerate(
        ('/image/product/gallery-1.png', '/image/product/gallery-2.png')
    ):
        ProductImage.objects.create(product=product, url=url, position=index)
    ProductSpec.objects.create(
        product=product,
        label_uk='Колір',
        label_en='Color',
        value_uk='Жовтий',
        value_en='Yellow',
        position=1,
    )
    ProductSpec.objects.create(
        product=product,
        label_uk='Розміри',
        label_en='Dimensions',
        value_uk='Ш 76 см',
        value_en='W 76 cm',
        position=0,
    )
    return product


def detail_url(product_id: str) -> str:
    return reverse('catalog:product-detail', args=[product_id])


def fetch(client, url: str, **params) -> dict:
    response = client.get(url, params)
    assert response.status_code == 200
    return json.loads(response.content)


def test_full_detail_shape(client, full_product: Product):
    payload = fetch(client, detail_url(full_product.id))

    assert payload['id'] == 'kreslo-laguna'
    assert payload['brand'] == 'CHARGE34'
    assert payload['title'] == {'uk': 'Крісло Лагуна', 'en': 'Laguna armchair'}
    assert payload['variant'] == {'uk': 'Жовтий, тканина', 'en': 'Yellow, fabric'}
    assert payload['badge'] == 'trend'
    assert payload['availability'] == {'uk': 'В наявності', 'en': 'In stock'}
    assert payload['inStock'] is True
    assert payload['price'] == {'amount': 32000, 'currency': 'UAH'}
    assert payload['oldPrice'] == {'amount': 68500, 'currency': 'UAH'}
    assert payload['images'] == [
        '/image/product/gallery-1.png',
        '/image/product/gallery-2.png',
    ]
    assert payload['category'] == {'uk': 'Меблі', 'en': 'Furniture'}
    assert payload['categorySlug'] == 'furniture'
    assert payload['deliveryPromise'] == {
        'prefix': {'uk': 'Доставка ', 'en': 'Delivery '},
        'emphasis': {'uk': '20 січня', 'en': 'January 20'},
        'suffix': {'uk': ' у м. Київ', 'en': ' in Kyiv'},
    }
    assert payload['delivery'] == {
        'free': {'uk': 'Безкоштовно ', 'en': 'Free '},
        'details': {
            'uk': 'від 599 грн · У відділення  Нової пошти',
            'en': 'from 599 UAH · To a Nova Poshta branch',
        },
    }
    assert payload['pickup'] == {'uk': 'Київ, Київська область', 'en': 'Kyiv, Kyiv region'}
    assert payload['description'] == {
        'title': {'uk': 'Скандинавський спокій', 'en': 'Scandinavian calm'},
        'lead': {'uk': 'Яскравий акцент.', 'en': 'A bright accent.'},
        'rest': {'uk': 'Деталі.', 'en': 'Details.'},
    }
    assert [spec['label']['uk'] for spec in payload['specs']] == ['Розміри', 'Колір']
    assert payload['seller'] == {
        'id': 'charge34',
        'name': 'CHARGE34',
        'avatarUrl': '/image/seller/charge34.png',
        'verified': True,
        'meta': {
            'uk': 'Київ, Київська область · На Торбі з 2019 року',
            'en': 'Kyiv, Kyiv region · On Torba since 2019',
        },
        'sold': {'uk': '255 продано', 'en': '255 sold'},
        'dispatch': {
            'uk': 'Відправка протягом 3 робочих днів',
            'en': 'Ships within 3 business days',
        },
    }
    assert payload['similar'] == []
    assert payload['recent'] == []


def test_minimal_product_omits_optional_keys(chairs: Category, bare_seller: Seller, client):
    product = make_product('mini', chairs, bare_seller)

    payload = fetch(client, detail_url(product.id))

    for key in (
        'variant',
        'badge',
        'oldPrice',
        'deliveryPromise',
        'delivery',
        'pickup',
        'description',
    ):
        assert key not in payload
    assert payload['images'] == []
    assert payload['specs'] == []
    assert payload['seller'] == {'id': 'non-di', 'name': 'Non DI', 'verified': False}


def test_pickup_requires_flag(chairs: Category, bare_seller: Seller, kyiv: Location, client):
    product = make_product('no-pickup', chairs, bare_seller, location=kyiv, has_pickup=False)

    payload = fetch(client, detail_url(product.id))

    assert 'pickup' not in payload


def test_description_without_rest(chairs: Category, bare_seller: Seller, client):
    product = make_product(
        'lead-only',
        chairs,
        bare_seller,
        description_title_uk='Заголовок',
        description_title_en='Title',
        description_lead_uk='Лід',
        description_lead_en='Lead',
    )

    payload = fetch(client, detail_url(product.id))

    assert 'rest' not in payload['description']


def test_brand_falls_back_to_seller_name(chairs: Category, bare_seller: Seller, client):
    product = make_product('no-brand', chairs, bare_seller, brand='')

    payload = fetch(client, detail_url(product.id))

    assert payload['brand'] == 'Non DI'


@pytest.mark.parametrize(
    ('availability', 'available_from', 'expected'),
    (
        ('in_stock', None, {'uk': 'В наявності', 'en': 'In stock'}),
        (
            'delivery_date',
            date(2026, 1, 20),
            {'uk': 'Доставка 20 січня', 'en': 'Delivery Jan 20'},
        ),
        ('unavailable', None, {'uk': 'Недоступно', 'en': 'Unavailable'}),
    ),
)
def test_availability_literals(
    chairs: Category,
    bare_seller: Seller,
    client,
    availability: str,
    available_from: date | None,
    expected: dict,
):
    product = make_product(
        f'state-{availability}',
        chairs,
        bare_seller,
        availability=availability,
        available_from=available_from,
    )

    payload = fetch(client, detail_url(product.id))

    assert payload['availability'] == expected
    assert payload['inStock'] is (availability == 'in_stock')


def test_related_blocks_exclude_self_and_cap_at_five(
    full_product: Product, chairs: Category, furniture: Category, seller: Seller, client
):
    for index in range(7):
        make_product(
            f'sibling-{index}',
            chairs if index % 2 else furniture,
            seller,
            position=index + 2,
            created_at=datetime(2025, 6, index + 1, 10, 0, tzinfo=timezone.utc),
        )

    payload = fetch(client, detail_url(full_product.id))

    similar_ids = [card['id'] for card in payload['similar']]
    recent_ids = [card['id'] for card in payload['recent']]
    assert len(similar_ids) == 5
    assert len(recent_ids) == 5
    assert full_product.id not in similar_ids
    assert full_product.id not in recent_ids
    assert similar_ids == ['sibling-0', 'sibling-1', 'sibling-2', 'sibling-3', 'sibling-4']
    assert recent_ids == ['sibling-6', 'sibling-5', 'sibling-4', 'sibling-3', 'sibling-2']


def test_related_card_shape(full_product: Product, chairs: Category, seller: Seller, client):
    neighbour = make_product(
        'divan-artemis',
        chairs,
        seller,
        title_uk='Диван Артеміс',
        title_en='Artemis sofa',
        old_price=68500,
        badge='new',
        position=5,
    )
    ProductImage.objects.create(product=neighbour, url='/image/product/card-1.png')

    payload = fetch(client, detail_url(full_product.id))

    assert payload['similar'][0] == {
        'id': 'divan-artemis',
        'title': 'Диван Артеміс',
        'category': {'uk': 'Меблі', 'en': 'Furniture'},
        'availability': {'uk': 'В наявності', 'en': 'In stock'},
        'inStock': True,
        'price': {'amount': 32000, 'currency': 'UAH'},
        'oldPrice': {'amount': 68500, 'currency': 'UAH'},
        'imageUrl': '/image/product/card-1.png',
        'badge': 'new',
        'sellerName': 'CHARGE34',
    }


def test_lang_en_switches_flat_strings(full_product: Product, chairs: Category, seller: Seller, client):
    make_product(
        'divan-artemis',
        chairs,
        seller,
        title_uk='Диван Артеміс',
        title_en='Artemis sofa',
        position=5,
    )

    payload = fetch(client, detail_url(full_product.id), lang='en')

    assert payload['similar'][0]['title'] == 'Artemis sofa'
    assert payload['title'] == {'uk': 'Крісло Лагуна', 'en': 'Laguna armchair'}


def test_detail_missing_product_returns_404(client):
    response = client.get(detail_url('nope'))

    assert response.status_code == 404
    assert json.loads(response.content)['error']['code'] == 'product_not_found'


def test_cards_keep_requested_order_and_drop_unknown(
    chairs: Category, seller: Seller, client
):
    for product_id in ('a', 'b', 'c'):
        make_product(product_id, chairs, seller)

    payload = fetch(client, reverse('catalog:product-cards'), ids='c,,missing,a,c')

    assert [card['id'] for card in payload['items']] == ['c', 'a']


def test_cards_accept_repeated_param(chairs: Category, seller: Seller, client):
    for product_id in ('a', 'b'):
        make_product(product_id, chairs, seller)

    response = client.get(f'{reverse("catalog:product-cards")}?ids=b&ids=a')

    assert [card['id'] for card in json.loads(response.content)['items']] == ['b', 'a']


def test_cards_without_ids(client):
    payload = fetch(client, reverse('catalog:product-cards'))

    assert payload == {'items': []}


def test_cards_limit_and_single_query(chairs: Category, seller: Seller, client):
    ids = [f'p{index}' for index in range(15)]
    for product_id in ids:
        make_product(product_id, chairs, seller)

    with CaptureQueriesContext(connection) as captured:
        payload = fetch(client, reverse('catalog:product-cards'), ids=','.join(ids))

    product_queries = [
        query for query in captured.captured_queries
        if 'FROM "catalog_product"' in query['sql']
    ]
    assert len(product_queries) == 1
    assert [card['id'] for card in payload['items']] == ids[:12]
