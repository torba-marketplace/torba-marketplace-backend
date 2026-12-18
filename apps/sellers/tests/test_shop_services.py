import pytest
from django.contrib.auth import get_user_model

from apps.accounts.roles import get_user_roles
from apps.catalog.models import Seller as CatalogSeller
from apps.common.exceptions import ApiError
from apps.sellers import services
from apps.sellers.models import Shop, ShopStatusLog

from .conftest import VALID_EDRPOU, VALID_IBAN, VALID_RNOKPP

pytestmark = pytest.mark.django_db

User = get_user_model()
S = Shop.Status


def other_user(n=2):
    return User.objects.create_user(phone=f'+38050123456{n}', password='x')


def error_code(exc_info):
    return exc_info.value.error_code


# --- create ----------------------------------------------------------------

def test_create_minimal_draft(owner):
    shop = services.create_shop(owner, name='  Квіти   Оленки ', seller_type='fop')
    assert shop.status == S.DRAFT
    assert shop.name == 'Квіти Оленки'
    assert shop.slug == 'kvity-olenky'
    log = ShopStatusLog.objects.get()
    assert (log.from_status, log.to_status, log.changed_by) == ('', S.DRAFT, owner)


def test_owner_becomes_seller(owner):
    assert get_user_roles(owner) == ['buyer']
    services.create_shop(owner, name='Shop', seller_type='individual')
    owner.refresh_from_db()
    assert get_user_roles(User.objects.get(pk=owner.pk)) == ['buyer', 'seller']


def test_one_shop_per_user(owner):
    services.create_shop(owner, name='First', seller_type='fop')
    with pytest.raises(ApiError) as exc:
        services.create_shop(owner, name='Second', seller_type='fop')
    assert error_code(exc) == 'shop_exists'
    assert exc.value.status_code == 409


@pytest.mark.parametrize('taken', ['квіти оленки', 'КВІТИ ОЛЕНКИ', ' Квіти  Оленки '])
def test_name_is_unique_case_insensitively_in_cyrillic(owner, taken):
    services.create_shop(owner, name='Квіти Оленки', seller_type='fop')
    with pytest.raises(ApiError) as exc:
        services.create_shop(other_user(), name=taken, seller_type='fop')
    assert error_code(exc) == 'shop_name_taken'
    assert exc.value.status_code == 409


def test_slug_gets_a_number_when_taken(owner):
    services.create_shop(owner, name='Квіти', seller_type='fop')
    shop = services.create_shop(other_user(), name='Квіти!', seller_type='fop')
    assert shop.slug == 'kvity-2'


def test_slug_avoids_catalog_seller_ids(owner):
    CatalogSeller.objects.create(id='kvity', name='Demo seller')
    shop = services.create_shop(owner, name='Квіти', seller_type='fop')
    assert shop.slug == 'kvity-2'


@pytest.mark.parametrize(('seller_type', 'tax_id'), [
    ('tov', VALID_RNOKPP),   # ТОВ needs ЄДРПОУ
    ('fop', VALID_EDRPOU),   # ФОП needs РНОКПП
    ('fop', '1234567890'),   # bad checksum
])
def test_create_rejects_wrong_tax_id(owner, seller_type, tax_id):
    with pytest.raises(ApiError) as exc:
        services.create_shop(owner, name='Shop', seller_type=seller_type, tax_id=tax_id)
    assert error_code(exc) == 'validation_error'
    assert 'tax_id' in exc.value.extra['fields']


def test_create_rejects_bad_iban(owner):
    with pytest.raises(ApiError) as exc:
        services.create_shop(owner, name='Shop', seller_type='fop', iban='UA00')
    assert 'iban' in exc.value.extra['fields']


# --- submit ----------------------------------------------------------------

def test_submit_complete_fop(owner, complete_fop):
    shop = services.create_shop(owner, **complete_fop)
    shop = services.submit_shop(shop, owner)
    assert shop.status == S.PENDING
    assert shop.status_changed_at is not None


def test_submit_lists_missing_fields(owner):
    shop = services.create_shop(owner, name='Shop', seller_type='tov')
    with pytest.raises(ApiError) as exc:
        services.submit_shop(shop, owner)
    assert error_code(exc) == 'shop_incomplete'
    assert set(exc.value.extra['fields']) == {
        'contact_name', 'contact_phone', 'order_email', 'city', 'tax_id', 'legal_name'
    }
    shop.refresh_from_db()
    assert shop.status == S.DRAFT


