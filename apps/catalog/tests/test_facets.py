from __future__ import annotations

from typing import Any

import pytest

from apps.catalog.tests.conftest import facet_counts


@pytest.mark.usefixtures('catalog')
class TestFacetsWithoutFilters:
    def test_subcategories_count_whole_subtree(self, get_catalog: Any) -> None:
        facets = get_catalog(category='mebli')['facets']

        assert facet_counts(facets['subcategories']) == {'dyvany': 5, 'stoly': 2}

    def test_root_level_lists_top_categories(self, get_catalog: Any) -> None:
        facets = get_catalog()['facets']

        assert facet_counts(facets['subcategories']) == {'mebli': 7, 'tekhnika': 1}

    def test_leaf_category_has_no_subcategories(self, get_catalog: Any) -> None:
        assert get_catalog(category='stoly')['facets']['subcategories'] == []

    def test_price_bounds(self, get_catalog: Any) -> None:
        price = get_catalog(category='mebli')['facets']['price']

        assert price == {'min': '700.00', 'max': '9000.00'}

    def test_sellers_counted_and_sorted_by_popularity(
        self, get_catalog: Any
    ) -> None:
        sellers = get_catalog(category='mebli')['facets']['sellers']

        assert facet_counts(sellers) == {'alpha': 3, 'beta': 2, 'gamma': 2}
        assert [row['slug'] for row in sellers] == ['alpha', 'beta', 'gamma']
        assert sellers[0]['name'] == 'Alpha Store'

    def test_delivery_options_always_present(self, get_catalog: Any) -> None:
        delivery = get_catalog(category='mebli')['facets']['delivery']

        assert facet_counts(delivery, key='value') == {'delivery': 4, 'pickup': 5}

    def test_empty_result_reports_empty_price_range(
        self, get_catalog: Any
    ) -> None:
        payload = get_catalog(category='noutbuky', sellers='alpha')

        assert payload['total'] == 0
        assert payload['facets']['price'] == {'min': None, 'max': None}


@pytest.mark.usefixtures('catalog')
class TestDisjunctiveFaceting:
    """Лічильники групи не повинні залежати від фільтра тієї ж групи."""

    def test_seller_counts_ignore_seller_filter(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', sellers='alpha')

        assert facet_counts(payload['facets']['sellers']) == {
            'alpha': 3,
            'beta': 2,
            'gamma': 2,
        }

    def test_seller_counts_respect_other_groups(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', sellers='alpha', delivery='pickup')

        assert facet_counts(payload['facets']['sellers']) == {
            'alpha': 2,
            'beta': 2,
            'gamma': 1,
        }

    def test_delivery_counts_ignore_delivery_filter(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', sellers='alpha', delivery='pickup')

        assert facet_counts(payload['facets']['delivery'], key='value') == {
            'delivery': 2,
            'pickup': 2,
        }

    def test_subcategory_counts_ignore_subcategory_filter(
        self, get_catalog: Any
    ) -> None:
        payload = get_catalog(category='mebli', subcategory='stoly')

        assert facet_counts(payload['facets']['subcategories']) == {
            'dyvany': 5,
            'stoly': 2,
        }

    def test_subcategory_counts_respect_other_groups(
        self, get_catalog: Any
    ) -> None:
        payload = get_catalog(
            category='mebli', sellers='alpha', delivery='pickup'
        )

        assert facet_counts(payload['facets']['subcategories']) == {
            'dyvany': 1,
            'stoly': 1,
        }

    def test_price_bounds_ignore_price_filter(self, get_catalog: Any) -> None:
        payload = get_catalog(category='mebli', priceMin='2000', priceMax='3000')

        assert payload['facets']['price'] == {'min': '700.00', 'max': '9000.00'}
        assert payload['total'] == 2

    def test_price_bounds_respect_other_groups(self, get_catalog: Any) -> None:
        payload = get_catalog(
            category='mebli', sellers='alpha', delivery='pickup', priceMax='1000'
        )

        assert payload['facets']['price'] == {'min': '700.00', 'max': '3000.00'}


@pytest.mark.usefixtures('catalog')
class TestBreadcrumbs:
    def test_root_only_for_whole_catalog(self, get_catalog: Any) -> None:
        assert get_catalog()['breadcrumbs'] == [
            {'name': 'Головна', 'slug': None, 'url': '/'}
        ]

    def test_full_path_for_nested_category(self, get_catalog: Any) -> None:
        assert get_catalog(category='kutovi')['breadcrumbs'] == [
            {'name': 'Головна', 'slug': None, 'url': '/'},
            {'name': 'Меблі', 'slug': 'mebli', 'url': '/catalog/mebli'},
            {'name': 'Дивани', 'slug': 'dyvany', 'url': '/catalog/dyvany'},
            {
                'name': 'Кутові дивани',
                'slug': 'kutovi',
                'url': '/catalog/kutovi',
            },
        ]

    def test_category_summary_is_returned(self, get_catalog: Any) -> None:
        category = get_catalog(category='dyvany')['category']

        assert category['slug'] == 'dyvany'
        assert category['name'] == 'Дивани'
