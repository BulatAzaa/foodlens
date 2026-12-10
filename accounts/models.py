"""
Модели приложения accounts.

UserPreferences — персональные настройки питания и анализа.
"""

from django.conf import settings
from django.db import models


# Список поддерживаемых аллергенов: (код тега, русское название)
ALLERGENS = [
    ("en:milk", "Молоко"),
    ("en:eggs", "Яйца"),
    ("en:gluten", "Глютен"),
    ("en:peanuts", "Арахис"),
    ("en:nuts", "Орехи"),
    ("en:soybeans", "Соя"),
    ("en:fish", "Рыба"),
    ("en:molluscs", "Моллюски"),
    ("en:crustaceans", "Ракообразные"),
    ("en:mustard", "Горчица"),
    ("en:sesame-seeds", "Кунжут"),
    ("en:celery", "Сельдерей"),
    ("en:lupin", "Люпин"),
    ("en:sulphur-dioxide-and-sulphites", "Сульфиты"),
]

ALLERGEN_CODES = {code for code, _ in ALLERGENS}
ALLERGEN_LABELS = dict(ALLERGENS)


class UserPreferences(models.Model):
    """Персональные настройки пользователя (питание, анализ, тема)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preferences",
        verbose_name="Пользователь",
    )

    # Контроль сахара
    sugar_control = models.BooleanField("Контроль сахара", default=False)
    max_sugar = models.FloatField("Максимум сахара на 100 г/мл", null=True, blank=True)

    # Контроль соли
    salt_control = models.BooleanField("Контроль соли", default=False)
    max_salt = models.FloatField("Максимум соли на 100 г/мл", null=True, blank=True)

    # Контроль калорийности
    calories_control = models.BooleanField("Контроль калорийности", default=False)
    max_calories = models.FloatField("Максимум калорий на 100 г/мл", null=True, blank=True)

    # Режимы анализа состава
    vegetarian = models.BooleanField("Вегетарианский режим", default=False)
    vegan = models.BooleanField("Веганский режим", default=False)
    halal = models.BooleanField("Халяль-режим", default=False)

    # Отслеживаемые аллергены (список кодов тегов)
    tracked_allergens = models.JSONField("Отслеживаемые аллергены", default=list, blank=True)

    # Суточная цель калорийности
    daily_calorie_goal = models.FloatField("Суточная цель калорийности", null=True, blank=True)

    # Тема интерфейса: светлая или тёмная
    THEME_CHOICES = [("light", "Светлая"), ("dark", "Тёмная")]
    theme = models.CharField("Тема", max_length=5, choices=THEME_CHOICES, default="light")

    updated_at = models.DateTimeField("Дата обновления", auto_now=True)

    class Meta:
        verbose_name = "Настройки пользователя"
        verbose_name_plural = "Настройки пользователей"

    def __str__(self):
        return f"Настройки {self.user}"

    def tracked_allergen_labels(self):
        """Возвращает русские названия выбранных аллергенов."""
        return [ALLERGEN_LABELS.get(code, code) for code in (self.tracked_allergens or [])]
