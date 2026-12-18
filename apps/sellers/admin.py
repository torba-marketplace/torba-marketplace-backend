from __future__ import annotations

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from apps.common.exceptions import ApiError
from apps.sellers import services
from apps.sellers.models import Shop, ShopStatusLog


class ShopStatusLogInline(admin.TabularInline):
    model = ShopStatusLog
    extra = 0
    can_delete = False
    fields = ('created_at', 'from_status', 'to_status', 'changed_by', 'comment')
    readonly_fields = fields
    verbose_name_plural = 'status history'

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'seller_type', 'status', 'city', 'status_changed_at',
                    'created_at')
    list_filter = ('status', 'seller_type')
    search_fields = ('name', 'slug', 'legal_name', 'tax_id', 'owner__email', 'owner__phone',
                     'contact_phone', 'order_email')
    list_select_related = ('owner', 'city')
    autocomplete_fields = ('owner',)
    inlines = [ShopStatusLogInline]
    actions = ['approve', 'reject', 'block', 'unblock']

    # Status changes only through the actions, so every change is logged
    # and checked; the slug is fixed once the shop is in the catalog.
    # To reject or block: write the reason in "moderator comment", save,
    # then run the action from the list.
    readonly_fields = ('slug', 'status', 'status_changed_at',
                       'catalog_seller', 'created_at', 'updated_at')
    fieldsets = (
        ('Moderation', {'fields': ('status', 'moderation_comment', 'status_changed_at')}),
        ('Shop', {'fields': ('owner', 'name', 'slug', 'seller_type', 'city')}),
        ('Contacts', {'fields': ('contact_name', 'contact_phone', 'order_email')}),
        ('Legal data', {'fields': ('tax_id', 'legal_name', 'iban')}),
        ('Catalog', {'fields': ('catalog_seller', 'created_at', 'updated_at')}),
    )

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False  # shops are created by sellers through the API

    def _run(self, request: HttpRequest, queryset: QuerySet, action, **kwargs) -> None:
        done, failed = 0, []
        for shop in queryset:
            try:
                action(shop, request.user, **kwargs)
                done += 1
            except ApiError as exc:
                failed.append(f'{shop.name}: {exc.detail}')
        if done:
            self.message_user(request, f'Done for {done} shop(s).', messages.SUCCESS)
        for message in failed:
            self.message_user(request, message, messages.WARNING)

    @admin.action(description='Approve (pending → active)')
    def approve(self, request: HttpRequest, queryset: QuerySet) -> None:
        self._run(request, queryset, services.approve_shop)

    def _run_with_comment(self, request: HttpRequest, queryset: QuerySet, action) -> None:
        """The reason is the shop's "moderator comment", filled in beforehand."""
        done, failed = 0, []
        for shop in queryset:
            try:
                action(shop, request.user, reason=shop.moderation_comment)
                done += 1
            except ApiError as exc:
                if exc.error_code == 'reason_required':
                    failed.append(f'{shop.name}: write the reason in "moderator comment" '
                                  'and save the shop first.')
                else:
                    failed.append(f'{shop.name}: {exc.detail}')
        if done:
            self.message_user(request, f'Done for {done} shop(s).', messages.SUCCESS)
        for message in failed:
            self.message_user(request, message, messages.WARNING)

    @admin.action(description='Reject (pending → draft), reason = moderator comment')
    def reject(self, request: HttpRequest, queryset: QuerySet) -> None:
        self._run_with_comment(request, queryset, services.reject_shop)

    @admin.action(description='Block, reason = moderator comment')
    def block(self, request: HttpRequest, queryset: QuerySet) -> None:
        self._run_with_comment(request, queryset, services.block_shop)

    @admin.action(description='Unblock (back to the previous status)')
    def unblock(self, request: HttpRequest, queryset: QuerySet) -> None:
        self._run(request, queryset, services.unblock_shop)
