"""
Представления приложения products: страницы и внутренние JSON-эндпоинты.

Страницы:
- scanner/       — сканер штрихкодов;
- product/<code>/ — карточка продукта;
- comparison/    — сравнение продуктов;
- history/       — история сканирований;
- favorites/     — избранное.

Внутренние эндпоинты (Fetch API):
- GET  /api/product/<barcode>/
- GET  /api/product/<barcode>/alternatives/
- POST /api/compare/
- POST /api/favorites/add/ | /api/favorites/remove/
- POST /api/history/add/
"""

from __future__ import annotations

import json
import logging

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from accounts.models import UserPreferences
from . import analyzer, services
from .additives import describe_additive
from .models import FavoriteProduct, ProductCache, ScanHistory
from .validators import BarcodeError, validate_barcode

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------

def _json_ok(data=None, status: int = 200):
    """Успешный JSON-ответ единого формата."""
    return JsonResponse({"ok": True, "data": data or {}}, status=status)


def _json_error(message: str, *, code: str = "error", status: int = 400):
    """Ошибочный JSON-ответ единого формата."""
    return JsonResponse({"ok": False, "error": {"code": code, "message": message}}, status=status)


def _get_preferences(user):
    """Возвращает настройки пользователя или None для анонимных."""
    if not user.is_authenticated:
        return None
    prefs, _ = UserPreferences.objects.get_or_create(user=user)
    return prefs


def _nutrients_with_display(normalized: dict) -> dict:
    """Готовит пищевую ценность для шаблона: значения + форматирование."""
    nutrients = normalized.get("nutrients") or {}
    fields = [
        ("energy_kcal_100g", "Калорийность", "ккал"),
        ("proteins_100g", "Белки", "г"),
        ("fat_100g", "Жиры", "г"),
        ("saturated_fat_100g", "Насыщенные жиры", "г"),
        ("carbohydrates_100g", "Углеводы", "г"),
        ("sugars_100g", "Сахар", "г"),
        ("salt_100g", "Соль", "г"),
        ("fiber_100g", "Клетчатка", "г"),
    ]
    result = []
    for key, label, unit in fields:
        value = nutrients.get(key)
        result.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "value": value,
                "display": "Нет данных" if value is None else f"{value:g} {unit}",
            }
        )
    return result


