"""Shop lifecycle: creation, editing rules and status transitions.

Statuses change only through these functions (API and admin both call them):

    draft ──submit──▶ pending_verification ──approve──▶ active
      ▲                     │
      └──────reject─────────┘
    any ──block──▶ blocked ──unblock──▶ status before the block

Editing: legal data is frozen while the shop is under review; changing it
on an active shop sends the shop back to review. A blocked shop can't edit.
"""

from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status as http

from apps.catalog.models import Seller as CatalogSeller
from apps.common.exceptions import ApiError
from apps.sellers import catalog_sync
from apps.sellers.models import Shop, ShopStatusLog, clean_name, legal_data_errors, name_key
from apps.sellers.slugs import unique_slug

Status = Shop.Status

PROFILE_FIELDS = ('name', 'seller_type', 'contact_name', 'contact_phone', 'order_email', 'city')
LEGAL_FIELDS = ('seller_type', 'tax_id', 'legal_name')
EDITABLE_FIELDS = PROFILE_FIELDS + ('tax_id', 'legal_name', 'iban')

REQUIRED_FOR_SUBMIT = {
    Shop.SellerType.FOP: PROFILE_FIELDS + ('tax_id', 'legal_name'),
    Shop.SellerType.TOV: PROFILE_FIELDS + ('tax_id', 'legal_name'),
    Shop.SellerType.INDIVIDUAL: PROFILE_FIELDS,
}

REQUIRED_MESSAGE = 'Required before the shop can be sent for verification.'
RECHECK_COMMENT = 'Legal data changed: the shop needs verification again.'


# --- errors ------------------------------------------------------------------

def _name_taken() -> ApiError:
    return ApiError(
        'shop_name_taken',
        'A shop with this name already exists. Choose another name.',
        http.HTTP_409_CONFLICT,
        fields={'name': ['This name is already taken.']},
    )


def _invalid_status(shop: Shop, action: str) -> ApiError:
    return ApiError(
        'invalid_status',
        f'Cannot {action} a shop with status "{shop.get_status_display()}".',
        http.HTTP_409_CONFLICT,
        shop_status=shop.status,
    )


def _validation(errors: dict[str, list[str]]) -> ApiError:
    return ApiError('validation_error', 'Invalid input.', fields=errors)


# --- helpers -----------------------------------------------------------------

def is_name_taken(name: str, exclude: Shop | None = None) -> bool:
    qs = Shop.objects.filter(name_key=name_key(name))
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    return qs.exists()


def is_slug_taken(slug: str, exclude: Shop | None = None) -> bool:
    """Shop slugs become catalog seller ids, so both tables must be free."""
    shops = Shop.objects.filter(slug=slug)
    sellers = CatalogSeller.objects.filter(id=slug)
    if exclude is not None:
        shops = shops.exclude(pk=exclude.pk)
        if exclude.catalog_seller_id:
            sellers = sellers.exclude(id=exclude.catalog_seller_id)
    return shops.exists() or sellers.exists()


def missing_for_submit(shop: Shop) -> list[str]:
    required = REQUIRED_FOR_SUBMIT.get(shop.seller_type, PROFILE_FIELDS)
    return [f for f in required if not getattr(shop, f if f != 'city' else 'city_id')]


def _log(shop: Shop, from_status: str, by: Any, comment: str = '') -> None:
    ShopStatusLog.objects.create(
        shop=shop, from_status=from_status, to_status=shop.status,
        changed_by=by if getattr(by, 'pk', None) else None, comment=comment,
    )


# --- create / update ---------------------------------------------------------

def create_shop(owner: Any, **data: Any) -> Shop:
    """New shop in draft. Only ``name`` and ``seller_type`` are required."""
    if Shop.objects.filter(owner=owner).exists():
        raise ApiError('shop_exists', 'You already have a shop.', http.HTTP_409_CONFLICT)
    unknown = set(data) - set(EDITABLE_FIELDS)
    if unknown:
        raise ValueError(f'Not editable: {sorted(unknown)}')

    shop = Shop(owner=owner, **data)
    shop.name = clean_name(shop.name)
    if is_name_taken(shop.name):
        raise _name_taken()
    errors = legal_data_errors(shop)
    if errors:
        raise _validation(errors)
    shop.slug = unique_slug(shop.name, is_slug_taken)
    try:
        with transaction.atomic():
            shop.save()
            _log(shop, '', owner)
    except IntegrityError:
        # A concurrent request took the name, slug or created a shop first.
        if Shop.objects.filter(owner=owner).exists():
            raise ApiError('shop_exists', 'You already have a shop.', http.HTTP_409_CONFLICT) from None
        if is_name_taken(shop.name):
            raise _name_taken() from None
        raise
    return shop


