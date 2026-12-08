from __future__ import annotations

from decimal import Decimal

from apps.catalog.models import Category, Location, Product, Seller


def make_location(slug: str, name: str | None = None) -> Location:
    return Location.objects.create(slug=slug, name=name or slug.title())


def make_category(
    slug: str,
    name: str | None = None,
    parent: Category | None = None,
    position: int = 0,
) -> Category:
    return Category.objects.create(
        slug=slug,
        name=name or slug.title(),
        parent=parent,
        position=position,
    )


def make_seller(
    slug: str,
    location: Location,
    name: str | None = None,
    rating: str = '4.5',
) -> Seller:
    return Seller.objects.create(
        slug=slug,
        name=name or slug.title(),
        location=location,
        rating=Decimal(rating),
    )


def make_product(
    slug: str,
    category: Category,
    seller: Seller,
    price: str | int,
    *,
    title: str | None = None,
    has_delivery: bool = True,
    has_pickup: bool = False,
    **extra: object,
) -> Product:
    return Product.objects.create(
        slug=slug,
        title=title or slug.replace('-', ' ').title(),
        category=category,
        seller=seller,
        price=Decimal(str(price)),
        has_delivery=has_delivery,
        has_pickup=has_pickup,
        **extra,
    )
