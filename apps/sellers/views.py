from __future__ import annotations

from django.db import transaction
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.services import account_exists_error, find_conflicts, register_user
from apps.accounts.views import auth_payload
from apps.common.exceptions import ApiError, ErrorSerializer
from apps.sellers import services
from apps.sellers.access import IsSeller
from apps.sellers.models import Shop
from apps.sellers.serializers import (
    BecomeSellerResponseSerializer,
    SellerRegisterSerializer,
    ShopSerializer,
    ShopWriteSerializer,
)

TAG = ['Seller']

SHOP_EXAMPLE = {
    'name': 'Квіти Оленки',
    'seller_type': 'fop',
    'contact_name': 'Олена Коваленко',
    'contact_phone': '+380671234567',
    'order_email': 'orders@kvity.ua',
    'city': 'kyiv',
    'tax_id': '1234567899',
    'legal_name': 'ФОП Коваленко Олена Петрівна',
}

SHOP_RESPONSE_EXAMPLE = {
    'slug': 'kvity-olenky', **SHOP_EXAMPLE, 'iban': '', 'status': 'draft',
    'moderation_comment': '', 'missing_for_submit': [], 'catalog_id': None,
    'status_changed_at': None, 'created_at': '2026-12-18T10:00:00Z',
    'updated_at': '2026-12-18T10:00:00Z',
}

ERROR_EXAMPLES = [
    OpenApiExample(
        'Not a seller', response_only=True, status_codes=['403'],
        value={'error': {'code': 'not_a_seller',
                         'message': 'This is only for sellers. Create a shop to become a seller.'}},
    ),
]

NAME_TAKEN_EXAMPLE = OpenApiExample(
    'Name taken', response_only=True, status_codes=['409'],
    value={'error': {'code': 'shop_name_taken',
                     'message': 'A shop with this name already exists. Choose another name.',
                     'fields': {'name': ['This name is already taken.']}}},
)

INVALID_TAX_ID_EXAMPLE = OpenApiExample(
    'Invalid ЄДРПОУ / РНОКПП', response_only=True, status_codes=['400'],
    value={'error': {'code': 'validation_error', 'message': 'Invalid input.',
                     'fields': {'tax_id': ['РНОКПП (ІПН) must be 10 digits with a valid '
                                           'check digit.']}}},
)


def _shop_of(user: User) -> Shop:
    return Shop.objects.select_related('city', 'catalog_seller').get(owner=user)


