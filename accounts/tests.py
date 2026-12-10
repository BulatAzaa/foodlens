"""
Автоматические тесты приложения accounts: регистрация, авторизация, настройки.
"""

from django.contrib.auth.models import User
from django.test import Client, TestCase

from .models import UserPreferences


class RegistrationTests(TestCase):
    """Регистрация пользователя."""

    def test_register_creates_user_and_preferences(self):
        client = Client()
        response = client.post(
            "/accounts/register/",
            data={
                "username": "newuser",
                "email": "new@example.com",
                "password1": "StrongPass123",
                "password2": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="newuser").exists())
        user = User.objects.get(username="newuser")
        self.assertTrue(UserPreferences.objects.filter(user=user).exists())

    def test_register_password_mismatch(self):
        client = Client()
        response = client.post(
            "/accounts/register/",
            data={
                "username": "newuser",
                "email": "new@example.com",
                "password1": "StrongPass123",
                "password2": "DifferentPass123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="newuser").exists())

    def test_register_duplicate_email(self):
        User.objects.create_user("existing", email="dup@example.com", password="pass12345")
        client = Client()
        response = client.post(
            "/accounts/register/",
            data={
                "username": "newuser",
                "email": "dup@example.com",
                "password1": "StrongPass123",
                "password2": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="newuser").exists())


class AuthTests(TestCase):
    """Авторизация и защита страниц."""

    def setUp(self):
        self.user = User.objects.create_user("tester", password="pass12345")

    def test_login(self):
        client = Client()
        response = client.post(
            "/accounts/login/",
            data={"username": "tester", "password": "pass12345"},
        )
        self.assertEqual(response.status_code, 302)

    def test_history_requires_login(self):
        client = Client()
        response = client.get("/history/")
        self.assertEqual(response.status_code, 302)

    def test_diary_requires_login(self):
        client = Client()
        response = client.get("/diary/")
        self.assertEqual(response.status_code, 302)

    def test_anonymous_can_view_scanner(self):
        client = Client()
        response = client.get("/scanner/")
        self.assertEqual(response.status_code, 200)

    def test_anonymous_can_view_home(self):
        client = Client()
        response = client.get("/")
        self.assertEqual(response.status_code, 200)


class PreferencesTests(TestCase):
    """Сохранение персональных настроек."""

    def setUp(self):
        self.user = User.objects.create_user("tester", password="pass12345")
        self.client = Client()
        self.client.login(username="tester", password="pass12345")

    def test_update_preferences_via_api(self):
        response = self.client.post(
            "/accounts/api/preferences/update/",
            data='{"sugar_control": true, "max_sugar": 5, "theme": "dark"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        prefs = UserPreferences.objects.get(user=self.user)
        self.assertTrue(prefs.sugar_control)
        self.assertEqual(prefs.max_sugar, 5)
        self.assertEqual(prefs.theme, "dark")

    def test_negative_value_rejected(self):
        response = self.client.post(
            "/accounts/api/preferences/update/",
            data='{"max_sugar": -5}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_settings_page_saves(self):
        response = self.client.post(
            "/accounts/settings/",
            data={
                "sugar_control": "on",
                "max_sugar": "10",
                "daily_calorie_goal": "2000",
                "theme": "light",
                "tracked_allergens": ["en:milk", "en:nuts"],
            },
        )
        self.assertEqual(response.status_code, 302)
        prefs = UserPreferences.objects.get(user=self.user)
        self.assertTrue(prefs.sugar_control)
        self.assertIn("en:milk", prefs.tracked_allergens)
