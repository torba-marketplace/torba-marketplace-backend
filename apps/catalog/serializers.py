"""Перетворення моделей каталогу у форму контракту."""

from __future__ import annotations

from decimal import Decimal

from apps.catalog.contracts import BadgeCode, Breadcrumb, ProductSummary
from apps.catalog.models import Product
from apps.catalog.tree import CategoryNode

PRODUCT_LIST_FIELDS = (
    'id',
    'slug',
    'title',
    'price',
    'old_price',
    'currency',
    'image_url',
    'rating',
    'reviews_count',
    'in_stock',
    'is_new',
    'is_trending',
    'is_torba_choice',
    'category__slug',
    'seller__slug',
    'seller__name',
)


def money(value: Decimal | None) -> str | None:
    """Гроші віддаємо рядком, щоб не втратити точність у JSON/JS."""
    return None if value is None else f'{value:.2f}'


def badges_of(product: Product) -> list[BadgeCode]:
    badges: list[BadgeCode] = []
    if product.is_new:
        badges.append('new')
    if product.is_trending:
        badges.append('trending')
    if product.is_torba_choice:
        badges.append('torba_choice')
    return badges


def serialize_product(product: Product) -> ProductSummary:
    return {
        'id': product.id,
        'slug': product.slug,
        'title': product.title,
        'price': money(product.price),
        'oldPrice': money(product.old_price),
        'currency': product.currency,
        'imageUrl': product.image_url,
        'rating': float(product.rating),
        'reviewsCount': product.reviews_count,
        'inStock': product.in_stock,
        'seller': {'slug': product.seller.slug, 'name': product.seller.name},
        'badges': badges_of(product),
        'categorySlug': product.category.slug,
    }


def serialize_breadcrumbs(path: list[CategoryNode]) -> list[Breadcrumb]:
    crumbs: list[Breadcrumb] = [{'name': 'Головна', 'slug': None, 'url': '/'}]
    crumbs.extend(
        {'name': node.name, 'slug': node.slug, 'url': f'/catalog/{node.slug}'}
        for node in path
    )
    return crumbs