class SellerRegisterView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_scope = 'auth_register'

    @extend_schema(
        tags=TAG,
        summary='Register as a seller: account and shop in one step',
        description=(
            'Creates a user with roles ["buyer", "seller"] and a shop in draft. '
            'Shop: only name and seller_type are required now; the rest can be '
            'filled in later with PATCH /seller/shop before sending it for verification.'
        ),
        request=SellerRegisterSerializer,
        responses={201: BecomeSellerResponseSerializer, 400: ErrorSerializer,
                   409: ErrorSerializer, 429: ErrorSerializer},
        examples=[
            OpenApiExample(
                'ФОП', request_only=True,
                value={'account': {'phone': '+380501234567', 'password': 'my-secret-pass',
                                   'first_name': 'Олена'},
                       'shop': SHOP_EXAMPLE},
            ),
            OpenApiExample(
                'Minimal', request_only=True,
                value={'account': {'email': 'seller@example.com', 'password': 'my-secret-pass'},
                       'shop': {'name': 'Ягідна ферма', 'seller_type': 'individual'}},
            ),
            OpenApiExample(
                'Nested validation errors', response_only=True, status_codes=['400'],
                value={'error': {'code': 'validation_error', 'message': 'Invalid input.',
                                 'fields': {'account': {'phone': ['Enter a valid Ukrainian '
                                                                  'phone number, e.g. '
                                                                  '+380501234567.']},
                                            'shop': {'tax_id': ['ЄДРПОУ must be 8 digits '
                                                                'with a valid check digit.']}}}},
            ),
            NAME_TAKEN_EXAMPLE,
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = SellerRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = serializer.validated_data['account']
        shop_data = serializer.validated_data['shop']

        conflicts = find_conflicts(account.get('email'), account.get('phone'))
        if conflicts:
            raise account_exists_error(conflicts)
        if services.is_name_taken(shop_data['name']):
            raise ApiError(
                'shop_name_taken',
                'A shop with this name already exists. Choose another name.',
                status.HTTP_409_CONFLICT,
                fields={'shop': {'name': ['This name is already taken.']}},
            )

        with transaction.atomic():  # no account without its shop
            user = register_user(**account)
            shop = services.create_shop(user, **shop_data)

        user = User.objects.get(pk=user.pk)
        return Response(
            {**auth_payload(user), 'shop': ShopSerializer(shop).data},
            status=status.HTTP_201_CREATED,
        )


class ShopView(APIView):
    """POST: a buyer opens a shop. GET/PATCH live on /seller/shop/me and /seller/shop."""

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated()]
        return [IsSeller()]

    @extend_schema(
        tags=TAG,
        summary='Become a seller: open a shop for the current buyer',
        description=(
            'Adds the seller role to the existing account (no new account). '
            'Returns the shop and a new token pair that already includes the role.'
        ),
        request=ShopWriteSerializer,
        responses={200: BecomeSellerResponseSerializer, 400: ErrorSerializer,
                   401: ErrorSerializer, 409: ErrorSerializer},
        examples=[
            OpenApiExample('ФОП', value=SHOP_EXAMPLE, request_only=True),
            OpenApiExample('Private person', request_only=True,
                           value={'name': 'Ягідна ферма', 'seller_type': 'individual'}),
            OpenApiExample(
                'Already a seller', response_only=True, status_codes=['409'],
                value={'error': {'code': 'shop_exists', 'message': 'You already have a shop.'}},
            ),
            NAME_TAKEN_EXAMPLE,
            INVALID_TAX_ID_EXAMPLE,
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = ShopWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shop = services.create_shop(request.user, **serializer.validated_data)
        user = User.objects.get(pk=request.user.pk)
        return Response({**auth_payload(user), 'shop': ShopSerializer(shop).data})

    @extend_schema(
        tags=TAG,
        summary='Edit the shop',
        description=(
            'Send only the fields to change. Draft: anything. Pending verification: '
            'contacts and IBAN, not legal data (409 shop_under_review). Active: changing '
            'legal data (seller_type, tax_id, legal_name) sends the shop back to '
            'verification. Blocked: nothing (403 shop_blocked).'
        ),
        request=ShopWriteSerializer(partial=True),
        responses={200: ShopSerializer, 400: ErrorSerializer, 401: ErrorSerializer,
                   403: ErrorSerializer, 409: ErrorSerializer},
        examples=[
            OpenApiExample('Contacts', request_only=True,
                           value={'contact_phone': '+380631234567', 'iban':
                                  'UA213223130000026007233566001'}),
            OpenApiExample(
                'Legal data locked during verification', response_only=True,
                status_codes=['409'],
                value={'error': {'code': 'shop_under_review',
                                 'message': 'Legal data cannot be changed while the shop is '
                                            'being verified.',
                                 'fields': {'legal_name': ['Locked during verification.']}}},
            ),
            NAME_TAKEN_EXAMPLE,
            INVALID_TAX_ID_EXAMPLE,
            *ERROR_EXAMPLES,
        ],
    )
    def patch(self, request: Request) -> Response:
        shop = _shop_of(request.user)
        serializer = ShopWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        shop = services.update_shop(shop, serializer.validated_data, request.user)
        return Response(ShopSerializer(shop).data)


class MyShopView(APIView):
    permission_classes = [IsSeller]

    @extend_schema(
        tags=TAG,
        summary="The current seller's shop",
        description='Status, moderator comment (why rejected/blocked) and what is '
                    'still missing before sending for verification.',
        responses={200: ShopSerializer, 401: ErrorSerializer, 403: ErrorSerializer},
        examples=[OpenApiExample('Draft', value=SHOP_RESPONSE_EXAMPLE, response_only=True),
                  *ERROR_EXAMPLES],
    )
    def get(self, request: Request) -> Response:
        return Response(ShopSerializer(_shop_of(request.user)).data)


class SubmitShopView(APIView):
    permission_classes = [IsSeller]

    @extend_schema(
        tags=TAG,
        summary='Send the shop for verification (draft → pending_verification)',
        request=None,
        responses={200: ShopSerializer, 400: ErrorSerializer, 401: ErrorSerializer,
                   403: ErrorSerializer, 409: ErrorSerializer},
        examples=[
            OpenApiExample(
                'Missing fields', response_only=True, status_codes=['400'],
                value={'error': {'code': 'shop_incomplete',
                                 'message': 'Fill in the required fields before sending the '
                                            'shop for verification.',
                                 'fields': {'tax_id': ['Required before the shop can be sent '
                                                       'for verification.']}}},
            ),
            OpenApiExample(
                'Not a draft', response_only=True, status_codes=['409'],
                value={'error': {'code': 'invalid_status',
                                 'message': 'Cannot submit a shop with status "Active".',
                                 'shop_status': 'active'}},
            ),
            *ERROR_EXAMPLES,
        ],
    )
    def post(self, request: Request) -> Response:
        shop = services.submit_shop(_shop_of(request.user), request.user)
        return Response(ShopSerializer(shop).data)
