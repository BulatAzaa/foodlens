"""
URL-маршруты приложения diary.
"""

from django.urls import path

from . import views

app_name = "diary"

urlpatterns = [
    path("", views.diary_view, name="diary"),
    path("api/add/", views.api_diary_add, name="api_diary_add"),
    path("api/remove/", views.api_diary_remove, name="api_diary_remove"),
    path("api/update/", views.api_diary_update, name="api_diary_update"),
]
