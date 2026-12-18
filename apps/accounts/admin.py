from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.core.exceptions import ValidationError

from apps.accounts.models import SocialAccount, User
from apps.accounts.phone import normalize_phone


class _ContactsMixin:
    def clean_phone(self) -> str | None:
        value = self.cleaned_data.get('phone')
        if not value:
            return None
        return normalize_phone(value)

    def clean(self) -> dict:
        cleaned = super().clean()
        if not cleaned.get('email') and not cleaned.get('phone'):
            raise ValidationError('Enter an email or a phone number.')
        return cleaned


class AdminUserCreationForm(_ContactsMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ('email', 'phone')

    phone = forms.CharField(required=False, max_length=32)


class AdminUserChangeForm(_ContactsMixin, UserChangeForm):
    class Meta:
        model = User
        fields = '__all__'

    phone = forms.CharField(required=False, max_length=32)


class SocialAccountInline(admin.TabularInline):
    model = SocialAccount
    extra = 0
    fields = ('provider', 'uid', 'email', 'created_at', 'last_login_at')
    readonly_fields = fields
    can_delete = True

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = [SocialAccountInline]

    def get_inlines(self, request, obj):
        # Social accounts appear by signing in, so there is nothing to show
        # (or fill in) on the "add user" page.
        return self.inlines if obj is not None else []
    form = AdminUserChangeForm
    add_form = AdminUserCreationForm

    list_display = ('__str__', 'email', 'phone', 'is_staff', 'is_active', 'date_joined')
    list_filter = ('is_staff', 'is_superuser', 'is_active')
    search_fields = ('email', 'phone', 'first_name', 'last_name')
    ordering = ('-date_joined',)
    readonly_fields = ('last_login', 'date_joined')

    fieldsets = (
        (None, {'fields': ('email', 'phone', 'password')}),
        ('Verification', {'fields': ('email_verified_at', 'phone_verified_at')}),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
        (
            'Permissions',
            {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')},
        ),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {'classes': ('wide',), 'fields': ('email', 'phone', 'password1', 'password2')}),
    )
