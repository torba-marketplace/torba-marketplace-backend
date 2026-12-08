from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings

from apps.catalog import contracts
from apps.catalog.tests.factories import make_product

TS_CONTRACT = Path(settings.BASE_DIR) / 'contracts' / 'catalog.ts'

MIRRORED_TYPES = (
    'SellerSummary',
    'ProductSummary',
    'Breadcrumb',
    'CategorySummary',
    'SubcategoryFacet',
    'SellerFacet',
    'DeliveryFacet',
    'PriceFacet',
    'Facets',
    'CatalogQuery',
    'CatalogResponse',
)

_INTERFACE_RE = re.compile(
    r'export interface (?P<name>\w+) \{(?P<body>[^}]*)\}', re.MULTILINE
)
_FIELD_RE = re.compile(r'^\s{2}(?P<name>\w+)\??:', re.MULTILINE)


def ts_interfaces() -> dict[str, set[str]]:
    source = TS_CONTRACT.read_text(encoding='utf-8')
    return {
        match['name']: set(_FIELD_RE.findall(match['body']))
        for match in _INTERFACE_RE.finditer(source)
    }


class TestSharedContractParity:
    @pytest.mark.parametrize('type_name', MIRRORED_TYPES)
    def test_python_and_typescript_declare_the_same_fields(
        self, type_name: str
    ) -> None:
        python_fields = set(getattr(contracts, type_name).__annotations__)
        ts_fields = ts_interfaces().get(type_name)

        assert ts_fields is not None, f'{type_name} відсутній у contracts/catalog.ts'
        assert python_fields == ts_fields

    def test_sort_and_delivery_options_match(self) -> None:
        source = TS_CONTRACT.read_text(encoding='utf-8')

        for option in contracts.SORT_OPTIONS + contracts.DELIVERY_OPTIONS:
            assert f"'{option}'" in source


@pytest.mark.usefixtures('catalog')
class TestResponseShape:
    def test_top_level_keys(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli')

        assert set(payload) == set(contracts.CatalogResponse.__annotations__)

    def test_item_keys(self, get_catalog: Any) -> None:
        item = get_catalog(category='mebli')['items'][0]

        assert set(item) == set(contracts.ProductSummary.__annotations__)
        assert set(item['seller']) == set(contracts.SellerSummary.__annotations__)


class TestProductCardFields:
    def test_seller_stock_and_badges(
        self, catalog: Any, get_catalog: Any
    ) -> None:
        make_product(
            'badged',
            catalog.categories['stoly'],
            catalog.sellers['beta'],
            '4999.90',
            title='Стіл Showcase',
            old_price='5999.00',
            in_stock=False,
            rating='4.7',
            reviews_count=12,
            is_new=True,
            is_torba_choice=True,
        )

        payload = get_catalog(category='stoly', sellers='beta')
        item = next(row for row in payload['items'] if row['slug'] == 'badged')

        assert item['title'] == 'Стіл Showcase'
        assert item['seller'] == {'slug': 'beta', 'name': 'Beta Shop'}
        assert item['inStock'] is False
        assert item['badges'] == ['new', 'torba_choice']
        assert item['price'] == '4999.90'
        assert item['oldPrice'] == '5999.00'
        assert item['currency'] == 'UAH'
        assert item['rating'] == 4.7
        assert item['reviewsCount'] == 12
        assert item['categorySlug'] == 'stoly'

    def test_product_without_badges_returns_empty_list(
        self, catalog: Any, get_catalog: Any
    ) -> None:
        item = get_catalog(category='kutovi')['items'][0]

        assert item['badges'] == []
        assert item['oldPrice'] is None
