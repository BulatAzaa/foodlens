"""
Регистрация моделей приложения accounts в административной панели.
"""

from django.contrib import admin

from .models import UserPreferences


@admin.register(UserPreferences)
class UserPreferencesAdmin(admin.ModelAdmin):
    list_display = (
        "user", "sugar_control", "salt_control", "calories_control",
        "vegetarian", "vegan", "halal", "theme", "updated_at",
    )
    list_filter = ("sugar_control", "salt_control", "calories_control", "vegetarian", "vegan", "halal", "theme")
    search_fields = ("user__username", "user__email")
    autocomplete_fields = ("user",)
