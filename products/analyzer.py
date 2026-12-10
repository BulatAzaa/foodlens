"""
Модуль персонального анализа продуктов.

На основе нормализованных данных продукта и настроек пользователя
формируются понятные предупреждения и статусы.

Статусы:
- ok        — соответствует проверенному пользовательскому критерию;
- warning   — обнаружено несоответствие;
- check     — требуется дополнительная проверка;
- unknown   — недостаточно данных.
"""

from __future__ import annotations

import re
from typing import Optional

from accounts.models import ALLERGEN_LABELS

# --- Словари ингредиентов для вегетарианского / веганского анализа ---
# Open Food Facts возвращает теги ingredients_analysis_tags. Для них используем
# готовые результаты API, а словари — как вспомогательную эвристику по тексту.

ANIMAL_MEAT_WORDS = [
    "мясо", "говядина", "свинина", "курица", "куриц", "индейк", "баранина",
    "колбас", "ветчин", "бекон", "фарш", "птица", "meat", "beef", "pork",
    "chicken", "turkey", "lamb", "ham", "bacon", "sausage",
]

ANIMAL_FISH_WORDS = [
    "рыба", "рыбн", "лосос", "тунец", "сельд", "треск", "морепродукт",
    "креветк", "краб", "моллюск", "fish", "salmon", "tuna", "herring",
    "cod", "seafood", "shrimp", "crab", "anchov",
]

DAIRY_WORDS = [
    "молоко", "молочн", "сыр", "творог", "сливк", "масло сливочн", "кефир",
    "йогурт", "сметан", "milk", "cheese", "butter", "cream", "yogurt", "whey",
    "казеин", "casein", "лактоз",
]

EGG_WORDS = ["яйц", "яичн", "egg", "альбумин", "albumin", "меланж"]

HONEY_WORDS = ["мед", "мёд", "honey"]

# Ингредиенты, потенциально неприемлемые для халяль
HALAL_PORK_WORDS = [
    "свинин", "свин", "свиной", "сало", "шпик", "бекон", "ветчин", "окорок",
    "pork", "pig", "lard", "bacon", "ham", "gelatin", "желатин", "желатин",
]

HALAL_ALCOHOL_WORDS = [
    "алкоголь", "спирт", "вино", "пиво", "ром", "коньяк", "ликёр", "ликер",
    "бренди", "виски", "водка", "этанол", "alcohol", "ethanol", "wine", "beer",
    "rum", "brandy", "whisky", "vodka", "liqueur",
]

# Неоднозначные ингредиенты животного происхождения
HALAL_AMBIGUOUS_WORDS = [
    "желатин", "gelatin", "эмульгатор", "emulsifier", "моно- и диглицериды",
    "mono- and diglycerides", "monoglycerides", "lecithin", "лецитин",
    "glycerol", "глицерин", "сычуг", "rennet", "natural flavor", "натуральный ароматизатор",
]

# Слова-ловушки: короткие слова проверяем как целые слова во избежание ложных срабатываний.
_HALAL_STRICT_WORDS = {"ham", "pig", "rum", "lard"}


def _normalize_text(text: str) -> str:
    """Приводит текст состава к нижнему регистру для поиска."""
    return (text or "").lower()


def _contains_words(text: str, words: list[str]) -> list[str]:
    """
    Ищет в тексте указанные слова/фразы.

    Короткие потенциально ложные слова (ham, pig, rum, lard) проверяются
    как целые слова; остальные — как подстроки (учёт словоформ).
    """
    found = []
    lowered = _normalize_text(text)
    for word in words:
        if word in _HALAL_STRICT_WORDS:
            if re.search(rf"\b{re.escape(word)}\b", lowered):
                found.append(word)
        elif word in lowered:
            found.append(word)
    return found


def _status(title: str, level: str, message: str, *, detail: Optional[str] = None) -> dict:
    """Формирует объект статуса анализа."""
    return {"title": title, "level": level, "message": message, "detail": detail}


# ---------------------------------------------------------------------------
# Отдельные проверки
# ---------------------------------------------------------------------------

def analyze_sugar(nutrients: dict, preferences) -> Optional[dict]:
    """Контроль сахара относительно заданного пользователем порога."""
    if not getattr(preferences, "sugar_control", False):
        return None
    value = nutrients.get("sugars_100g")
    if value is None:
        return _status(
            "Сахар", "unknown",
            "Недостаточно данных для проверки содержания сахара.",
        )
    limit = preferences.max_sugar
    if limit is None:
        return _status(
            "Сахар", "check",
            "Контроль сахара включён, но допустимый порог не задан в настройках.",
        )
    if value > limit:
        return _status(
            "Сахар", "warning",
            "Содержание сахара превышает установленное вами ограничение.",
            detail=f"{value} г на 100 г/мл (порог: {limit} г).",
        )
    return _status(
        "Сахар", "ok",
        "Содержание сахара не превышает установленное вами ограничение.",
        detail=f"{value} г на 100 г/мл (порог: {limit} г).",
    )