def test_private_person_needs_no_legal_data(owner, complete_fop):
    data = {**complete_fop, 'seller_type': 'individual', 'tax_id': '', 'legal_name': ''}
    shop = services.create_shop(owner, **data)
    assert services.submit_shop(shop, owner).status == S.PENDING


def test_iban_is_not_required_to_submit(owner, complete_fop):
    shop = services.create_shop(owner, **complete_fop)
    assert shop.iban == ''
    assert services.submit_shop(shop, owner).status == S.PENDING


def test_submit_only_from_draft(owner, complete_fop):
    shop = services.submit_shop(services.create_shop(owner, **complete_fop), owner)
    with pytest.raises(ApiError) as exc:
        services.submit_shop(shop, owner)
    assert error_code(exc) == 'invalid_status'


def test_submit_clears_previous_rejection(owner, moderator, complete_fop):
    shop = services.submit_shop(services.create_shop(owner, **complete_fop), owner)
    shop = services.reject_shop(shop, moderator, 'Wrong legal name')
    assert shop.moderation_comment == 'Wrong legal name'
    shop = services.submit_shop(shop, owner)
    assert shop.moderation_comment == ''


# --- moderation ---------------------------------------------------------------

@pytest.fixture
def pending(owner, complete_fop):
    return services.submit_shop(services.create_shop(owner, **complete_fop), owner)


def test_approve(pending, moderator):
    shop = services.approve_shop(pending, moderator)
    assert shop.status == S.ACTIVE
    log = shop.status_log.first()
    assert (log.from_status, log.to_status, log.changed_by) == (S.PENDING, S.ACTIVE, moderator)


def test_reject_needs_reason(pending, moderator):
    with pytest.raises(ApiError) as exc:
        services.reject_shop(pending, moderator, '  ')
    assert error_code(exc) == 'reason_required'


def test_reject_returns_to_draft_with_comment(pending, moderator):
    shop = services.reject_shop(pending, moderator, 'Legal name does not match ЄДР')
    assert shop.status == S.DRAFT
    assert shop.moderation_comment == 'Legal name does not match ЄДР'
    assert shop.status_log.first().comment == 'Legal name does not match ЄДР'


@pytest.mark.parametrize('action', ['approve_shop', 'reject_shop'])
def test_approve_and_reject_only_pending(owner, moderator, action):
    shop = services.create_shop(owner, name='Shop', seller_type='fop')
    args = (shop, moderator) if action == 'approve_shop' else (shop, moderator, 'x')
    with pytest.raises(ApiError) as exc:
        getattr(services, action)(*args)
    assert error_code(exc) == 'invalid_status'


@pytest.mark.parametrize('start', ['draft', 'pending', 'active'])
def test_block_and_unblock_restore_previous_status(owner, moderator, complete_fop, start):
    shop = services.create_shop(owner, **complete_fop)
    if start in ('pending', 'active'):
        shop = services.submit_shop(shop, owner)
    if start == 'active':
        shop = services.approve_shop(shop, moderator)
    before = shop.status

    shop = services.block_shop(shop, moderator, 'Fraud reports')
    assert shop.status == S.BLOCKED
    assert shop.moderation_comment == 'Fraud reports'

    shop = services.unblock_shop(shop, moderator)
    assert shop.status == before
    assert shop.moderation_comment == ''
    assert shop.status_before_block == ''


def test_cannot_block_twice_or_unblock_unblocked(owner, moderator):
    shop = services.create_shop(owner, name='Shop', seller_type='fop')
    with pytest.raises(ApiError):
        services.unblock_shop(shop, moderator)
    shop = services.block_shop(shop, moderator, 'x')
    with pytest.raises(ApiError):
        services.block_shop(shop, moderator, 'again')


def test_blocked_shop_owner_is_still_seller(owner, moderator):
    shop = services.create_shop(owner, name='Shop', seller_type='fop')
    services.block_shop(shop, moderator, 'x')
    assert 'seller' in get_user_roles(User.objects.get(pk=owner.pk))


# --- editing rules ---------------------------------------------------------------

def test_draft_can_edit_everything(owner, city):
    shop = services.create_shop(owner, name='Shop', seller_type='fop')
    shop = services.update_shop(shop, {
        'seller_type': 'tov', 'tax_id': VALID_EDRPOU, 'legal_name': 'ТОВ "Шоп"',
        'contact_name': 'Іван', 'city': city, 'iban': VALID_IBAN,
    }, owner)
    assert (shop.seller_type, shop.tax_id, shop.city) == ('tov', VALID_EDRPOU, city)
    assert shop.status == S.DRAFT


