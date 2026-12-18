from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.phone import normalize_phone
from apps.accounts.serializers import AuthResponseSerializer, RegisterSerializer
from apps.catalog.models import Location
from apps.sellers.models import Shop, legal_data_errors
from apps.sellers.services import missing_for_submit
from apps.sellers.validators import normalize_digits, normalize_iban


class ShopSerializer(serializers.ModelSerializer):
    """The seller's own view of the shop (cabinet)."""

    city = serializers.PrimaryKeyRelatedField(read_only=True, help_text='Location id.')
    catalog_id = serializers.CharField(
        source='catalog_seller_id', read_only=True, allow_null=True,
        help_text='Seller id in the public catalog; null until the shop goes live.',
    )
    missing_for_submit = serializers.SerializerMethodField(
        help_text='Fields to fill in before POST /seller/shop/submit.'
    )

    class Meta:
        model = Shop
        fields = (
            'slug', 'name', 'seller_type', 'contact_name', 'contact_phone', 'order_email',
            'city', 'tax_id', 'legal_name', 'iban', 'status', 'moderation_comment',
            'missing_for_submit', 'catalog_id', 'status_changed_at', 'created_at', 'updated_at',
        )
        read_only_fields = fields

    def get_missing_for_submit(self, shop: Shop) -> list[str]:
        return missing_for_submit(shop) if shop.status == Shop.Status.DRAFT else []


class ShopWriteSerializer(serializers.Serializer):
    """Fields a seller fills in. On create only name and seller_type are required."""

    name = serializers.CharField(max_length=120)
    seller_type = serializers.ChoiceField(choices=Shop.SellerType.choices)
    contact_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    contact_phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True,
        help_text='Ukrainian number in any common format; stored as +380XXXXXXXXX.',
    )
    order_email = serializers.EmailField(required=False, allow_blank=True)
    city = serializers.PrimaryKeyRelatedField(
        queryset=Location.objects.all(), required=False, allow_null=True,
        help_text='Location id from GET /api/locations.',
    )
    tax_id = serializers.CharField(
        max_length=16, required=False, allow_blank=True,
        help_text='ЄДРПОУ (8 digits) for ТОВ, РНОКПП (10 digits) for ФОП or a private person.',
    )
    legal_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    iban = serializers.CharField(
        max_length=40, required=False, allow_blank=True, help_text='UA + 27 digits.'
    )

    def validate_name(self, value: str) -> str:
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('This field may not be blank.')
        return value

    def validate_contact_phone(self, value: str) -> str:
        if not value:
            return ''
        try:
            return normalize_phone(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from None

    def validate_order_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_tax_id(self, value: str) -> str:
        return normalize_digits(value)

    def validate_iban(self, value: str) -> str:
        return normalize_iban(value)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # On create, check the legal data formats here so that errors land
        # under the right field (also inside the nested seller registration).
        # On update the service checks them against the merged shop.
        if not self.partial:
            errors = legal_data_errors(Shop(**attrs))
            if errors:
                raise serializers.ValidationError(errors)
        return attrs


class ShopResponseSerializer(serializers.Serializer):
    shop = ShopSerializer()


class BecomeSellerResponseSerializer(AuthResponseSerializer):
    shop = ShopSerializer()


class SellerRegisterSerializer(serializers.Serializer):
    account = RegisterSerializer()
    shop = ShopWriteSerializer()