def analyze_salt(nutrients: dict, preferences) -> Optional[dict]:
    """Контроль соли относительно заданного пользователем порога."""
    if not getattr(preferences, "salt_control", False):
        return None
    value = nutrients.get("salt_100g")
    if value is None:
        return _status(
            "Соль", "unknown",
            "Недостаточно данных для проверки содержания соли.",
        )
    limit = preferences.max_salt
    if limit is None:
        return _status(
            "Соль", "check",
            "Контроль соли включён, но допустимый порог не задан в настройках.",
        )
    if value > limit:
        return _status(
            "Соль", "warning",
            "Содержание соли превышает установленное вами ограничение.",
            detail=f"{value} г на 100 г/мл (порог: {limit} г).",
        )
    return _status(
        "Соль", "ok",
        "Содержание соли не превышает установленное вами ограничение.",
        detail=f"{value} г на 100 г/мл (порог: {limit} г).",
    )


def analyze_calories(nutrients: dict, preferences) -> Optional[dict]:
    """Контроль калорийности относительно заданного пользователем порога."""
    if not getattr(preferences, "calories_control", False):
        return None
    value = nutrients.get("energy_kcal_100g")
    if value is None:
        return _status(
            "Калорийность", "unknown",
            "Недостаточно данных для проверки калорийности.",
        )
    limit = preferences.max_calories
    if limit is None:
        return _status(
            "Калорийность", "check",
            "Контроль калорийности включён, но допустимый порог не задан в настройках.",
        )
    if value > limit:
        return _status(
            "Калорийность", "warning",
            "Калорийность превышает установленное вами ограничение.",
            detail=f"{value} ккал на 100 г/мл (порог: {limit} ккал).",
        )
    return _status(
        "Калорийность", "ok",
        "Калорийность не превышает установленное вами ограничение.",
        detail=f"{value} ккал на 100 г/мл (порог: {limit} ккал).",
    )


def analyze_allergens(normalized: dict, preferences) -> Optional[dict]:
    """
    Анализ выбранных пользователем аллергенов.

    Отдельно проверяются аллергены и возможные следы аллергенов.
    """
    tracked = getattr(preferences, "tracked_allergens", None) or []
    if not tracked:
        return None

    allergens = set(normalized.get("allergens_tags") or [])
    traces = set(normalized.get("traces_tags") or [])

    present = [code for code in tracked if code in allergens]
    trace_present = [code for code in tracked if code in traces]

    if not allergens and not traces:
        return _status(
            "Аллергены", "unknown",
            "Сведения об аллергенах отсутствуют. Проверьте состав на упаковке.",
        )

    if present:
        names = ", ".join(ALLERGEN_LABELS.get(code, code) for code in present)
        message = f"В продукте указан аллерген: {names}."
        if trace_present:
            trace_names = ", ".join(ALLERGEN_LABELS.get(code, code) for code in trace_present)
            message += f" Также возможны следы: {trace_names}."
        return _status("Аллергены", "warning", message)

    if trace_present:
        names = ", ".join(ALLERGEN_LABELS.get(code, code) for code in trace_present)
        return _status(
            "Аллергены", "warning",
            f"Продукт может содержать следы аллергенов: {names}.",
        )

    return _status(
        "Аллергены", "check",
        "Выбранные вами аллергены не указаны в данных о продукте. "
        "Это не гарантирует их отсутствие — проверьте состав на упаковке.",
    )


def analyze_vegetarian(normalized: dict, preferences) -> Optional[dict]:
    """Вегетарианский анализ на основе тегов анализа ингредиентов API."""
    if not getattr(preferences, "vegetarian", False):
        return None

    tags = set(normalized.get("ingredients_analysis_tags") or [])
    text = normalized.get("ingredients_text") or ""

    if "en:non-vegetarian" in tags:
        return _status(
            "Вегетарианство", "warning",
            "В составе обнаружены ингредиенты животного происхождения (не вегетарианский продукт).",
        )
    if "en:vegetarian" in tags:
        return _status(
            "Вегетарианство", "ok",
            "Продукт отмечен в базе как вегетарианский.",
        )

    # Эвристика по тексту состава
    meat = _contains_words(text, ANIMAL_MEAT_WORDS + ANIMAL_FISH_WORDS)
    if meat:
        return _status(
            "Вегетарианство", "warning",
            "В составе обнаружены ингредиенты животного происхождения.",
        )
    if not tags and not text:
        return _status(
            "Вегетарианство", "unknown",
            "Недостаточно данных для анализа вегетарианства.",
        )
    return _status(
        "Вегетарианство", "check",
        "Явных ингредиентов животного происхождения не обнаружено, "
        "но полный анализ невозможен. Проверьте состав.",
    )


