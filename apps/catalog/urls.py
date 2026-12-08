from django.urls import path

from apps.catalog.views import catalog

app_name = 'catalog'

urlpatterns = [
    path('catalog', catalog, name='catalog'),
]
