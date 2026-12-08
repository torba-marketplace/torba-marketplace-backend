"""Вибірка каталогу: фільтри, сортування, пагінація, фасети.

Фасети рахуємо *диз'юнктивно*: лічильники кожної групи рахуються із
застосованими фільтрами **всіх інших** груп, але без фільтра самої групи.
Інакше, обравши одного продавця, користувач побачив би «1 продавець» у
сайдбарі й не зміг би додати другого.

Два наскрізні інваріанти запитів:

* кожне сортування завершується ``-id`` — без унікального ключа рядки з
  однаковою ціною/рейтингом «пливуть» між сторінками;
* перед ``values().annotate()`` викликаємо ``order_by()`` — інакше
  ``Meta.ordering`` потрапляє в ``GROUP BY`` і ламає лічильники.
"""

from __future__ import annotations

from math import ceil

from django.db.models import Count, Max, Min, Q, QuerySet

from apps.catalog.contracts import (
    CatalogQuery,
    CatalogResponse,
    DeliveryFacet,
    Facets,
    PriceFacet,
    SellerFacet,
    SubcategoryFacet,
)
from apps.catalog.models import Product
from apps.catalog.query import CatalogQueryParams
from apps.catalog.serializers import (
    PRODUCT_LIST_FIELDS,
    money,
    serialize_breadcrumbs,
    serialize_product,
)
from apps.catalog.tree import CategoryNode, CategoryTree

SORT_EXPRESSIONS: dict[str, tuple[str, ...]] = {
    'popular': ('-sales_count', '-rating', '-id'),
    'price_asc': ('price', '-id'),
    'price_desc': ('-price', '-id'),
    'rating': ('-rating', '-reviews_count', '-id'),
    'newest': ('-created_at', '-id'),
}


class CategoryNotFound(Exception):
    def __init__(self, slug: str) -> None:
        super().__init__(slug)
        self.slug = slug


def _subcategory_scope(
    params: CatalogQueryParams, tree: CategoryTree
) -> set[int] | None:
    """Id категорій, дозволених фільтром ``subcategory``; ``None`` — фільтр не задано."""
    if not params.subcategory:
        return None
    scope: set[int] = set()
    for slug in params.subcategory:
        node = tree.by_slug(slug)
        if node is not None:
            scope |= tree.subtree_ids(node)
    return scope


def _apply_filters(
    qs: QuerySet[Product],
    params: CatalogQueryParams,
    tree: CategoryTree,
    *,
    exclude: str | None = None,
) -> QuerySet[Product]:
    if exclude != 'subcategory':
        scope = _subcategory_scope(params, tree)
        if scope is not None:
            qs = qs.filter(category_id__in=scope) if scope else qs.none()

    if exclude != 'price':
        if params.price_min is not None:
            qs = qs.filter(price__gte=params.price_min)
        if params.price_max is not None:
            qs = qs.filter(price__lte=params.price_max)

    if exclude != 'sellers' and params.sellers:
        qs = qs.filter(seller__slug__in=params.sellers)

    if exclude != 'location' and params.location:
        qs = qs.filter(seller__location__slug__in=params.location)

    if exclude != 'delivery' and params.delivery:
        condition = Q()
        if 'delivery' in params.delivery:
            condition |= Q(has_delivery=True)
        if 'pickup' in params.delivery:
            condition |= Q(has_pickup=True)
        qs = qs.filter(condition)

    return qs


def _subcategory_facet(
    base: QuerySet[Product],
    params: CatalogQueryParams,
    tree: CategoryTree,
    node: CategoryNode | None,
) -> list[SubcategoryFacet]:
    buckets = tree.children_of(node)
    if not buckets:
        return []

    rows = (
        _apply_filters(base, params, tree, exclude='subcategory')
        .order_by()
        .values('category_id')
        .annotate(total=Count('id'))
    )
    per_category = {row['category_id']: row['total'] for row in rows}

    return [
        {
            'slug': bucket.slug,
            'name': bucket.name,
            'count': sum(
                per_category.get(category_id, 0)
                for category_id in tree.subtree_ids(bucket)
            ),
        }
        for bucket in buckets
    ]


def _seller_facet(
    base: QuerySet[Product], params: CatalogQueryParams, tree: CategoryTree
) -> list[SellerFacet]:
    rows = (
        _apply_filters(base, params, tree, exclude='sellers')
        .order_by()
        .values('seller__slug', 'seller__name')
        .annotate(total=Count('id'))
        .order_by('-total', 'seller__name')
    )
    return [
        {
            'slug': row['seller__slug'],
            'name': row['seller__name'],
            'count': row['total'],
        }
        for row in rows
    ]


def _delivery_facet(
    base: QuerySet[Product], params: CatalogQueryParams, tree: CategoryTree
) -> list[DeliveryFacet]:
    totals = (
        _apply_filters(base, params, tree, exclude='delivery')
        .order_by()
        .aggregate(
            delivery=Count('id', filter=Q(has_delivery=True)),
            pickup=Count('id', filter=Q(has_pickup=True)),
        )
    )
    return [
        {'value': 'delivery', 'count': totals['delivery']},
        {'value': 'pickup', 'count': totals['pickup']},
    ]


def _price_facet(
    base: QuerySet[Product], params: CatalogQueryParams, tree: CategoryTree
) -> PriceFacet:
    bounds = (
        _apply_filters(base, params, tree, exclude='price')
        .order_by()
        .aggregate(low=Min('price'), high=Max('price'))
    )
    return {'min': money(bounds['low']), 'max': money(bounds['high'])}


def _applied_query(params: CatalogQueryParams) -> CatalogQuery:
    return {
        'category': params.category,
        'subcategory': list(params.subcategory),
        'priceMin': money(params.price_min),
        'priceMax': money(params.price_max),
        'sellers': list(params.sellers),
        'location': list(params.location),
        'delivery': list(params.delivery),
        'sort': params.sort,
        'page': params.page,
        'limit': params.limit,
    }


def build_catalog_page(params: CatalogQueryParams) -> CatalogResponse:
    tree = CategoryTree.load()

    node: CategoryNode | None = None
    if params.category:
        node = tree.by_slug(params.category)
        if node is None:
            raise CategoryNotFound(params.category)

    base = Product.objects.filter(is_active=True)
    if node is not None:
        base = base.filter(category_id__in=tree.subtree_ids(node))

    filtered = _apply_filters(base, params, tree)
    total = filtered.count()
    total_pages = ceil(total / params.limit)

    page_qs = (
        filtered.select_related('seller', 'category')
        .only(*PRODUCT_LIST_FIELDS)
        .order_by(*SORT_EXPRESSIONS[params.sort])[
            params.offset : params.offset + params.limit
        ]
    )

    facets: Facets = {
        'subcategories': _subcategory_facet(base, params, tree, node),
        'price': _price_facet(base, params, tree),
        'sellers': _seller_facet(base, params, tree),
        'delivery': _delivery_facet(base, params, tree),
    }

    return {
        'items': [serialize_product(product) for product in page_qs],
        'page': params.page,
        'limit': params.limit,
        'total': total,
        'totalPages': total_pages,
        'category': (
            None
            if node is None
            else {'id': node.id, 'slug': node.slug, 'name': node.name}
        ),
        'breadcrumbs': serialize_breadcrumbs(
            [] if node is None else tree.ancestors(node)
        ),
        'facets': facets,
        'appliedQuery': _applied_query(params),
    }