def test_rename_draft_changes_slug(owner):
    shop = services.create_shop(owner, name='Квіти', seller_type='fop')
    shop = services.update_shop(shop, {'name': 'Ягоди'}, owner)
    assert (shop.name, shop.slug) == ('Ягоди', 'yahody')


def test_slug_is_fixed_once_in_catalog(owner):
    shop = services.create_shop(owner, name='Квіти', seller_type='fop')
    shop.catalog_seller = CatalogSeller.objects.create(id=shop.slug, name=shop.name)
    shop.save()
    shop = services.update_shop(shop, {'name': 'Ягоди'}, owner)
    assert (shop.name, shop.slug) == ('Ягоди', 'kvity')


def test_rename_to_own_name_in_other_case_is_fine(owner):
    shop = services.create_shop(owner, name='Квіти', seller_type='fop')
    shop = services.update_shop(shop, {'name': 'КВІТИ'}, owner)
    assert shop.name == 'КВІТИ'


def test_rename_to_taken_name(owner):
    services.create_shop(other_user(), name='Ягоди', seller_type='fop')
    shop = services.create_shop(owner, name='Квіти', seller_type='fop')
    with pytest.raises(ApiError) as exc:
        services.update_shop(shop, {'name': 'ягоди'}, owner)
    assert error_code(exc) == 'shop_name_taken'


def test_update_validates_tax_id_against_new_type(owner):
    shop = services.create_shop(owner, name='Shop', seller_type='fop', tax_id=VALID_RNOKPP)
    with pytest.raises(ApiError) as exc:
        services.update_shop(shop, {'seller_type': 'tov'}, owner)
    assert 'tax_id' in exc.value.extra['fields']


def test_pending_can_edit_contacts_not_legal_data(pending, owner):
    shop = services.update_shop(pending, {'contact_name': 'Нова Особа', 'iban': VALID_IBAN}, owner)
    assert shop.contact_name == 'Нова Особа'
    assert shop.status == S.PENDING
    with pytest.raises(ApiError) as exc:
        services.update_shop(shop, {'legal_name': 'Інша назва'}, owner)
    assert error_code(exc) == 'shop_under_review'
    assert set(exc.value.extra['fields']) == {'legal_name'}


def test_pending_unchanged_legal_value_is_not_an_edit(pending, owner):
    shop = services.update_shop(pending, {'tax_id': pending.tax_id, 'contact_name': 'X'}, owner)
    assert shop.status == S.PENDING


def test_active_contact_change_keeps_status(pending, owner, moderator):
    shop = services.approve_shop(pending, moderator)
    shop = services.update_shop(shop, {'contact_phone': '+380631234567', 'iban': VALID_IBAN}, owner)
    assert shop.status == S.ACTIVE


def test_active_legal_change_sends_back_to_review(pending, owner, moderator):
    shop = services.approve_shop(pending, moderator)
    shop = services.update_shop(shop, {'legal_name': 'ФОП Коваленко О. П.'}, owner)
    assert shop.status == S.PENDING
    assert shop.legal_name == 'ФОП Коваленко О. П.'
    log = shop.status_log.first()
    assert (log.from_status, log.to_status) == (S.ACTIVE, S.PENDING)
    assert log.comment == services.RECHECK_COMMENT


def test_blocked_cannot_edit(owner, moderator):
    shop = services.block_shop(services.create_shop(owner, name='Shop', seller_type='fop'),
                               moderator, 'x')
    with pytest.raises(ApiError) as exc:
        services.update_shop(shop, {'contact_name': 'X'}, owner)
    assert error_code(exc) == 'shop_blocked'
    assert exc.value.status_code == 403


def test_status_is_not_editable(owner):
    shop = services.create_shop(owner, name='Shop', seller_type='fop')
    with pytest.raises(ValueError):
        services.update_shop(shop, {'status': 'active'}, owner)
    with pytest.raises(ValueError):
        services.create_shop(other_user(), name='X', seller_type='fop', status='active')


def test_catalog_reset_keeps_shops(owner, complete_fop):
    from django.core.management import call_command

    shop = services.create_shop(owner, **complete_fop)
    call_command('seed_catalog', '--reset', verbosity=0)
    shop.refresh_from_db()
    assert shop.city is None
    assert 'city' in services.missing_for_submit(shop)
