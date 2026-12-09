"""Product page endpoints.

``GET /api/products/<product_id>`` returns ``ProductDetail`` from
``src/data/product-page.ts``: the product itself, its seller, its specs and two
card blocks — "similar" and "recent" from the same root category.

``GET /api/products/cards?ids=a,b,c`` resolves a list of ids into ``RelatedCard``
in a single query: the frontend keeps the view history in localStorage
(``src/lib/shop-lists.ts``) and would otherwise have to hit the detail endpoint
once per id.
"""

from __future__ import annotations

from django.db.models import Q, QuerySet
from django.http import HttpRequest, HttpResponse
from django.views.decorators.http import require_GET

from apps.catalog import localization as loc
from apps.catalog import serializers
from apps.catalog.api.http import error_response, json_response, read_locale
from apps.catalog.contracts import (
    RECENT_CARDS_LIMIT,
    RELATED_LIMIT,
    AppLocale,
    ProductDescription,
    ProductDetail,
    ProductSeller,
    RelatedCard,
)
from apps.catalog.models import Category, Product

DETAIL_RELATIONS = (
    'category',
    'category__parent',
    'seller',
    'seller__location',
    'location',
)


def detail_queryset() -> QuerySet[Product]:
    return Product.objects.select_related(*DETAIL_RELATIONS).prefetch_related(
        'images', 'specs'
    )


def cards_queryset() -> QuerySet[Product]:
    return Product.objects.select_related(*serializers.CARD_RELATIONS).prefetch_related(
        'images'
    )


def root_tree_cards(root: Category, exclude_id: str) -> QuerySet[Product]:
    """Products of the root category together with its subcategories, excluding the product itself."""
    return cards_queryset().filter(
        Q(category=root) | Q(category__parent=root)
    ).exclude(id=exclude_id)


def seller_block(product: Product) -> ProductSeller:
    seller = product.seller
    payload: ProductSeller = {
        'id': seller.id,
        'name': seller.name,
        'verified': seller.verified,
    }
    if seller.avatar_url:
        payload['avatarUrl'] = seller.avatar_url
    meta = loc.seller_meta(seller)
    if meta is not None:
        payload['meta'] = meta
    sold = loc.seller_sold(seller)
    if sold is not None:
        payload['sold'] = sold
    dispatch = loc.seller_dispatch(seller)
    if dispatch is not None:
        payload['dispatch'] = dispatch
    return payload


def description_block(product: Product) -> ProductDescription | None:
    """The ``description`` key disappears entirely when there is neither a title nor a lead."""
    title = loc.optional_field(product, 'description_title')
    lead = loc.optional_field(product, 'description_lead')
    if title is None and lead is None:
        return None
    payload: ProductDescription = {
        'title': title if title is not None else loc.text('', ''),
        'lead': lead if lead is not None else loc.text('', ''),
    }
    rest = loc.optional_field(product, 'description_rest')
    if rest is not None:
        payload['rest'] = rest
    return payload


def product_payload(product: Product, lang: AppLocale) -> ProductDetail:
    root = serializers.root_of(product.category)
    payload: ProductDetail = {
        'id': product.id,
        'brand': product.brand or product.seller.name,
        'title': loc.field(product, 'title'),
        'availability': serializers.availability_of(product),
        'inStock': product.in_stock,
        'price': serializers.money(product.price),
        'images': [image.url for image in product.images.all()],
        'category': loc.field(root, 'name'),
        'categorySlug': root.slug,
        'seller': seller_block(product),
        'specs': [serializers.product_spec(spec) for spec in product.specs.all()],
        'similar': [
            serializers.related_card(item, lang)
            for item in root_tree_cards(root, product.id).order_by('position', 'id')[
                :RELATED_LIMIT
            ]
        ],
        'recent': [
            serializers.related_card(item, lang)
            for item in root_tree_cards(root, product.id).order_by(
                '-created_at', 'id'
            )[:RELATED_LIMIT]
        ],
    }
    variant = loc.optional_field(product, 'variant')
    if variant is not None:
        payload['variant'] = variant
    if product.badge:
        payload['badge'] = product.badge
    promise = loc.delivery_promise(product.delivery_eta, product.location)
    if promise is not None:
        payload['deliveryPromise'] = promise
    if product.old_price is not None:
        payload['oldPrice'] = serializers.money(product.old_price)
    delivery = loc.delivery_block(product.free_delivery_from)
    if delivery is not None:
        payload['delivery'] = delivery
    if product.has_pickup:
        pickup = loc.pickup_text(product.location)
        if pickup is not None:
            payload['pickup'] = pickup
    description = description_block(product)
    if description is not None:
        payload['description'] = description
    return payload


def read_card_ids(request: HttpRequest) -> list[str]:
    """``?ids=a,b&ids=c`` -> ``['a', 'b', 'c']``: duplicates collapse, order is kept."""
    tokens: list[str] = []
    for raw in request.GET.getlist('ids'):
        for token in raw.split(','):
            value = token.strip()
            if value:
                tokens.append(value)
    return list(dict.fromkeys(tokens))[:RECENT_CARDS_LIMIT]


@require_GET
def product_detail(request: HttpRequest, product_id: str) -> HttpResponse:
    """Product page ``src/app/product/[id]``."""
    product = detail_queryset().filter(id=product_id).first()
    if product is None:
        return error_response(
            'product_not_found', f'Product "{product_id}" was not found.', 404
        )
    return json_response(product_payload(product, read_locale(request)))


@require_GET
def product_cards(request: HttpRequest) -> HttpResponse:
    """Bulk cards by a list of ids. Unknown ids simply do not reach the response."""
    ids = read_card_ids(request)
    if not ids:
        return json_response({'items': []})
    lang = read_locale(request)
    found = {product.id: product for product in cards_queryset().filter(id__in=ids)}
    items: list[RelatedCard] = [
        serializers.related_card(found[item_id], lang)
        for item_id in ids
        if item_id in found
    ]
    return json_response({'items': items})
