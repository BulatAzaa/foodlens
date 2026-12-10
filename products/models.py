"""
Модели приложения products.

ProductCache — кэш данных, полученных из Open Food Facts.
FavoriteProduct — избранные продукты пользователя.
ScanHistory — история сканирований.
"""

from django.conf import settings
from django.db import models


class ProductCache(models.Model):
    """Кэш нормализованных данных о продукте из Open Food Facts."""

    barcode = models.CharField("Штрихкод", max_length=20, unique=True, db_index=True)
    name = models.CharField("Название", max_length=255, blank=True)
    brand = models.CharField("Производитель", max_length=255, blank=True)
    image_url = models.URLField("Фотография", max_length=500, blank=True)
    # Нормализованные данные продукта (поля, подготовленные адаптером сервиса)
    normalized = models.JSONField("Нормализованные данные", default=dict)
    # Исходный ответ API сохраняем целиком для прозрачности и повторной обработки
    raw = models.JSONField("Исходный ответ API", default=dict)
    found = models.BooleanField("Найден в базе", default=True)
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)
    updated_at = models.DateTimeField("Дата обновления", auto_now=True)

    class Meta:
        verbose_name = "Продукт (кэш)"
        verbose_name_plural = "Продукты (кэш)"
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.name or 'Без названия'} ({self.barcode})"

    def is_fresh(self, ttl_hours):
        """Проверяет, актуален ли кэш (не старше ttl_hours часов)."""
        from django.utils import timezone
        from datetime import timedelta

        return self.updated_at >= timezone.now() - timedelta(hours=ttl_hours)


class ScanHistory(models.Model):
    """История сканирований продукта пользователем."""

    SCAN_METHODS = [
        ("camera", "Камера"),
        ("photo", "Фотография"),
        ("manual", "Ручной ввод"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="scan_history",
        verbose_name="Пользователь",
    )
    product = models.ForeignKey(
        ProductCache,
        on_delete=models.CASCADE,
        related_name="scans",
        verbose_name="Продукт",
    )
    scanned_at = models.DateTimeField("Дата и время сканирования", auto_now_add=True)
    method = models.CharField(
        "Способ получения штрихкода", max_length=10, choices=SCAN_METHODS, default="manual"
    )

    class Meta:
        verbose_name = "Сканирование"
        verbose_name_plural = "История сканирований"
        ordering = ["-scanned_at"]
        indexes = [
            models.Index(fields=["user", "-scanned_at"]),
        ]

    def __str__(self):
        return f"{self.user} — {self.product} ({self.scanned_at:%d.%m.%Y %H:%M})"


class FavoriteProduct(models.Model):
    """Избранный продукт пользователя."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorites",
        verbose_name="Пользователь",
    )
    product = models.ForeignKey(
        ProductCache,
        on_delete=models.CASCADE,
        related_name="favorited_by",
        verbose_name="Продукт",
    )
    added_at = models.DateTimeField("Дата добавления", auto_now_add=True)

    class Meta:
        verbose_name = "Избранный продукт"
        verbose_name_plural = "Избранные продукты"
        ordering = ["-added_at"]
        # Один продукт не может быть добавлен в избранное дважды одним пользователем
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"], name="unique_user_favorite"
            )
        ]

    def __str__(self):
        return f"{self.user} ♥ {self.product}"
