"""
Автоматические тесты приложения core.
"""

from django.contrib.auth.models import User
from django.test import Client, TestCase


class HomePageTests(TestCase):
    """Главная страница."""

    def test_home_anonymous(self):
        client = Client()
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Узнай, что ты ешь")

    def test_home_authenticated_shows_stats(self):
        User.objects.create_user("tester", password="pass12345")
        client = Client()
        client.login(username="tester", password="pass12345")
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Статистика за сегодня")


class ErrorPagesTests(TestCase):
    """Страницы ошибок."""

    def test_404_page(self):
        client = Client()
        response = client.get("/несуществующая-страница-12345/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Страница не найдена", status_code=404)
