from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.accounts.phone import validate_phone
from apps.sellers.slugs import SLUG_MAX_LENGTH
from apps.sellers.validators import (
    EDRPOU_INVALID,
    IBAN_INVALID,
    RNOKPP_INVALID,
    is_valid_edrpou,
    is_valid_iban_ua,
    is_valid_rnokpp,
)


def clean_name(name: str) -> str:
    return ' '.join((name or '').split())


def name_key(name: str) -> str:
    return clean_name(name).casefold()


class Shop(models.Model):
    """A seller's shop: owner, public name, contacts, legal data, moderation.

    One shop per user. Owning a shop is what makes a user a seller.
    The public storefront (cards, filters) lives in ``catalog.Seller``,
    linked through ``catalog_seller``.
    """

    class SellerType(models.TextChoices):
        FOP = 'fop', 'ФОП'
        TOV = 'tov', 'ТОВ'
        INDIVIDUAL = 'individual', 'Private person'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        PENDING = 'pending_verification', 'Pending verification'
        ACTIVE = 'active', 'Active'
        BLOCKED = 'blocked', 'Blocked'

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='shop'
    )

    # Step 1: shop profile
    name = models.CharField('name', max_length=120)
    # Normalized name for case-insensitive uniqueness. Kept in Python because
    # SQLite's lower() does not handle Cyrillic.
    name_key = models.CharField(max_length=120, unique=True, editable=False)
    slug = models.SlugField('URL slug', max_length=SLUG_MAX_LENGTH, unique=True)
    seller_type = models.CharField('seller type', max_length=20, choices=SellerType.choices)
    contact_name = models.CharField('contact person', max_length=150, blank=True)
    contact_phone = models.CharField(
        'work phone', max_length=13, blank=True, validators=[validate_phone]
    )
    order_email = models.EmailField('email for orders', blank=True)
    city = models.ForeignKey(
        'catalog.Location',
        verbose_name='dispatch city',
        null=True,
        blank=True,
        # SET_NULL, not PROTECT: `seed_catalog --reset` deletes all locations.
        on_delete=models.SET_NULL,
        related_name='shops',
    )

    # Step 2: legal data (optional for a draft)
    tax_id = models.CharField(
        'ЄДРПОУ / РНОКПП',
        max_length=10,
        blank=True,
        help_text='ЄДРПОУ (8 digits) for ТОВ, РНОКПП (10 digits) for ФОП or a private person.',
    )
    legal_name = models.CharField('legal name', max_length=255, blank=True)
    iban = models.CharField('IBAN', max_length=29, blank=True)

    # Moderation
    status = models.CharField(
        'status', max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    status_before_block = models.CharField(
        max_length=20, choices=Status.choices, blank=True, editable=False
    )
    moderation_comment = models.TextField(
        'moderator comment',
        blank=True,
        help_text='Why the shop was rejected or blocked; the seller sees it.',
    )
    status_changed_at = models.DateTimeField(null=True, blank=True)

    catalog_seller = models.OneToOneField(
        'catalog.Seller',
        verbose_name='catalog seller',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='shop',
        help_text='Public storefront in the catalog; created when the shop goes live.',
    )

    products_hidden_by_block = models.JSONField(
        default=list,
        blank=True,
        editable=False,
        help_text='Products the block took out of the catalog; unblocking returns only these.',
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'shop'
        verbose_name_plural = 'shops'
        ordering = ('-created_at',)

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name = clean_name(self.name)
        self.name_key = name_key(self.name)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        errors = legal_data_errors(self)
        if errors:
            raise ValidationError(errors)


def legal_data_errors(shop: Shop) -> dict[str, list[str]]:
    """Format/checksum problems of filled-in legal fields (empty is fine here)."""
    errors: dict[str, list[str]] = {}
    if shop.tax_id:
        if shop.seller_type == Shop.SellerType.TOV:
            if not is_valid_edrpou(shop.tax_id):
                errors['tax_id'] = [EDRPOU_INVALID]
        elif not is_valid_rnokpp(shop.tax_id):
            errors['tax_id'] = [RNOKPP_INVALID]
    if shop.iban and not is_valid_iban_ua(shop.iban):
        errors['iban'] = [IBAN_INVALID]
    return errors


class ShopStatusLog(models.Model):
    """Moderation history: every status change, who made it and why."""

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='status_log')
    from_status = models.CharField(max_length=20, choices=Shop.Status.choices, blank=True)
    to_status = models.CharField(max_length=20, choices=Shop.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+',
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'status change'
        verbose_name_plural = 'status history'
        ordering = ('-created_at', '-id')

    def __str__(self) -> str:
        return f'{self.from_status or "—"} → {self.to_status}'
