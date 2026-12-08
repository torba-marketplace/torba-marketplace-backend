"""Контракти каталогу (Python-дзеркало ``contracts/catalog.ts``).

Єдине джерело правди для форми відповіді ``GET /api/catalog``.
При зміні будь-якого типу тут — синхронно правимо ``contracts/catalog.ts``,
інакше впаде ``apps/catalog/tests/test_contract.py``.
"""

from __future__ import annotations

from typing import Literal, TypedDict

SortOption = Literal['popular', 'price_asc', 'price_desc', 'rating', 'newest']
DeliveryOption = Literal['delivery', 'pickup']
BadgeCode = Literal['new', 'trending', 'torba_choice']

SORT_OPTIONS: tuple[SortOption, ...] = (
    'popular',
    'price_asc',
    'price_desc',
    'rating',
    'newest',
)
DELIVERY_OPTIONS: tuple[DeliveryOption, ...] = ('delivery', 'pickup')

DEFAULT_SORT: SortOption = 'popular'
DEFAULT_PAGE = 1
DEFAULT_LIMIT = 20
MAX_LIMIT = 60


class SellerSummary(TypedDict):
    slug: str
    name: str


class ProductSummary(TypedDict):
    """Картка товару (ZETAN01-7), розширена продавцем, наявністю та бейджами."""

    id: int
    slug: str
    title: str
    price: str
    oldPrice: str | None
    currency: str
    imageUrl: str
    rating: float
    reviewsCount: int
    inStock: bool
    seller: SellerSummary
    badges: list[BadgeCode]
    categorySlug: str


class Breadcrumb(TypedDict):
    name: str
    slug: str | None
    url: str


class CategorySummary(TypedDict):
    id: int
    slug: str
    name: str


class SubcategoryFacet(TypedDict):
    slug: str
    name: str
    count: int


class SellerFacet(TypedDict):
    slug: str
    name: str
    count: int


class DeliveryFacet(TypedDict):
    value: DeliveryOption
    count: int


class PriceFacet(TypedDict):
    min: str | None
    max: str | None


class Facets(TypedDict):
    subcategories: list[SubcategoryFacet]
    price: PriceFacet
    sellers: list[SellerFacet]
    delivery: list[DeliveryFacet]


class CatalogQuery(TypedDict):
    """Нормалізовані параметри запиту (те, що реально застосовано)."""

    category: str | None
    subcategory: list[str]
    priceMin: str | None
    priceMax: str | None
    sellers: list[str]
    location: list[str]
    delivery: list[DeliveryOption]
    sort: SortOption
    page: int
    limit: int


class CatalogResponse(TypedDict):
    items: list[ProductSummary]
    page: int
    limit: int
    total: int
    totalPages: int
    category: CategorySummary | None
    breadcrumbs: list[Breadcrumb]
    facets: Facets
    appliedQuery: CatalogQuery
