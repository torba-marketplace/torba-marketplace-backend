from __future__ import annotations

from typing import Any

import pytest

from apps.catalog.models import Category, Seller
from apps.catalog.tests.conftest import slugs
from apps.catalog.tests.factories import (
    make_category,
    make_location,
    make_product,
    make_seller,
)

TOTAL = 25
PAGE_SIZE = 10


@pytest.fixture
def many_products(db: None) -> tuple[Category, Seller]:
    """25 товарів з однаковою ціною — перевіряє стабільність сортування."""
    category = make_category('lamps', 'Світильники')
    seller = make_seller('shop', make_location('kyiv', 'Київ'), 'Shop')
    for index in range(TOTAL):
        make_product(f'lamp-{index:02d}', category, seller, 1000)
    return category, seller


@pytest.mark.usefixtures('many_products')
class TestPagination:
    def test_first_page_reports_totals(self, get_catalog: Any) -> None:
        payload = get_catalog(category='lamps', page=1, limit=PAGE_SIZE)

        assert len(payload['items']) == PAGE_SIZE
        assert payload['page'] == 1
        assert payload['limit'] == PAGE_SIZE
        assert payload['total'] == TOTAL
        assert payload['totalPages'] == 3

    def test_last_page_is_partial(self, get_catalog: Any) -> None:
        payload = get_catalog(category='lamps', page=3, limit=PAGE_SIZE)

        assert len(payload['items']) == TOTAL - 2 * PAGE_SIZE
        assert payload['total'] == TOTAL

    def test_page_beyond_last_is_empty_but_keeps_totals(
        self, get_catalog: Any
    ) -> None:
        payload = get_catalog(category='lamps', page=4, limit=PAGE_SIZE)

        assert payload['items'] == []
        assert payload['total'] == TOTAL
        assert payload['totalPages'] == 3

    @pytest.mark.parametrize(
        'sort', ['popular', 'price_asc', 'price_desc', 'rating', 'newest']
    )
    def test_equal_sort_keys_fall_back_to_newest_id(
        self, get_catalog: Any, sort: str
    ) -> None:
        """Усі 25 товарів однакові за ціною/рейтингом/продажами — лишається лише id."""
        seen: list[str] = []
        for page in (1, 2, 3):
            seen.extend(
                slugs(
                    get_catalog(
                        category='lamps', page=page, limit=PAGE_SIZE, sort=sort
                    )
                )
            )

        assert seen == [f'lamp-{index:02d}' for index in reversed(range(TOTAL))]

    def test_default_limit_caps_the_page(self, get_catalog: Any) -> None:
        payload = get_catalog(category='lamps')

        assert payload['limit'] == 20
        assert len(payload['items']) == 20
        assert payload['totalPages'] == 2

    def test_page_query_count_does_not_grow_with_items(
        self, get_catalog: Any, django_assert_max_num_queries: Any
    ) -> None:
        with django_assert_max_num_queries(8):
            get_catalog(category='lamps', limit=20)


@pytest.mark.usefixtures('many_products')
class TestPaginationValidation:
    @pytest.mark.parametrize(
        ('params', 'field'),
        [
            ({'page': '0'}, 'page'),
            ({'page': '-3'}, 'page'),
            ({'page': 'abc'}, 'page'),
            ({'limit': '0'}, 'limit'),
            ({'limit': '61'}, 'limit'),
            ({'limit': 'many'}, 'limit'),
        ],
    )
    def test_rejects_bad_pagination(
        self, client: Any, params: dict[str, str], field: str
    ) -> None:
        response = client.get('/api/catalog', params)

        assert response.status_code == 400
        body = response.json()['error']
        assert body['code'] == 'invalid_query'
        assert field in body['fields']

    def test_max_limit_is_accepted(self, get_catalog: Any) -> None:
        payload = get_catalog(category='lamps', limit=60)

        assert payload['limit'] == 60
        assert payload['totalPages'] == 1
