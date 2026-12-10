"""
URL-маршруты приложения products.
"""

from django.urls import path

from . import views

app_name = "products"

urlpatterns = [
    # Страницы
    path("scanner/", views.scanner, name="scanner"),
    path("product/<str:barcode>/", views.product_detail, name="product_detail"),
    path("comparison/", views.comparison, name="comparison"),
    path("history/", views.history, name="history"),
    path("favorites/", views.favorites, name="favorites"),
    # Внутренние JSON-эндпоинты
    path("api/product/<str:barcode>/", views.api_product, name="api_product"),
    path(
        "api/product/<str:barcode>/alternatives/",
        views.api_alternatives,
        name="api_alternatives",
    ),
    path("api/compare/", views.api_compare, name="api_compare"),
    path("api/favorites/add/", views.api_favorites_add, name="api_favorites_add"),
    path("api/favorites/remove/", views.api_favorites_remove, name="api_favorites_remove"),
    path("api/history/add/", views.api_history_add, name="api_history_add"),
]
