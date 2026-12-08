from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.http import QueryDict

from apps.catalog.query import QueryValidationError, parse_catalog_query


def parse(query_string: str) -> Any:
    return parse_catalog_query(QueryDict(query_string))


class TestNormalisation:
    def test_defaults(self) -> None:
        params = parse('')

        assert params.category is None
        assert params.sort == 'popular'
        assert params.page == 1
        assert params.limit == 20
        assert params.offset == 0

    def test_offset_follows_page_and_limit(self) -> None:
        assert parse('page=3&limit=15').offset == 30

    def test_comma_list_is_split(self) -> None:
        assert parse('sellers=alpha,beta').sellers == ('alpha', 'beta')

    def test_repeated_keys_are_merged(self) -> None:
        assert parse('sellers=alpha&sellers=beta').sellers == ('alpha', 'beta')

    def test_duplicates_and_blanks_are_dropped(self) -> None:
        assert parse('sellers=alpha,,alpha,beta,').sellers == ('alpha', 'beta')

    def test_values_are_trimmed(self) -> None:
        assert parse('subcategory=%20dyvany%20,stoly').subcategory == (
            'dyvany',
            'stoly',
        )

    def test_prices_become_decimals(self) -> None:
        params = parse('priceMin=100.50&priceMax=900')

        assert params.price_min == Decimal('100.50')
        assert params.price_max == Decimal('900')

    def test_blank_category_is_none(self) -> None:
        assert parse('category=').category is None


class TestValidation:
    @pytest.mark.parametrize(
        ('query_string', 'field'),
        [
            ('sort=cheapest', 'sort'),
            ('delivery=teleport', 'delivery'),
            ('priceMin=abc', 'priceMin'),
            ('priceMax=-1', 'priceMax'),
            ('priceMin=500&priceMax=100', 'priceMin'),
            ('page=0', 'page'),
            ('limit=1000', 'limit'),
        ],
    )
    def test_rejects(self, query_string: str, field: str) -> None:
        with pytest.raises(QueryValidationError) as exc_info:
            parse(query_string)

        assert field in exc_info.value.errors

    def test_reports_every_broken_field_at_once(self) -> None:
        with pytest.raises(QueryValidationError) as exc_info:
            parse('sort=nope&page=0&limit=999')

        assert set(exc_info.value.errors) == {'sort', 'page', 'limit'}

    def test_equal_price_bounds_are_allowed(self) -> None:
        params = parse('priceMin=100&priceMax=100')

        assert params.price_min == params.price_max == Decimal('100')


@pytest.mark.usefixtures('catalog')
class TestAppliedQueryEcho:
    def test_echoes_normalised_values(self, get_catalog: Any) -> None:
        applied = get_catalog(
            category='mebli',
            sellers='alpha,alpha,beta',
            priceMin='1000',
            sort='price_asc',
            page=1,
        )['appliedQuery']

        assert applied == {
            'category': 'mebli',
            'subcategory': [],
            'priceMin': '1000.00',
            'priceMax': None,
            'sellers': ['alpha', 'beta'],
            'location': [],
            'delivery': [],
            'sort': 'price_asc',
            'page': 1,
            'limit': 20,
        }
