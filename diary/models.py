"""
Модели приложения diary.

DiaryEntry — запись в дневнике питания.
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class DiaryEntry(models.Model):
    """Запись о съеденном продукте в дневнике питания."""

    MEAL_TYPES = [
        ("breakfast", "Завтрак"),
        ("lunch", "Обед"),
        ("dinner", "Ужин"),
        ("snack", "Перекус"),
    ]

    UNITS = [
        ("g", "г"),
        ("ml", "мл"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="diary_entries",
        verbose_name="Пользователь",
    )
    product = models.ForeignKey(
        "products.ProductCache",
        on_delete=models.CASCADE,
        related_name="diary_entries",
        verbose_name="Продукт",
    )

    # Количество съеденного продукта. Храним положительное число.
    amount = models.FloatField(
        "Количество", validators=[MinValueValidator(0.0001)]
    )
    unit = models.CharField("Единица измерения", max_length=2, choices=UNITS, default="g")

    # Рассчитанные значения фактически потреблённой пищевой ценности (могут быть NULL,
    # если исходные данные отсутствуют — тогда итог считается неполным).
    calories = models.FloatField("Калории", null=True, blank=True)
    proteins = models.FloatField("Белки", null=True, blank=True)
    fat = models.FloatField("Жиры", null=True, blank=True)
    carbohydrates = models.FloatField("Углеводы", null=True, blank=True)
    sugars = models.FloatField("Сахар", null=True, blank=True)

    # Дата и время приёма пищи
    eaten_at = models.DateTimeField("Дата и время приёма пищи")
    meal_type = models.CharField(
        "Тип приёма пищи", max_length=10, choices=MEAL_TYPES, default="snack"
    )

    created_at = models.DateTimeField("Дата создания", auto_now_add=True)
    updated_at = models.DateTimeField("Дата обновления", auto_now=True)

    class Meta:
        verbose_name = "Запись дневника"
        verbose_name_plural = "Дневник питания"
        ordering = ["-eaten_at"]
        indexes = [
            models.Index(fields=["user", "eaten_at"]),
        ]

    def __str__(self):
        return f"{self.user} — {self.product} ({self.amount} {self.get_unit_display()})"

    def recalculate(self):
        """
        Пересчитывает пищевую ценность записи по формуле:
        итог = значение на 100 г/мл × количество / 100.
        Отсутствующие значения (None) остаются None — не превращаются в ноль.
        """
        norm = self.product.normalized or {}
        # Пищевая ценность хранится во вложенном словаре "nutrients"
        nutrients = norm.get("nutrients") or {}
        factor = self.amount / 100.0

        def calc(key):
            value = nutrients.get(key)
            if value is None:
                return None
            try:
                return round(float(value) * factor, 2)
            except (TypeError, ValueError):
                return None

        self.calories = calc("energy_kcal_100g")
        self.proteins = calc("proteins_100g")
        self.fat = calc("fat_100g")
        self.carbohydrates = calc("carbohydrates_100g")
        self.sugars = calc("sugars_100g")
