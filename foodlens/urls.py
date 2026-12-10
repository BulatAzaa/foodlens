"""
Главная конфигурация URL проекта FoodLens.
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("", include("products.urls")),
    path("accounts/", include("accounts.urls")),
    path("diary/", include("diary.urls")),
]

# Пользовательские страницы ошибок
handler404 = "core.views.error_404"
handler500 = "core.views.error_500"