def update_shop(shop: Shop, changes: dict[str, Any], by: Any) -> Shop:
    """Apply a seller's edits following the per-status rules."""
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown:
        raise ValueError(f'Not editable: {sorted(unknown)}')

    with transaction.atomic():
        shop = Shop.objects.select_for_update().get(pk=shop.pk)
        if shop.status == Status.BLOCKED:
            raise ApiError('shop_blocked', 'This shop is blocked and cannot be edited.',
                           http.HTTP_403_FORBIDDEN)

        changed = {k: v for k, v in changes.items() if getattr(shop, k) != v}
        if 'name' in changed:
            changed['name'] = clean_name(changed['name'])
            if changed['name'] == shop.name:
                del changed['name']
        legal_changed = sorted(set(changed) & set(LEGAL_FIELDS))
        if shop.status == Status.PENDING and legal_changed:
            raise ApiError(
                'shop_under_review',
                'Legal data cannot be changed while the shop is being verified.',
                http.HTTP_409_CONFLICT,
                fields={f: ['Locked during verification.'] for f in legal_changed},
            )

        for field, value in changed.items():
            setattr(shop, field, value)

        if 'name' in changed:
            if is_name_taken(shop.name, exclude=shop):
                raise _name_taken()
            # The slug is part of public URLs once the shop is in the catalog.
            if shop.catalog_seller_id is None:
                shop.slug = unique_slug(shop.name, lambda s: is_slug_taken(s, exclude=shop))

        errors = legal_data_errors(shop)
        if errors:
            raise _validation(errors)

        if not changed:
            return shop
        try:
            with transaction.atomic():
                shop.save()
        except IntegrityError:
            raise _name_taken() from None

        if shop.status == Status.ACTIVE and legal_changed:
            _move(shop, Status.PENDING, by, RECHECK_COMMENT, keep_comment=True)
        else:
            catalog_sync.sync_catalog_seller(shop)
    return shop


# --- status transitions --------------------------------------------------------

def _locked(shop: Shop) -> Shop:
    return Shop.objects.select_for_update().get(pk=shop.pk)


def _move(shop: Shop, to: str, by: Any, comment: str = '', *, keep_comment: bool = False) -> Shop:
    from_status = shop.status
    shop.status = to
    shop.status_changed_at = timezone.now()
    if not keep_comment:
        shop.moderation_comment = comment
    shop.save(update_fields=['status', 'status_before_block', 'moderation_comment',
                             'status_changed_at', 'updated_at'])
    _log(shop, from_status, by, comment)
    catalog_sync.sync_catalog_seller(shop)
    return shop


def _reason(reason: str | None) -> str:
    reason = (reason or '').strip()
    if not reason:
        raise ApiError('reason_required', 'Give a reason; the seller will see it.',
                       fields={'reason': ['This field is required.']})
    return reason


@transaction.atomic
def submit_shop(shop: Shop, by: Any) -> Shop:
    """Seller sends a draft for verification."""
    shop = _locked(shop)
    if shop.status != Status.DRAFT:
        raise _invalid_status(shop, 'submit')
    missing = missing_for_submit(shop)
    errors = {f: [REQUIRED_MESSAGE] for f in missing} | legal_data_errors(shop)
    if errors:
        raise ApiError(
            'shop_incomplete',
            'Fill in the required fields before sending the shop for verification.',
            fields=errors,
        )
    return _move(shop, Status.PENDING, by)


@transaction.atomic
def approve_shop(shop: Shop, by: Any) -> Shop:
    shop = _locked(shop)
    if shop.status != Status.PENDING:
        raise _invalid_status(shop, 'approve')
    return _move(shop, Status.ACTIVE, by)


@transaction.atomic
def reject_shop(shop: Shop, by: Any, reason: str) -> Shop:
    reason = _reason(reason)
    shop = _locked(shop)
    if shop.status != Status.PENDING:
        raise _invalid_status(shop, 'reject')
    return _move(shop, Status.DRAFT, by, reason)


@transaction.atomic
def block_shop(shop: Shop, by: Any, reason: str) -> Shop:
    reason = _reason(reason)
    shop = _locked(shop)
    if shop.status == Status.BLOCKED:
        raise _invalid_status(shop, 'block')
    shop.status_before_block = shop.status
    shop = _move(shop, Status.BLOCKED, by, reason)
    catalog_sync.hide_products(shop)
    return shop


@transaction.atomic
def unblock_shop(shop: Shop, by: Any) -> Shop:
    shop = _locked(shop)
    if shop.status != Status.BLOCKED:
        raise _invalid_status(shop, 'unblock')
    to = shop.status_before_block or Status.DRAFT
    shop.status_before_block = ''
    shop = _move(shop, to, by)
    catalog_sync.restore_products(shop)
    return shop