def analyze_vegan(normalized: dict, preferences) -> Optional[dict]:
    """Веганский анализ на основе тегов анализа ингредиентов API."""
    if not getattr(preferences, "vegan", False):
        return None

    tags = set(normalized.get("ingredients_analysis_tags") or [])
    text = normalized.get("ingredients_text") or ""

    if "en:non-vegan" in tags:
        return _status(
            "Веганство", "warning",
            "В составе обнаружены ингредиенты животного происхождения (не веганский продукт).",
        )
    if "en:vegan" in tags:
        return _status(
            "Веганство", "ok",
            "Продукт отмечен в базе как веганский.",
        )

    animal = _contains_words(
        text, ANIMAL_MEAT_WORDS + ANIMAL_FISH_WORDS + DAIRY_WORDS + EGG_WORDS + HONEY_WORDS
    )
    if animal:
        return _status(
            "Веганство", "warning",
            "В составе обнаружены ингредиенты животного происхождения.",
        )
    if not tags and not text:
        return _status(
            "Веганство", "unknown",
            "Недостаточно данных для анализа веганства.",
        )
    return _status(
        "Веганство", "check",
        "Явных ингредиентов животного происхождения не обнаружено, "
        "но полный анализ невозможен. Проверьте состав.",
    )


def analyze_halal(normalized: dict, preferences) -> Optional[dict]:
    """
    Халяль-анализ состава и отметок сертификации.

    Не определяет происхождение пищевых добавок по E-кодам.
    """
    if not getattr(preferences, "halal", False):
        return None

    labels = set(normalized.get("labels_tags") or [])
    text = normalized.get("ingredients_text") or ""

    has_halal_label = "en:halal" in labels or any("halal" in lbl for lbl in labels)

    pork = _contains_words(text, HALAL_PORK_WORDS)
    alcohol = _contains_words(text, HALAL_ALCOHOL_WORDS)
    ambiguous = _contains_words(text, HALAL_AMBIGUOUS_WORDS)

    # Явно запрещённые ингредиенты
    if pork or alcohol:
        parts = []
        if pork:
            parts.append("свинину или свиной жир")
        if alcohol:
            parts.append("алкоголь")
        message = "Обнаружены потенциально неподходящие ингредиенты: " + ", ".join(parts) + "."
        if has_halal_label:
            message += " В базе также указана отметка Halal — требуется дополнительная проверка."
        return _status("Халяль", "warning", message)

    if ambiguous:
        return _status(
            "Халяль", "check",
            "Происхождение ингредиентов требует уточнения "
            "(возможны ингредиенты животного происхождения или желатин).",
        )

    if has_halal_label:
        return _status(
            "Халяль", "ok",
            "В базе указана отметка Halal.",
        )

    if not text and not labels:
        return _status(
            "Халяль", "unknown",
            "Недостаточно данных для оценки.",
        )

    return _status(
        "Халяль", "check",
        "Запрещённые ингредиенты не обнаружены, однако это не гарантирует халяльность. "
        "Проверьте официальную сертификацию и состав на упаковке.",
    )


# ---------------------------------------------------------------------------
# Главная функция анализа
# ---------------------------------------------------------------------------

def analyze_product(normalized: dict, preferences) -> list[dict]:
    """
    Выполняет полный персональный анализ продукта.

    Возвращает список статусов. Если настройки недоступны или отсутствуют,
    возвращает пустой список либо статус о недостатке данных.
    """
    if preferences is None:
        return []

    nutrients = normalized.get("nutrients") or {}
    results = []

    for check in (
        analyze_sugar(nutrients, preferences),
        analyze_salt(nutrients, preferences),
        analyze_calories(nutrients, preferences),
        analyze_allergens(normalized, preferences),
        analyze_vegetarian(normalized, preferences),
        analyze_vegan(normalized, preferences),
        analyze_halal(normalized, preferences),
    ):
        if check is not None:
            results.append(check)

    return results
