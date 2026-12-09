"""Python mirror of the frontend types.

The source of truth is `torba-marketplace-frontend`:
``src/types/home.ts``, ``src/types/catalog.ts``, ``src/types/catalog-filters.ts``,
``src/config/categories.ts``, ``src/config/locations.ts``, ``src/data/product-page.ts``,
``src/lib/catalog-query.ts``, ``src/lib/filter-catalog.ts``.

Change a type here and you must change the matching `.ts`, otherwise the
frontend breaks silently: TypeScript does not see the API response.
"""

from __future__ import annotations

from typing import Literal, NotRequired, TypedDict

AppLocale = Literal['uk', 'en']
LocalizedText = dict[AppLocale, str]

Currency = Literal['UAH']
BadgeCode = Literal['new', 'trend', 'recommended']
DeliveryOption = Literal['delivery', 'pickup']
SortOption = Literal['recommended', 'price-asc', 'price-desc', 'newest']
BannerVariantCode = Literal['wide', 'side']
TextToneCode = Literal['dark', 'light']

SORT_OPTIONS: tuple[SortOption, ...] = (
    'recommended',
    'price-asc',
    'price-desc',
    'newest',
)
DELIVERY_OPTIONS: tuple[DeliveryOption, ...] = ('delivery', 'pickup')
LOCALES: tuple[AppLocale, ...] = ('uk', 'en')

DEFAULT_SORT: SortOption = 'recommended'
DEFAULT_LOCALE: AppLocale = 'uk'
CATALOG_PAGE_SIZE = 9
RECENT_CARDS_LIMIT = 12
RELATED_LIMIT = 5


class Money(TypedDict):
    amount: int
    currency: Currency


class HomeProduct(TypedDict):
    """``src/types/home.ts``. ``title`` is a flat string, not LocalizedText."""

    id: str
    title: str
    price: Money
    oldPrice: NotRequired[Money]
    imageUrl: NotRequired[str]
    location: NotRequired[str]
    createdAt: str
    badge: NotRequired[BadgeCode]
    categoryName: LocalizedText
    availability: LocalizedText
    sellerName: str


class CatalogProduct(HomeProduct):
    """``src/types/catalog.ts``."""

    categorySlug: str
    subcategorySlug: str
    sellerId: str
    offers: list[DeliveryOption]


CatalogPageSlice = TypedDict(
    'CatalogPageSlice',
    {
        'items': list[CatalogProduct],
        'page': int,
        'pageCount': int,
        'from': int,
        'to': int,
        'total': int,
    },
)
"""``src/lib/filter-catalog.ts``: ``paginateCatalog``. The ``from`` key is a
reserved Python word, so the type is declared with the functional syntax."""


class CatalogFilterCount(TypedDict):
    slug: str
    count: int


class CatalogSellerFilter(TypedDict):
    id: str
    name: str
    count: int


class CatalogDeliveryFilter(TypedDict):
    id: DeliveryOption
    count: int


class CatalogPriceFilter(TypedDict):
    min: int
    max: int
    currency: Currency


class CatalogCategoryFilters(TypedDict):
    """``src/types/catalog-filters.ts``. Counters cover the whole category and
    do not depend on the active filters (same as in the frontend mock data)."""

    categorySlug: str
    totalCount: int
    price: CatalogPriceFilter
    subcategories: list[CatalogFilterCount]
    sellers: list[CatalogSellerFilter]
    locationId: str
    delivery: list[CatalogDeliveryFilter]


class CatalogLink(TypedDict):
    slug: str
    name: LocalizedText


class CatalogCategory(CatalogLink):
    children: list[CatalogLink]


class CityLocation(TypedDict):
    id: str
    city: LocalizedText
    region: LocalizedText


class LocationsResponse(TypedDict):
    locations: list[CityLocation]
    popular: list[CityLocation]
    defaultLocationId: str


class HomeBanner(TypedDict):
    id: str
    title: LocalizedText
    subtitle: NotRequired[LocalizedText]
    href: str
    imageUrl: str
    variant: BannerVariantCode
    textTone: NotRequired[TextToneCode]


class HomeCategory(TypedDict):
    id: str
    slug: str
    name: LocalizedText
    imageUrl: str


class HomeFeed(TypedDict):
    banners: list[HomeBanner]
    popularCategories: list[HomeCategory]
    trending: list[HomeProduct]


class ProductSpec(TypedDict):
    label: LocalizedText
    value: LocalizedText


class RelatedCard(TypedDict):
    id: str
    title: str
    category: LocalizedText
    availability: LocalizedText
    inStock: bool
    price: Money
    oldPrice: NotRequired[Money]
    imageUrl: str
    badge: NotRequired[BadgeCode]
    sellerName: str


class ProductSeller(TypedDict):
    id: str
    name: str
    avatarUrl: NotRequired[str]
    verified: bool
    meta: NotRequired[LocalizedText]
    sold: NotRequired[LocalizedText]
    dispatch: NotRequired[LocalizedText]


class DeliveryPromise(TypedDict):
    prefix: LocalizedText
    emphasis: LocalizedText
    suffix: LocalizedText


class DeliveryBlock(TypedDict):
    free: LocalizedText
    details: LocalizedText


class ProductDescription(TypedDict):
    title: LocalizedText
    lead: LocalizedText
    rest: NotRequired[LocalizedText]


class ProductDetail(TypedDict):
    """``src/data/product-page.ts``."""

    id: str
    brand: str
    title: LocalizedText
    variant: NotRequired[LocalizedText]
    badge: NotRequired[BadgeCode]
    availability: LocalizedText
    inStock: bool
    deliveryPromise: NotRequired[DeliveryPromise]
    price: Money
    oldPrice: NotRequired[Money]
    images: list[str]
    category: LocalizedText
    categorySlug: str
    seller: ProductSeller
    delivery: NotRequired[DeliveryBlock]
    pickup: NotRequired[LocalizedText]
    description: NotRequired[ProductDescription]
    specs: list[ProductSpec]
    similar: list[RelatedCard]
    recent: list[RelatedCard]
