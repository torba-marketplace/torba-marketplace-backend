from django.urls import path

from apps.sellers import views

app_name = 'sellers'

urlpatterns = [
    path('register', views.SellerRegisterView.as_view(), name='register'),
    path('shop', views.ShopView.as_view(), name='shop'),
    path('shop/me', views.MyShopView.as_view(), name='shop-me'),
    path('shop/submit', views.SubmitShopView.as_view(), name='shop-submit'),
]
