"""
Контекст-процессоры приложения core.

Передают в шаблоны общие данные: тему интерфейса и список аллергенов.
"""

from accounts.models import ALLERGENS, UserPreferences


def site_context(request):
    """Добавляет в контекст шаблонов тему и список аллергенов."""
    theme = "light"
    if request.user.is_authenticated:
        prefs = UserPreferences.objects.filter(user=request.user).first()
        if prefs:
            theme = prefs.theme
    return {
        "site_theme": theme,
        "allergen_choices": ALLERGENS,
    }
