"""
Регистрация моделей приложения diary в административной панели.
"""

from django.contrib import admin

from .models import DiaryEntry


@admin.register(DiaryEntry)
class DiaryEntryAdmin(admin.ModelAdmin):
    list_display = (
        "user", "product", "amount", "unit", "meal_type", "calories", "eaten_at",
    )
    list_filter = ("meal_type", "unit", "eaten_at")
    search_fields = ("user__username", "product__name", "product__barcode")
    autocomplete_fields = ("user", "product")
    date_hierarchy = "eaten_at"
