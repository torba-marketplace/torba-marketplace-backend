from __future__ import annotations

from typing import Any

import pytest

from apps.catalog.tests.conftest import slugs

MEBLI_ALL = {'d1', 'd2', 'd3', 'k1', 'k2', 's1', 's2'}


@pytest.mark.usefixtures('catalog')
class TestCategoryScope:
    def test_category_includes_whole_subtree(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli')

        assert set(slugs(payload)) == MEBLI_ALL
        assert payload['total'] == 7

    def test_leaf_category_returns_only_its_products(self, get_catalog: Any) -> None:
        assert set(slugs(get_catalog(category='kutovi'))) == {'k1', 'k2'}

    def test_inactive_products_are_hidden(self, get_catalog: Any) -> None:
        assert 'hidden' not in slugs(get_catalog(category='dyvany'))

    def test_without_category_returns_whole_catalog(self, get_catalog: Any) -> None:
        payload = get_catalog()

        assert set(slugs(payload)) == MEBLI_ALL | {'n1'}
        assert payload['category'] is None

    def test_unknown_category_is_404(self, client: Any) -> None:
        response = client.get('/api/catalog', {'category': 'no-such'})

        assert response.status_code == 404
        assert response.json()['error']['code'] == 'category_not_found'


@pytest.mark.usefixtures('catalog')
class TestSingleFilters:
    def test_subcategory_includes_nested_categories(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', subcategory='dyvany')

        assert set(slugs(payload)) == {'d1', 'd2', 'd3', 'k1', 'k2'}

    def test_subcategory_accepts_several_values(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', subcategory='kutovi,stoly')

        assert set(slugs(payload)) == {'k1', 'k2', 's1', 's2'}

    def test_unknown_subcategory_yields_nothing(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', subcategory='no-such')

        assert payload['items'] == []
        assert payload['total'] == 0

    def test_price_range_is_inclusive(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', priceMin='1000', priceMax='3000')

        assert set(slugs(payload)) == {'d1', 'd2', 'd3', 's2'}

    def test_price_min_only(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', priceMin='3000')

        assert set(slugs(payload)) == {'d3', 'k1', 'k2'}

    def test_sellers_filter_is_union(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', sellers='alpha,beta')

        assert set(slugs(payload)) == {'d1', 'd3', 's1', 'd2', 'k2'}

    def test_location_filters_by_seller_city(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', location='lviv')

        assert set(slugs(payload)) == {'d2', 'k2'}

    def test_delivery_option_pickup(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', delivery='pickup')

        assert set(slugs(payload)) == {'d2', 'd3', 'k2', 's1', 's2'}

    def test_delivery_options_are_union_not_intersection(
        self, get_catalog: Any
    ) -> None:
        payload = get_catalog(category='mebli', delivery='delivery,pickup')

        assert set(slugs(payload)) == MEBLI_ALL - {'k1'}


@pytest.mark.usefixtures('catalog')
class TestCombinedFilters:
    def test_groups_are_intersected(self, get_catalog: Any) -> None:
        payload = get_catalog(
            category='mebli', sellers='alpha', delivery='pickup'
        )

        assert set(slugs(payload)) == {'d3', 's1'}
        assert payload['total'] == 2

    def test_price_narrows_seller_selection(self, get_catalog: Any) -> None:
        payload = get_catalog(
            category='mebli', sellers='alpha,gamma', priceMin='1000', priceMax='2000'
        )

        assert set(slugs(payload)) == {'d1', 's2'}

    def test_subcategory_combines_with_location_and_price(
        self, get_catalog: Any
    ) -> None:
        payload = get_catalog(
            category='mebli',
            subcategory='dyvany',
            location='lviv',
            priceMax='5000',
        )

        assert set(slugs(payload)) == {'d2'}

    def test_contradictory_filters_return_empty_page(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', sellers='alpha', location='lviv')

        assert payload['items'] == []
        assert payload['total'] == 0
        assert payload['totalPages'] == 0


@pytest.mark.usefixtures('catalog')
class TestSorting:
    def test_price_ascending(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', sort='price_asc')

        assert slugs(payload) == ['s1', 'd1', 's2', 'd2', 'd3', 'k1', 'k2']

    def test_price_descending(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', sort='price_desc')

        assert slugs(payload) == ['k2', 'k1', 'd3', 'd2', 's2', 'd1', 's1']

    def test_newest_is_reverse_creation_order(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', sort='newest')

        assert slugs(payload)[0] == 's2'
