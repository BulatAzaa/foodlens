"""
Представления приложения diary: страница дневника и JSON-эндпоинты.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from accounts.models import UserPreferences
from products.models import ProductCache
from .models import DiaryEntry


def _json_error(message, *, code="error", status=400):
    return JsonResponse({"ok": False, "error": {"code": code, "message": message}}, status=status)


def _json_ok(data=None, status=200):
    return JsonResponse({"ok": True, "data": data or {}}, status=status)


def _parse_amount(raw):
    """
    Проверяет количество: не принимает отрицательные, нулевые,
    некорректные строки и бесконечные значения.
    """
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError("Укажите корректное количество продукта.")
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Некорректное количество продукта.")
    if value <= 0:
        raise ValueError("Количество должно быть больше нуля.")
    return value


@login_required
def diary_view(request):
    """Страница дневника питания с выбором даты."""
    date_str = request.GET.get("date")
    selected_date = _parse_date(date_str)

    entries = DiaryEntry.objects.filter(
        user=request.user,
        eaten_at__date=selected_date,
    ).select_related("product")

    totals = _day_totals(entries)
    prefs, _ = UserPreferences.objects.get_or_create(user=request.user)

    # Группируем записи по типам приёма пищи в правильном порядке
    entries_list = list(entries)
    meal_groups = []
    for meal_code, meal_label in DiaryEntry.MEAL_TYPES:
        group_entries = [e for e in entries_list if e.meal_type == meal_code]
        if group_entries:
            meal_groups.append({"code": meal_code, "label": meal_label, "entries": group_entries})

    # Данные для графика калорийности за 7 дней
    weekly = _weekly_calories(request.user, selected_date)

    return render(
        request,
        "diary.html",
        {
            "active": "diary",
            "selected_date": selected_date,
            "entries": entries_list,
            "meal_groups": meal_groups,
            "totals": totals,
            "prefs": prefs,
            "weekly": weekly,
        },
    )


def _parse_date(date_str):
    """Разбирает дату из строки, по умолчанию — сегодня."""
    if date_str:
        parsed = parse_datetime(date_str)
        if parsed is None:
            try:
                parsed = datetime.strptime(date_str, "%Y-%m-%d")
                parsed = timezone.make_aware(parsed)
            except ValueError:
                parsed = None
        if parsed:
            return timezone.localtime(parsed).date()
    return timezone.localdate()


def _day_totals(entries):
    """
    Считает суммы за день.

    Флаг complete отражает полноту данных: если у какой-либо записи
    отсутствует показатель, соответствующий итог помечается как неполный.
    """
    keys = ["calories", "proteins", "fat", "carbohydrates", "sugars"]
    totals = {key: 0.0 for key in keys}
    complete = {key: True for key in keys}
    for entry in entries:
        for key in keys:
            value = getattr(entry, key)
            if value is None:
                complete[key] = False
            else:
                totals[key] += value
    return {
        "calories": round(totals["calories"], 1),
        "proteins": round(totals["proteins"], 1),
        "fat": round(totals["fat"], 1),
        "carbohydrates": round(totals["carbohydrates"], 1),
        "sugars": round(totals["sugars"], 1),
        "complete": complete,
    }


def _weekly_calories(user, end_date):
    """Готовит данные калорийности за последние 7 дней."""
    labels = []
    values = []
    for offset in range(6, -1, -1):
        day = end_date - timedelta(days=offset)
        entries = DiaryEntry.objects.filter(user=user, eaten_at__date=day)
        total = sum(e.calories for e in entries if e.calories is not None)
        labels.append(day.strftime("%d.%m"))
        values.append(round(total, 1))
    return {"labels": labels, "values": values}


# ---------------------------------------------------------------------------
# JSON-эндпоинты
# ---------------------------------------------------------------------------

@require_POST
@login_required
def api_diary_add(request):
    """
    POST /api/diary/add/

    Тело: {"barcode": "...", "amount": 150, "unit": "g",
           "eaten_at": "2026-01-01T12:00", "meal_type": "lunch"}

    Рассчитывает пищевую ценность по формуле: значение × количество / 100.
    """
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return _json_error("Некорректный формат запроса.", code="bad_json")

    barcode = body.get("barcode")
    product = ProductCache.objects.filter(barcode=str(barcode or ""), found=True).first()
    if product is None:
        return _json_error("Продукт не найден.", code="not_found", status=404)

    try:
        amount = _parse_amount(body.get("amount"))
    except ValueError as exc:
        return _json_error(str(exc), code="bad_amount")

    unit = body.get("unit", "g")
    if unit not in dict(DiaryEntry.UNITS):
        return _json_error("Недопустимая единица измерения.", code="bad_unit")

    meal_type = body.get("meal_type", "snack")
    if meal_type not in dict(DiaryEntry.MEAL_TYPES):
        return _json_error("Недопустимый тип приёма пищи.", code="bad_meal")

    eaten_at = _parse_eaten_at(body.get("eaten_at"))
    if eaten_at is None:
        return _json_error("Некорректная дата приёма пищи.", code="bad_date")

    entry = DiaryEntry(
        user=request.user,
        product=product,
        amount=amount,
        unit=unit,
        meal_type=meal_type,
        eaten_at=eaten_at,
    )
    entry.recalculate()
    entry.save()

    return _json_ok({"id": entry.id, "calories": entry.calories})


@require_POST
@login_required
def api_diary_remove(request):
    """POST /api/diary/remove/ {"id": 1} — удаление записи (только своей)."""
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return _json_error("Некорректный формат запроса.", code="bad_json")

    entry_id = body.get("id")
    # Проверяем принадлежность записи текущему пользователю
    deleted, _ = DiaryEntry.objects.filter(id=entry_id, user=request.user).delete()
    if not deleted:
        return _json_error("Запись не найдена.", code="not_found", status=404)
    return _json_ok({"removed": True})


@require_POST
@login_required
def api_diary_update(request):
    """POST /api/diary/update/ {"id": 1, "amount": 200} — изменение количества с пересчётом."""
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return _json_error("Некорректный формат запроса.", code="bad_json")

    entry = DiaryEntry.objects.filter(id=body.get("id"), user=request.user).first()
    if entry is None:
        return _json_error("Запись не найдена.", code="not_found", status=404)

    try:
        entry.amount = _parse_amount(body.get("amount"))
    except ValueError as exc:
        return _json_error(str(exc), code="bad_amount")

    if "unit" in body and body["unit"] in dict(DiaryEntry.UNITS):
        entry.unit = body["unit"]
    if "meal_type" in body and body["meal_type"] in dict(DiaryEntry.MEAL_TYPES):
        entry.meal_type = body["meal_type"]

    entry.recalculate()
    entry.save()
    return _json_ok({"id": entry.id, "calories": entry.calories})


def _parse_eaten_at(raw):
    """Разбирает дату приёма пищи; при отсутствии использует текущее время."""
    if not raw:
        return timezone.now()
    parsed = parse_datetime(raw)
    if parsed is None:
        try:
            parsed = datetime.strptime(raw, "%Y-%m-%dT%H:%M")
        except ValueError:
            return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed
