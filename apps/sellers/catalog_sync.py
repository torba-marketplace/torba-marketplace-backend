"""Keeps the shop's public storefront (``catalog.Seller``) in step with the shop.

The shop is the source of truth for name, city and "verified"; the catalog
only displays them. The catalog code is untouched: rows are written through
its models.
"""

from __future__ import annotations

from django.db import transaction

from apps.catalog.models import Product
from apps.catalog.models import Seller as CatalogSeller
from apps.sellers.models import Shop
from apps.sellers.slugs import unique_slug


def _fields(shop: Shop) -> dict:
    return {
        'name': shop.name,
        'location_id': shop.city_id,
        'verified': shop.status == Shop.Status.ACTIVE,
    }


@transaction.atomic
def ensure_catalog_seller(shop: Shop) -> CatalogSeller:
    """Return the shop's catalog seller, creating it on first need."""
    if shop.catalog_seller_id:
        return sync_catalog_seller(shop)

    # The slug becomes a public id from now on. Make sure no catalog row
    # (e.g. one seeded after the shop was created) already uses it.
    if CatalogSeller.objects.filter(id=shop.slug).exists():
        from apps.sellers.services import is_slug_taken

        shop.slug = unique_slug(shop.name, lambda s: is_slug_taken(s, exclude=shop))

    seller = CatalogSeller.objects.create(
        id=shop.slug, joined_year=shop.created_at.year, **_fields(shop)
    )
    shop.catalog_seller = seller
    shop.save(update_fields=['slug', 'catalog_seller', 'updated_at'])
    return seller


def sync_catalog_seller(shop: Shop) -> CatalogSeller | None:
    """Copy name, city and verified to the catalog.

    Creates the catalog seller when the shop is active; a shop that was
    never live has nothing in the catalog and gets nothing here.
    """
    if not shop.catalog_seller_id:
        if shop.status == Shop.Status.ACTIVE:
            return ensure_catalog_seller(shop)
        return None
    fields = _fields(shop)
    CatalogSeller.objects.filter(id=shop.catalog_seller_id).update(**fields)
    seller = shop.catalog_seller
    for key, value in fields.items():
        setattr(seller, key, value)
    return seller


def hide_products(shop: Shop) -> None:
    """On block: take the shop's visible products out of the catalog."""
    if not shop.catalog_seller_id:
        return
    visible = Product.objects.filter(seller_id=shop.catalog_seller_id, in_catalog=True)
    ids = list(visible.values_list('id', flat=True))
    visible.update(in_catalog=False)
    shop.products_hidden_by_block = ids
    shop.save(update_fields=['products_hidden_by_block', 'updated_at'])


def restore_products(shop: Shop) -> None:
    """On unblock: return only what the block hid, not products hidden by hand."""
    if shop.catalog_seller_id and shop.products_hidden_by_block:
        Product.objects.filter(
            seller_id=shop.catalog_seller_id, id__in=shop.products_hidden_by_block
        ).update(in_catalog=True)
    shop.products_hidden_by_block = []
    shop.save(update_fields=['products_hidden_by_block', 'updated_at'])
