"""
URL-маршруты приложения core.
"""

from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.index, name="index"),
    path("api/history/remove/", views.api_history_remove, name="api_history_remove"),
]
