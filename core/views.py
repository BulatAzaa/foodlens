"""
Представления приложения core: главная страница и страницы ошибок.
"""

from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import UserPreferences
from diary.models import DiaryEntry
from products.models import ScanHistory


def index(request):
    """
    Главная страница приложения.

    Для авторизованного пользователя показывает последние сканирования и
    статистику дневника за сегодня. Для анонимного — предложение регистрации.
    """
    context = {"active": "home"}

    if request.user.is_authenticated:
        context["recent_scans"] = (
            ScanHistory.objects.filter(user=request.user)
            .select_related("product")[:5]
        )

        today = timezone.localdate()
        entries = DiaryEntry.objects.filter(user=request.user, eaten_at__date=today)
        context["today_calories"] = round(
            sum(e.calories for e in entries if e.calories is not None), 1
        )
        context["today_entries"] = entries.count()
        context["today_scans"] = ScanHistory.objects.filter(
            user=request.user, scanned_at__date=today
        ).count()

        prefs, _ = UserPreferences.objects.get_or_create(user=request.user)
        context["prefs"] = prefs

    return render(request, "index.html", context)


@login_required
@require_POST
def api_history_remove(request):
    """POST /api/history/remove/ {"id": 1} или {"all": true} — удаление истории."""
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse(
            {"ok": False, "error": {"code": "bad_json", "message": "Некорректный запрос."}},
            status=400,
        )

    if body.get("all"):
        deleted, _ = ScanHistory.objects.filter(user=request.user).delete()
        return JsonResponse({"ok": True, "data": {"removed": deleted}})

    entry_id = body.get("id")
    deleted, _ = ScanHistory.objects.filter(id=entry_id, user=request.user).delete()
    if not deleted:
        return JsonResponse(
            {"ok": False, "error": {"code": "not_found", "message": "Запись не найдена."}},
            status=404,
        )
    return JsonResponse({"ok": True, "data": {"removed": deleted}})


def error_404(request, exception):
    """Страница ошибки 404."""
    return render(request, "404.html", status=404)


def error_500(request):
    """Страница ошибки 500."""
    return render(request, "500.html", status=500)
