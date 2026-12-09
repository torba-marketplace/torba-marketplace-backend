from django.urls import path

from apps.catalog.api import catalog, home, products

app_name = 'catalog'

urlpatterns = [
    path('home', home.home_feed, name='home'),
    path('categories', home.categories, name='categories'),
    path('locations', home.locations, name='locations'),
    path('catalog/products', catalog.catalog_products, name='catalog-products'),
    path('catalog/filters', catalog.catalog_filters, name='catalog-filters'),
    path('products/cards', products.product_cards, name='product-cards'),
    path('products/<slug:product_id>', products.product_detail, name='product-detail'),
]
