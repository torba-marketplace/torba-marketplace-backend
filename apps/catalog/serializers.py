"""Серіалізація моделей у структури фронтенду.

Плоскі (не двомовні) поля контракту — ``HomeProduct.title``,
``RelatedCard.title``, ``ProductDetail.brand``, ``*.sellerName``,
``HomeProduct.location`` — віддаються мовою із ``?lang=``; решта полів
двомовні. Це та сама розвилка, яку фронт лишив відкритою в
``src/config/locations.ts`` («?lang= vs bilingual payload»): обрано
двомовний payload плюс ``?lang=`` саме для плоских рядків.
"""

from __future__ import annotations

from apps.catalog import localization as loc
from apps.catalog.contracts import (
    AppLocale,
    CatalogLink,
    CatalogProduct,
    CityLocation,
    HomeProduct,
    Money,
    ProductSpec,
    RelatedCard,
)
from apps.catalog.models import Category, Location, Product
from apps.catalog.models import ProductSpec as ProductSpecModel

CARD_RELATIONS = ('category', 'category__parent', 'seller', 'location')


def money(amount: int) -> Money:
    return {'amount': amount, 'currency': 'UAH'}


def iso(value) -> str:
    return value.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def pick(instance: object, name: str, lang: AppLocale) -> str:
    return getattr(instance, f'{name}_{lang}')


def root_of(category: Category) -> Category:
    return category.parent or category


def cover_url(product: Product) -> str:
    images = list(product.images.all())
    return images[0].url if images else ''


def category_link(category: Category) -> CatalogLink:
    return {'slug': category.slug, 'name': loc.field(category, 'name')}


def city_location(location: Location) -> CityLocation:
    return {
        'id': location.id,
        'city': loc.field(location, 'city'),
        'region': loc.field(location, 'region'),
    }


def product_spec(spec: ProductSpecModel) -> ProductSpec:
    return {'label': loc.field(spec, 'label'), 'value': loc.field(spec, 'value')}


def availability_of(product: Product):
    return loc.availability_text(product.availability, product.available_from)


def home_product(product: Product, lang: AppLocale) -> HomeProduct:
    root = root_of(product.category)
    payload: HomeProduct = {
        'id': product.id,
        'title': pick(product, 'title', lang),
        'price': money(product.price),
        'createdAt': iso(product.created_at),
        'categoryName': loc.field(root, 'name'),
        'availability': availability_of(product),
        'sellerName': product.seller.name,
    }
    if product.old_price is not None:
        payload['oldPrice'] = money(product.old_price)
    cover = cover_url(product)
    if cover:
        payload['imageUrl'] = cover
    if product.location is not None:
        payload['location'] = pick(product.location, 'city', lang)
    if product.badge:
        payload['badge'] = product.badge
    return payload


def catalog_product(product: Product, lang: AppLocale) -> CatalogProduct:
    payload = home_product(product, lang)
    category = product.category
    root = root_of(category)
    offers = []
    if product.has_delivery:
        offers.append('delivery')
    if product.has_pickup:
        offers.append('pickup')
    return {
        **payload,
        'categorySlug': root.slug,
        'subcategorySlug': category.slug if category.parent_id else '',
        'sellerId': product.seller_id,
        'offers': offers,
    }


def related_card(product: Product, lang: AppLocale) -> RelatedCard:
    root = root_of(product.category)
    payload: RelatedCard = {
        'id': product.id,
        'title': pick(product, 'title', lang),
        'category': loc.field(root, 'name'),
        'availability': availability_of(product),
        'inStock': product.in_stock,
        'price': money(product.price),
        'imageUrl': cover_url(product),
        'sellerName': product.seller.name,
    }
    if product.old_price is not None:
        payload['oldPrice'] = money(product.old_price)
    if product.badge:
        payload['badge'] = product.badge
    return payload
