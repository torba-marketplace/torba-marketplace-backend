import pytest
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME

from apps.sellers import services
from apps.sellers.models import Shop

pytestmark = pytest.mark.django_db

URL = '/admin/sellers/shop/'


@pytest.fixture
def admin_client(client, moderator):
    client.force_login(moderator)
    return client


@pytest.fixture
def pending(owner, complete_fop):
    return services.submit_shop(services.create_shop(owner, **complete_fop), owner)


def test_pages_open(admin_client, pending):
    assert admin_client.get(URL).status_code == 200
    assert admin_client.get(f'{URL}?status__exact=pending_verification').status_code == 200
    assert admin_client.get(f'{URL}{pending.pk}/change/').status_code == 200


def test_approve_action(admin_client, pending, moderator):
    response = admin_client.post(URL, {'action': 'approve', ACTION_CHECKBOX_NAME: [pending.pk]})
    assert response.status_code == 302
    pending.refresh_from_db()
    assert pending.status == Shop.Status.ACTIVE
    assert pending.status_log.first().changed_by == moderator


def test_reject_uses_moderator_comment(admin_client, pending):
    pending.moderation_comment = 'IBAN belongs to another person'
    pending.save()
    response = admin_client.post(URL, {'action': 'reject', ACTION_CHECKBOX_NAME: [pending.pk]})
    assert response.status_code == 302
    pending.refresh_from_db()
    assert pending.status == Shop.Status.DRAFT
    assert pending.moderation_comment == 'IBAN belongs to another person'
    assert pending.status_log.first().comment == 'IBAN belongs to another person'


def test_block_without_comment_is_refused(admin_client, pending):
    response = admin_client.post(URL, {'action': 'block', ACTION_CHECKBOX_NAME: [pending.pk]},
                                 follow=True)
    assert 'write the reason' in response.content.decode()
    pending.refresh_from_db()
    assert pending.status == Shop.Status.PENDING


def test_moderator_comment_is_editable_in_form(admin_client, pending):
    page = admin_client.get(f'{URL}{pending.pk}/change/').content.decode()
    assert 'name="moderation_comment"' in page


def test_invalid_transition_shows_warning(admin_client, owner):
    draft = services.create_shop(owner, name='Draft', seller_type='fop')
    response = admin_client.post(URL, {'action': 'approve', ACTION_CHECKBOX_NAME: [draft.pk]},
                                 follow=True)
    assert 'Cannot approve' in response.content.decode()
    draft.refresh_from_db()
    assert draft.status == Shop.Status.DRAFT


def test_status_cannot_be_changed_in_the_form(admin_client, pending):
    page = admin_client.get(f'{URL}{pending.pk}/change/').content.decode()
    assert 'name="status"' not in page


def test_no_add_button(admin_client):
    assert admin_client.get(f'{URL}add/').status_code == 403
