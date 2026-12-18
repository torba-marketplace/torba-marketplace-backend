import pytest
from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError, transaction

pytestmark = pytest.mark.django_db

User = get_user_model()


def test_custom_user_model_is_active():
    assert User._meta.label == 'accounts.User'


def test_create_user_with_email_only():
    user = User.objects.create_user(email='Buyer@Example.COM', password='s3cret-pass')
    assert user.email == 'buyer@example.com'
    assert user.phone is None
    assert user.check_password('s3cret-pass')


def test_create_user_with_phone_only_normalizes_it():
    user = User.objects.create_user(phone='050 123 45 67', password='s3cret-pass')
    assert user.phone == '+380501234567'
    assert user.email is None


def test_user_needs_email_or_phone():
    with pytest.raises(ValueError):
        User.objects.create_user(password='s3cret-pass')


def test_db_rejects_user_without_contacts():
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create(email=None, phone=None)


def test_email_is_unique_case_insensitively():
    User.objects.create_user(email='a@example.com', password='x')
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(email='A@EXAMPLE.com', password='x')


def test_phone_is_unique():
    User.objects.create_user(phone='+380501234567', password='x')
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(phone='0501234567', password='x')


def test_several_users_without_email_or_without_phone():
    User.objects.create_user(phone='+380501234567', password='x')
    User.objects.create_user(phone='+380671234567', password='x')
    User.objects.create_user(email='a@example.com', password='x')
    User.objects.create_user(email='b@example.com', password='x')
    assert User.objects.count() == 4


def test_password_is_hashed_with_argon2():
    user = User.objects.create_user(email='a@example.com', password='s3cret-pass')
    assert user.password.startswith('argon2')


def test_user_without_password_cannot_log_in():
    user = User.objects.create_user(email='google@example.com')
    assert not user.has_usable_password()


def test_create_superuser():
    admin = User.objects.create_superuser(email='admin@example.com', password='x')
    assert admin.is_staff and admin.is_superuser


@pytest.mark.parametrize('login', ['A@Example.com', '+380501234567', '0501234567'])
def test_authenticate_by_email_or_phone(login):
    user = User.objects.create_user(
        email='a@example.com', phone='+380501234567', password='s3cret-pass'
    )
    assert authenticate(username=login, password='s3cret-pass') == user


@pytest.mark.parametrize(
    ('login', 'password'),
    [
        ('a@example.com', 'wrong'),
        ('nobody@example.com', 's3cret-pass'),
        ('0679999999', 's3cret-pass'),
        ('not-a-login', 's3cret-pass'),
    ],
)
def test_authenticate_fails(login, password):
    User.objects.create_user(email='a@example.com', password='s3cret-pass')
    assert authenticate(username=login, password=password) is None


def test_inactive_user_cannot_authenticate():
    User.objects.create_user(email='a@example.com', password='s3cret-pass', is_active=False)
    assert authenticate(username='a@example.com', password='s3cret-pass') is None


def test_admin_user_pages_open(client):
    admin = User.objects.create_superuser(email='admin@example.com', password='x')
    client.force_login(admin)
    assert client.get('/admin/accounts/user/').status_code == 200
    assert client.get('/admin/accounts/user/add/').status_code == 200
    assert client.get(f'/admin/accounts/user/{admin.pk}/change/').status_code == 200


def test_admin_creates_user_with_phone_only(client):
    admin = User.objects.create_superuser(email='admin@example.com', password='x')
    client.force_login(admin)
    response = client.post(
        '/admin/accounts/user/add/',
        {
            'email': '',
            'phone': '050 123 45 67',
            'password1': 'Very-long-pass-123',
            'password2': 'Very-long-pass-123',
            'usable_password': 'true',
        },
    )
    assert response.status_code == 302, response.context['adminform'].form.errors
    assert User.objects.filter(phone='+380501234567', email=None).exists()
