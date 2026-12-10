"""
Регистрация моделей приложения products в административной панели.
"""

from django.contrib import admin

from .models import FavoriteProduct, ProductCache, ScanHistory


@admin.register(ProductCache)
class ProductCacheAdmin(admin.ModelAdmin):
    list_display = ("barcode", "name", "brand", "found", "updated_at")
    list_filter = ("found", "updated_at")
    search_fields = ("barcode", "name", "brand")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-updated_at",)


@admin.register(ScanHistory)
class ScanHistoryAdmin(admin.ModelAdmin):
    list_display = ("user", "product", "method", "scanned_at")
    list_filter = ("method", "scanned_at")
    search_fields = ("user__username", "product__name", "product__barcode")
    autocomplete_fields = ("user", "product")
    date_hierarchy = "scanned_at"


@admin.register(FavoriteProduct)
class FavoriteProductAdmin(admin.ModelAdmin):
    list_display = ("user", "product", "added_at")
    search_fields = ("user__username", "product__name", "product__barcode")
    autocomplete_fields = ("user", "product")
    date_hierarchy = "added_at"
