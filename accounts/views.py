"""
Представления приложения accounts: регистрация, профиль, настройки.
"""

from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from diary.models import DiaryEntry
from products.models import FavoriteProduct, ScanHistory

from .forms import PreferencesForm, ProfileForm, RegisterForm
from .models import UserPreferences


def register(request):
    """Регистрация нового пользователя."""
    if request.user.is_authenticated:
        return redirect("core:index")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Создаём настройки по умолчанию
            UserPreferences.objects.get_or_create(user=user)
            login(request, user)
            messages.success(request, "Регистрация прошла успешно. Добро пожаловать в FoodLens!")
            return redirect("core:index")
    else:
        form = RegisterForm()

    return render(request, "registration/register.html", {"form": form})


@login_required
def profile(request):
    """Личный кабинет: статистика и редактирование профиля."""
    prefs, _ = UserPreferences.objects.get_or_create(user=request.user)

    profile_form = ProfileForm(instance=request.user)
    password_form = PasswordChangeForm(user=request.user)

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "profile":
            profile_form = ProfileForm(request.POST, instance=request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, "Профиль обновлён.")
                return redirect("accounts:profile")
        elif action == "password":
            password_form = PasswordChangeForm(user=request.user, data=request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, "Пароль успешно изменён.")
                return redirect("accounts:profile")

    stats = {
        "scans": ScanHistory.objects.filter(user=request.user).count(),
        "favorites": FavoriteProduct.objects.filter(user=request.user).count(),
        "diary": DiaryEntry.objects.filter(user=request.user).count(),
    }

    return render(
        request,
        "profile.html",
        {
            "active": "profile",
            "profile_form": profile_form,
            "password_form": password_form,
            "stats": stats,
            "prefs": prefs,
        },
    )


@login_required
def settings_view(request):
    """Страница персональных настроек питания и анализа."""
    prefs, _ = UserPreferences.objects.get_or_create(user=request.user)

    if request.method == "POST":
        form = PreferencesForm(request.POST, instance=prefs)
        if form.is_valid():
            form.save()
            messages.success(request, "Настройки сохранены.")
            return redirect("accounts:settings")
    else:
        form = PreferencesForm(instance=prefs)

    return render(request, "settings.html", {"active": "settings", "form": form, "prefs": prefs})


@require_POST
@login_required
def api_preferences_update(request):
    """
    POST /api/preferences/update/

    Обновление персональных настроек (в том числе темы) через JSON.
    """
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse(
            {"ok": False, "error": {"code": "bad_json", "message": "Некорректный запрос."}},
            status=400,
        )

    prefs, _ = UserPreferences.objects.get_or_create(user=request.user)

    # Разрешённые для обновления поля
    boolean_fields = [
        "sugar_control", "salt_control", "calories_control",
        "vegetarian", "vegan", "halal",
    ]
    numeric_fields = ["max_sugar", "max_salt", "max_calories", "daily_calorie_goal"]

    for field in boolean_fields:
        if field in body:
            setattr(prefs, field, bool(body[field]))

    for field in numeric_fields:
        if field in body:
            value = body[field]
            if value in (None, ""):
                setattr(prefs, field, None)
            else:
                try:
                    number = float(value)
                    if number < 0 or number != number:
                        raise ValueError
                    setattr(prefs, field, number)
                except (TypeError, ValueError):
                    return JsonResponse(
                        {
                            "ok": False,
                            "error": {
                                "code": "bad_value",
                                "message": f"Некорректное значение поля {field}.",
                            },
                        },
                        status=400,
                    )

    if "tracked_allergens" in body and isinstance(body["tracked_allergens"], list):
        prefs.tracked_allergens = [str(code) for code in body["tracked_allergens"]]

    if "theme" in body and body["theme"] in ("light", "dark"):
        prefs.theme = body["theme"]

    prefs.save()
    return JsonResponse({"ok": True, "data": {"theme": prefs.theme}})
