from django.contrib import admin

from apps.catalog.models import (
    Banner,
    Category,
    Location,
    Product,
    ProductImage,
    ProductSpec,
    Seller,
)


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = (
        'city_uk',
        'id',
        'region_uk',
        'popular_position',
        'is_default',
        'position',
    )
    list_filter = ('is_default',)
    search_fields = ('id', 'city_uk', 'city_en', 'region_uk', 'region_en')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name_uk', 'slug', 'parent', 'position', 'featured_position')
    list_filter = ('parent',)
    search_fields = ('slug', 'name_uk', 'name_en')


@admin.register(Seller)
class SellerAdmin(admin.ModelAdmin):
    list_display = ('name', 'id', 'location', 'verified', 'sold_count')
    list_filter = ('verified', 'location')
    search_fields = ('id', 'name')


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class ProductSpecInline(admin.TabularInline):
    model = ProductSpec
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'title_uk',
        'id',
        'category',
        'seller',
        'price',
        'availability',
        'in_catalog',
        'home_position',
    )
    list_filter = (
        'in_catalog',
        'availability',
        'badge',
        'has_delivery',
        'has_pickup',
        'category',
        'seller',
    )
    list_select_related = ('category', 'seller')
    search_fields = ('id', 'title_uk', 'title_en')
    autocomplete_fields = ('category', 'seller', 'location')
    inlines = (ProductImageInline, ProductSpecInline)


@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    list_display = ('title_uk', 'id', 'variant', 'position', 'is_active')
    list_filter = ('variant', 'is_active')
    search_fields = ('id', 'title_uk', 'title_en')
