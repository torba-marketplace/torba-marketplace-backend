from django.contrib import admin

from apps.catalog.models import Category, Location, Product, Seller


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name', 'slug')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'parent', 'position')
    list_filter = ('parent',)
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name', 'slug')


@admin.register(Seller)
class SellerAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'location', 'rating', 'is_verified')
    list_filter = ('is_verified', 'location')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name', 'slug')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'category',
        'seller',
        'price',
        'in_stock',
        'is_active',
    )
    list_filter = (
        'is_active',
        'in_stock',
        'has_delivery',
        'has_pickup',
        'is_new',
        'is_trending',
        'is_torba_choice',
        'category',
        'seller',
    )
    list_select_related = ('category', 'seller')
    prepopulated_fields = {'slug': ('title',)}
    search_fields = ('title', 'slug')
    autocomplete_fields = ('category', 'seller')
