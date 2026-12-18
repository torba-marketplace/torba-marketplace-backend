import pytest
from django.utils import timezone

from apps.catalog.models import Category, Product
from apps.catalog.models import Seller as CatalogSeller
from apps.sellers import services
from apps.sellers.catalog_sync import ensure_catalog_seller
from apps.sellers.models import Shop

pytestmark = pytest.mark.django_db
S = Shop.Status


@pytest.fixture
def pending(owner, complete_fop):
    return services.submit_shop(services.create_shop(owner, **complete_fop), owner)


@pytest.fixture
def active(pending, moderator):
    return services.approve_shop(pending, moderator)


def add_product(seller, product_id, in_catalog=True):
    category, _ = Category.objects.get_or_create(slug='flowers', defaults={
        'name_uk': 'Квіти', 'name_en': 'Flowers'})
    return Product.objects.create(
        id=product_id, title_uk=product_id, title_en=product_id, category=category,
        seller=seller, price=100, in_catalog=in_catalog, created_at=timezone.now(),
    )


def catalog_row(shop):
    shop.refresh_from_db()
    return CatalogSeller.objects.get(id=shop.catalog_seller_id)


def test_draft_and_pending_are_not_in_catalog(owner, complete_fop):
    shop = services.create_shop(owner, **complete_fop)
    services.submit_shop(shop, owner)
    shop.refresh_from_db()
    assert shop.catalog_seller is None
    assert not CatalogSeller.objects.exists()


def test_approve_creates_verified_catalog_seller(active, city):
    seller = catalog_row(active)
    assert seller.id == active.slug == 'kvity-olenky'
    assert seller.name == 'Квіти Оленки'
    assert seller.location == city
    assert seller.verified is True
    assert seller.joined_year == active.created_at.year


def test_rename_and_city_change_sync(active, owner):
    from apps.catalog.models import Location

    lviv = Location.objects.create(id='lviv', city_uk='Львів', city_en='Lviv',
                                   region_uk='Львівська область', region_en='Lviv region')
    services.update_shop(active, {'name': 'Ягоди', 'city': lviv}, owner)
    seller = catalog_row(active)
    assert (seller.name, seller.location_id, seller.id) == ('Ягоди', 'lviv', 'kvity-olenky')


def test_legal_change_drops_badge_keeps_products(active, owner):
    product = add_product(catalog_row(active), 'rose')
    services.update_shop(active, {'legal_name': 'ФОП Коваленко О. П.'}, owner)
    assert catalog_row(active).verified is False
    product.refresh_from_db()
    assert product.in_catalog is True


def test_reapproval_restores_badge(active, owner, moderator):
    shop = services.update_shop(active, {'legal_name': 'Нова назва'}, owner)
    services.approve_shop(shop, moderator)
    assert catalog_row(active).verified is True
    assert CatalogSeller.objects.count() == 1


def test_block_hides_only_visible_products_and_unblock_restores_them(active, moderator):
    seller = catalog_row(active)
    add_product(seller, 'rose')
    add_product(seller, 'tulip')
    add_product(seller, 'hidden-by-hand', in_catalog=False)

    shop = services.block_shop(active, moderator, 'Fraud')
    assert catalog_row(shop).verified is False
    assert set(Product.objects.filter(in_catalog=True).values_list('id', flat=True)) == set()
    assert sorted(shop.products_hidden_by_block) == ['rose', 'tulip']

    shop = services.unblock_shop(shop, moderator)
    visible = set(Product.objects.filter(in_catalog=True).values_list('id', flat=True))
    assert visible == {'rose', 'tulip'}  # the hand-hidden one stays hidden
    assert catalog_row(shop).verified is True
    assert shop.products_hidden_by_block == []


def test_block_of_never_published_shop_touches_nothing(owner, moderator):
    shop = services.create_shop(owner, name='Shop', seller_type='fop')
    services.block_shop(shop, moderator, 'Spam')
    services.unblock_shop(shop, moderator)
    assert not CatalogSeller.objects.exists()


def test_other_sellers_are_untouched(active, moderator):
    demo = CatalogSeller.objects.create(id='demo', name='Demo', verified=True)
    add_product(demo, 'demo-product')
    services.block_shop(active, moderator, 'x')
    demo.refresh_from_db()
    assert demo.verified is True
    assert Product.objects.get(id='demo-product').in_catalog is True


def test_ensure_avoids_a_catalog_id_taken_after_creation(owner, complete_fop):
    shop = services.create_shop(owner, **complete_fop)
    CatalogSeller.objects.create(id=shop.slug, name='Seeded later')
    seller = ensure_catalog_seller(shop)
    assert seller.id == 'kvity-olenky-2'
    shop.refresh_from_db()
    assert shop.slug == 'kvity-olenky-2'
    assert CatalogSeller.objects.get(id='kvity-olenky').name == 'Seeded later'


def test_ensure_is_idempotent(active):
    assert ensure_catalog_seller(active).id == ensure_catalog_seller(active).id
    assert CatalogSeller.objects.count() == 1