def _product_payload(product: ProductCache, *, preferences=None, user=None) -> dict:
    """Формирует полный JSON-набор данных о продукте для клиента."""
    normalized = product.normalized or {}
    nutrients = normalized.get("nutrients") or {}

    additives = [describe_additive(code) for code in (normalized.get("additives_tags") or [])]

    analysis = analyzer.analyze_product(normalized, preferences) if preferences else []

    is_favorite = False
    if user is not None and user.is_authenticated:
        is_favorite = FavoriteProduct.objects.filter(user=user, product=product).exists()

    return {
        "is_favorite": is_favorite,
        "barcode": product.barcode,
        "found": product.found,
        "name": normalized.get("name") or product.name or "",
        "name_original": normalized.get("name_original") or "",
        "brand": normalized.get("brand") or "",
        "image_url": normalized.get("image_url") or "",
        "quantity": normalized.get("quantity") or "",
        "ingredients_text": normalized.get("ingredients_text") or "",
        "nutriscore_grade": normalized.get("nutriscore_grade"),
        "nova_group": normalized.get("nova_group"),
        "basis_unit": normalized.get("basis_unit"),
        "categories": normalized.get("categories") or [],
        "labels_tags": normalized.get("labels_tags") or [],
        "allergens_tags": normalized.get("allergens_tags") or [],
        "traces_tags": normalized.get("traces_tags") or [],
        "ingredients_analysis_tags": normalized.get("ingredients_analysis_tags") or [],
        "additives": additives,
        "nutrients": nutrients,
        "analysis": analysis,
        "updated_at": product.updated_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Страницы
# ---------------------------------------------------------------------------

def scanner(request):
    """Страница сканера штрихкодов (камера, фотография, ручной ввод)."""
    return render(request, "scanner.html", {"active": "scanner"})


def product_detail(request, barcode: str):
    """Карточка продукта. Данные загружаются через внутренний API из JS."""
    return render(
        request,
        "product.html",
        {"barcode": barcode, "active": "scanner"},
    )


def comparison(request):
    """Страница сравнения продуктов."""
    return render(request, "comparison.html", {"active": "comparison"})


@login_required
def history(request):
    """История сканирований авторизованного пользователя."""
    return render(request, "history.html", {"active": "history"})


@login_required
def favorites(request):
    """Избранные продукты авторизованного пользователя."""
    return render(request, "favorites.html", {"active": "favorites"})


# ---------------------------------------------------------------------------
# API: продукт
# ---------------------------------------------------------------------------

@require_GET
def api_product(request, barcode: str):
    """
    GET /api/product/<barcode>/

    Валидирует штрихкод, получает продукт (из кэша или API) и возвращает
    нормализованные данные вместе с персональным анализом.
    """
    try:
        clean = validate_barcode(barcode)
    except BarcodeError as exc:
        return _json_error(exc.message, code=exc.code, status=400)

    try:
        product, from_cache = services.get_product(clean)
    except services.ProductNotFound:
        return _json_error(
            "Продукт с таким штрихкодом не найден в базе Open Food Facts.",
            code="not_found",
            status=404,
        )
    except services.RateLimited as exc:
        return _json_error(exc.message, code="rate_limited", status=429)
    except services.OpenFoodFactsError as exc:
        return _json_error(exc.message, code=exc.code, status=exc.status)

    if not product.found:
        return _json_error(
            "Продукт с таким штрихкодом не найден в базе Open Food Facts.",
            code="not_found",
            status=404,
        )

    preferences = _get_preferences(request.user)
    payload = _product_payload(product, preferences=preferences, user=request.user)
    payload["from_cache"] = from_cache

    # Автоматически сохраняем в историю авторизованного пользователя
    if request.user.is_authenticated:
        _record_scan(request.user, product, request.GET.get("method", "manual"))

    return _json_ok(payload)


@require_GET
def api_alternatives(request, barcode: str):
    """
    GET /api/product/<barcode>/alternatives/?criterion=sugar

    Ищет альтернативы в той же категории через v2/search и сортирует их
    на сервере по выбранному критерию.
    """
    try:
        clean = validate_barcode(barcode)
    except BarcodeError as exc:
        return _json_error(exc.message, code=exc.code, status=400)

    criterion = request.GET.get("criterion", "sugar")
    valid_criteria = {"sugar", "salt", "calories", "protein", "nutriscore"}
    if criterion not in valid_criteria:
        return _json_error("Неизвестный критерий поиска альтернатив.", status=400)

    try:
        product, _ = services.get_product(clean)
    except services.ProductNotFound:
        return _json_error(
            "Исходный продукт не найден в базе.", code="not_found", status=404
        )
    except services.OpenFoodFactsError as exc:
        return _json_error(exc.message, code=exc.code, status=exc.status)

    normalized = product.normalized or {}
    categories = normalized.get("categories") or []
    if not categories:
        return _json_error(
            "У продукта не указана категория, поэтому подобрать альтернативы невозможно.",
            code="no_category",
            status=422,
        )

    # Берём наиболее конкретную (последнюю) категорию
    category = categories[-1]

    try:
        candidates = services.search_products(
            categories_tags=category,
            fields=(
                "code,product_name,product_name_ru,brands,image_front_url,"
                "nutriscore_grade,nova_group,quantity,nutriments,categories_tags"
            ),
            page_size=40,
        )
    except services.RateLimited as exc:
        return _json_error(exc.message, code="rate_limited", status=429)
    except services.OpenFoodFactsError as exc:
        return _json_error(exc.message, code=exc.code, status=exc.status)

    alternatives = _build_alternatives(normalized, candidates, criterion)
    return _json_ok({"criterion": criterion, "alternatives": alternatives})


# Соответствие критерия полю пищевой ценности и направлению улучшения
_CRITERIA = {
    "sugar": ("sugars_100g", "lower", "Сахар", "г"),
    "salt": ("salt_100g", "lower", "Соль", "г"),
    "calories": ("energy_kcal_100g", "lower", "Калорийность", "ккал"),
    "protein": ("proteins_100g", "higher", "Белки", "г"),
}


def _build_alternatives(source_normalized: dict, candidates: list[dict], criterion: str) -> list[dict]:
    """
    Отбирает и сортирует альтернативы.

    Исключает исходный продукт, дубликаты, продукты без нужного показателя
    и с несопоставимой единицей измерения. Возвращает до 5 вариантов.
    """
    source_nutrients = source_normalized.get("nutrients") or {}
    source_code = source_normalized.get("code")
    source_basis = source_normalized.get("basis_unit")
    source_value = source_nutrients.get(_CRITERIA[criterion][0]) if criterion in _CRITERIA else None

    seen = {source_code}
    scored = []

    for candidate in candidates:
        code = candidate.get("code")
        if not code or code in seen:
            continue
        seen.add(code)

        # Не сопоставляем продукты с разными единицами измерения (г vs мл)
        if candidate.get("basis_unit") != source_basis:
            continue

        nutrients = candidate.get("nutrients") or {}

        if criterion == "nutriscore":
            grade = candidate.get("nutriscore_grade")
            if not grade or grade not in "abcde":
                continue
            grade_rank = "abcde".index(grade)
            scored.append((grade_rank, candidate, grade.upper(), None, None))
            continue

        field, direction, _, _ = _CRITERIA[criterion]
        value = nutrients.get(field)
        if value is None:
            continue

        # Разница с исходным продуктом
        diff_abs = None
        diff_pct = None
        if source_value not in (None, 0):
            diff_abs = round(value - source_value, 2)
            diff_pct = round((value - source_value) / source_value * 100, 1)

        sort_key = value if direction == "lower" else -value
        scored.append((sort_key, candidate, value, diff_abs, diff_pct))

    scored.sort(key=lambda item: item[0])

    result = []
    for item in scored[:5]:
        _, candidate, shown, diff_abs, diff_pct = item
        result.append(
            {
                "code": candidate.get("code"),
                "name": candidate.get("name") or candidate.get("name_original") or "",
                "brand": candidate.get("brand") or "",
                "image_url": candidate.get("image_url") or "",
                "nutriscore_grade": candidate.get("nutriscore_grade"),
                "nova_group": candidate.get("nova_group"),
                "value_display": f"{shown}" if criterion == "nutriscore" else f"{shown:g}",
                "diff_abs": diff_abs,
                "diff_pct": diff_pct,
            }
        )
    return result


# ---------------------------------------------------------------------------
# API: сравнение
# ---------------------------------------------------------------------------

@require_POST
def api_compare(request):
    """
    POST /api/compare/  с JSON {"barcodes": ["...", "..."]}

    Возвращает нормализованные данные и сравнительную таблицу по 2–3 продуктам.
    """
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return _json_error("Некорректный формат запроса.", code="bad_json", status=400)

    barcodes = body.get("barcodes") or []
    if not isinstance(barcodes, list) or not (2 <= len(barcodes) <= 3):
        return _json_error("Для сравнения выберите от 2 до 3 продуктов.", status=400)

    products = []
    for raw in barcodes:
        try:
            clean = validate_barcode(raw)
        except BarcodeError as exc:
            return _json_error(f"Штрихкод {raw}: {exc.message}", status=400)
        try:
            product, _ = services.get_product(clean)
        except services.ProductNotFound:
            return _json_error(
                f"Продукт {clean} не найден в базе Open Food Facts.", code="not_found", status=404
            )
        except services.OpenFoodFactsError as exc:
            return _json_error(exc.message, code=exc.code, status=exc.status)
        if not product.found:
            return _json_error(
                f"Продукт {clean} не найден в базе Open Food Facts.", code="not_found", status=404
            )
        products.append(product)

    # Проверяем сопоставимость единиц измерения
    units = {p.normalized.get("basis_unit") for p in products}
    units.discard(None)
    mixed_units = len(units) > 1

    preferences = _get_preferences(request.user)
    metrics = _comparison_metrics(products)
    conclusion = _comparison_conclusion(products, metrics)

    return _json_ok(
        {
            "products": [
                _product_payload(p, preferences=preferences, user=request.user) for p in products
            ],
            "metrics": metrics,
            "conclusion": conclusion,
            "mixed_units": mixed_units,
        }
    )


_COMPARE_FIELDS = [
    ("energy_kcal_100g", "Калорийность", "ккал", "lower"),
    ("proteins_100g", "Белки", "г", "higher"),
    ("fat_100g", "Жиры", "г", None),
    ("carbohydrates_100g", "Углеводы", "г", None),
    ("sugars_100g", "Сахар", "г", "lower"),
    ("salt_100g", "Соль", "г", "lower"),
    ("saturated_fat_100g", "Насыщенные жиры", "г", "lower"),
    ("fiber_100g", "Клетчатка", "г", "higher"),
]


def _comparison_metrics(products: list[ProductCache]) -> list[dict]:
    """Строит сравнительную таблицу числовых показателей и разницы между продуктами."""
    metrics = []
    for key, label, unit, _direction in _COMPARE_FIELDS:
        values = []
        for product in products:
            value = (product.normalized.get("nutrients") or {}).get(key)
            values.append(value)
        metrics.append({"key": key, "label": label, "unit": unit, "values": values})

    # Nutri-Score и NOVA
    metrics.append(
        {
            "key": "nutriscore_grade",
            "label": "Nutri-Score",
            "unit": "",
            "values": [p.normalized.get("nutriscore_grade") for p in products],
        }
    )
    metrics.append(
        {
            "key": "nova_group",
            "label": "NOVA",
            "unit": "",
            "values": [p.normalized.get("nova_group") for p in products],
        }
    )
    return metrics


def _comparison_conclusion(products: list[ProductCache], metrics: list[dict]) -> list[str]:
    """
    Формирует текстовый вывод на основе реальных данных.

    Избегает однозначных утверждений «полезнее», не делит на ноль.
    """
    conclusions = []

    def nutrient(product, key):
        return (product.normalized.get("nutrients") or {}).get(key)

    # Сравнение по сахару
    sugar_values = [nutrient(p, "sugars_100g") for p in products]
    if all(v is not None for v in sugar_values) and len(sugar_values) >= 2:
        min_val = min(sugar_values)
        max_val = max(sugar_values)
        if min_val != max_val and max_val > 0:
            first = sugar_values[0]
            diff = abs(first - min_val) / max_val * 100 if max_val else 0
            if first == min_val:
                conclusions.append(
                    f"Первый продукт содержит сахар на {round(diff, 1)}% меньше по сравнению с максимальным значением."
                )
            else:
                conclusions.append(
                    f"Первый продукт содержит сахар на {round(diff, 1)}% больше по сравнению с минимальным значением."
                )

    # Сравнение по белку
    protein_values = [nutrient(p, "proteins_100g") for p in products]
    if all(v is not None for v in protein_values) and len(protein_values) >= 2:
        if protein_values[1] > protein_values[0]:
            conclusions.append("Второй продукт содержит больше белка, чем первый.")
        elif protein_values[1] < protein_values[0]:
            conclusions.append("Второй продукт содержит меньше белка, чем первый.")

    # Сравнение по соли
    salt_values = [nutrient(p, "salt_100g") for p in products]
    if all(v is not None for v in salt_values) and len(salt_values) >= 2:
        if salt_values[1] > salt_values[0]:
            conclusions.append("Второй продукт содержит больше соли, чем первый.")
        elif salt_values[1] < salt_values[0]:
            conclusions.append("Второй продукт содержит меньше соли, чем первый.")

    if not conclusions:
        conclusions.append(
            "Недостаточно сопоставимых данных для содержательных выводов о различиях."
        )

    conclusions.append(
        "Сравнение не является медицинской рекомендацией. Учитывайте свой рацион в целом."
    )
    return conclusions


# ---------------------------------------------------------------------------
# API: избранное
# ---------------------------------------------------------------------------

@require_POST
@login_required
def api_favorites_add(request):
    """POST /api/favorites/add/ {"barcode": "..."} — добавление в избранное."""
    barcode = _barcode_from_request(request)
    if barcode is None:
        return _json_error("Штрихкод не указан.", status=400)

    product = ProductCache.objects.filter(barcode=barcode, found=True).first()
    if product is None:
        return _json_error("Продукт не найден.", code="not_found", status=404)

    _, created = FavoriteProduct.objects.get_or_create(user=request.user, product=product)
    return _json_ok({"added": created, "barcode": barcode})


@require_POST
@login_required
def api_favorites_remove(request):
    """POST /api/favorites/remove/ {"barcode": "..."} — удаление из избранного."""
    barcode = _barcode_from_request(request)
    if barcode is None:
        return _json_error("Штрихкод не указан.", status=400)

    deleted, _ = FavoriteProduct.objects.filter(
        user=request.user, product__barcode=barcode
    ).delete()
    return _json_ok({"removed": deleted > 0, "barcode": barcode})


# ---------------------------------------------------------------------------
# API: история
# ---------------------------------------------------------------------------

@require_POST
@login_required
def api_history_add(request):
    """POST /api/history/add/ {"barcode": "...", "method": "manual"}."""
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return _json_error("Некорректный формат запроса.", code="bad_json", status=400)

    raw = body.get("barcode")
    method = body.get("method", "manual")
    if method not in dict(ScanHistory.SCAN_METHODS):
        method = "manual"

    try:
        clean = validate_barcode(raw)
    except BarcodeError as exc:
        return _json_error(exc.message, code=exc.code, status=400)

    product = ProductCache.objects.filter(barcode=clean, found=True).first()
    if product is None:
        return _json_error("Продукт не найден.", code="not_found", status=404)

    _record_scan(request.user, product, method)
    return _json_ok({"barcode": clean})


def _record_scan(user, product, method):
    """
    Сохраняет сканирование, предотвращая создание дубликатов подряд.

    Если этот же продукт был просканирован менее 60 секунд назад — запись не дублируется.
    """
    from datetime import timedelta

    from django.utils import timezone

    if method not in dict(ScanHistory.SCAN_METHODS):
        method = "manual"

    recent = ScanHistory.objects.filter(
        user=user, product=product, scanned_at__gte=timezone.now() - timedelta(seconds=60)
    ).exists()
    if not recent:
        ScanHistory.objects.create(user=user, product=product, method=method)


# ---------------------------------------------------------------------------
# Общие помощники
# ---------------------------------------------------------------------------

def _barcode_from_request(request):
    """Извлекает и валидирует штрихкод из тела POST-запроса."""
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return None
    raw = body.get("barcode")
    try:
        return validate_barcode(raw)
    except BarcodeError:
        return None
