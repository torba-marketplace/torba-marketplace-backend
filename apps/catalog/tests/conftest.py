"""Детермінований датасет каталогу для тестів.

Дерево::

    mebli
    ├── dyvany
    │   └── kutovi
    └── stoly
    tekhnika
    └── noutbuky

Товари в ``mebli`` (7 активних + 1 прихований)::

    slug  категорія  продавець  ціна  доставка  самовивіз
    d1    dyvany     alpha      1000  так       ні
    d2    dyvany     beta       2000  так       так
    d3    dyvany     alpha      3000  ні        так
    k1    kutovi     gamma      5000  ні        ні
    k2    kutovi     beta       9000  ні        так
    s1    stoly      alpha       700  так       так
    s2    stoly      gamma      1500  так       так
    hidden dyvany    alpha       100  так       так   (is_active=False)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from django.test import Client

from apps.catalog.models import Category, Product, Seller
from apps.catalog.tests.factories import (
    make_category,
    make_location,
    make_product,
    make_seller,
)


@dataclass(slots=True)
class CatalogData:
    categories: dict[str, Category]
    sellers: dict[str, Seller]
    products: dict[str, Product]


@pytest.fixture
def catalog(db: None) -> CatalogData:
    kyiv = make_location('kyiv', 'Київ')
    lviv = make_location('lviv', 'Львів')

    mebli = make_category('mebli', 'Меблі', position=10)
    dyvany = make_category('dyvany', 'Дивани', parent=mebli, position=10)
    kutovi = make_category('kutovi', 'Кутові дивани', parent=dyvany, position=10)
    stoly = make_category('stoly', 'Столи', parent=mebli, position=20)
    tekhnika = make_category('tekhnika', 'Техніка', position=20)
    noutbuky = make_category('noutbuky', 'Ноутбуки', parent=tekhnika, position=10)

    alpha = make_seller('alpha', kyiv, 'Alpha Store')
    beta = make_seller('beta', lviv, 'Beta Shop')
    gamma = make_seller('gamma', kyiv, 'Gamma Trade')

    products = {
        'd1': make_product(
            'd1', dyvany, alpha, 1000, has_delivery=True, has_pickup=False
        ),
        'd2': make_product(
            'd2', dyvany, beta, 2000, has_delivery=True, has_pickup=True
        ),
        'd3': make_product(
            'd3', dyvany, alpha, 3000, has_delivery=False, has_pickup=True
        ),
        'k1': make_product(
            'k1', kutovi, gamma, 5000, has_delivery=False, has_pickup=False
        ),
        'k2': make_product(
            'k2', kutovi, beta, 9000, has_delivery=False, has_pickup=True
        ),
        's1': make_product(
            's1', stoly, alpha, 700, has_delivery=True, has_pickup=True
        ),
        's2': make_product(
            's2', stoly, gamma, 1500, has_delivery=True, has_pickup=True
        ),
        'n1': make_product(
            'n1', noutbuky, beta, 25000, has_delivery=True, has_pickup=False
        ),
        'hidden': make_product(
            'hidden',
            dyvany,
            alpha,
            100,
            has_delivery=True,
            has_pickup=True,
            is_active=False,
        ),
    }

    return CatalogData(
        categories={
            'mebli': mebli,
            'dyvany': dyvany,
            'kutovi': kutovi,
            'stoly': stoly,
            'tekhnika': tekhnika,
            'noutbuky': noutbuky,
        },
        sellers={'alpha': alpha, 'beta': beta, 'gamma': gamma},
        products=products,
    )


@pytest.fixture
def get_catalog(client: Client) -> Callable[..., dict[str, Any]]:
    """``GET /api/catalog`` з очікуванням 200 і розпакованим JSON."""

    def _get(**params: Any) -> dict[str, Any]:
        response = client.get('/api/catalog', params)
        assert response.status_code == 200, response.content
        return response.json()

    return _get


def slugs(payload: dict[str, Any]) -> list[str]:
    return [item['slug'] for item in payload['items']]


def facet_counts(facet: list[dict[str, Any]], key: str = 'slug') -> dict[str, int]:
    return {row[key]: row['count'] for row in facet}
