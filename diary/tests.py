"""
Автоматические тесты приложения diary: математика расчётов и изоляция данных.
"""

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from products.models import ProductCache
from .models import DiaryEntry


class DiaryCalculationTests(TestCase):
    """Проверка формулы расчёта потреблённых нутриентов."""

    def setUp(self):
        self.user = User.objects.create_user("tester", password="pass12345")
        self.product = ProductCache.objects.create(
            barcode="3017620422003",
            name="Nutella",
            found=True,
            normalized={
                "name": "Nutella",
                "nutrients": {
                    "energy_kcal_100g": 200,
                    "proteins_100g": 6.0,
                    "fat_100g": 10.0,
                    "carbohydrates_100g": 20.0,
                    "sugars_100g": 15.0,
                },
            },
        )

    def test_recalculate_formula(self):
        # 200 ккал на 100 г, съедено 150 г => 300 ккал
        entry = DiaryEntry(user=self.user, product=self.product, amount=150, unit="g")
        entry.recalculate()
        self.assertEqual(entry.calories, 300.0)
        self.assertEqual(entry.proteins, 9.0)
        self.assertEqual(entry.fat, 15.0)
        self.assertEqual(entry.carbohydrates, 30.0)
        self.assertEqual(entry.sugars, 22.5)

    def test_missing_value_stays_none(self):
        product = ProductCache.objects.create(
            barcode="1111111111116",
            name="Без данных",
            found=True,
            normalized={"nutrients": {"energy_kcal_100g": 100}},
        )
        entry = DiaryEntry(user=self.user, product=product, amount=100, unit="g")
        entry.recalculate()
        self.assertEqual(entry.calories, 100.0)
        # Отсутствующие значения не превращаются в ноль
        self.assertIsNone(entry.sugars)
        self.assertIsNone(entry.proteins)


class DiaryApiTests(TestCase):
    """JSON-эндпоинты дневника."""

    def setUp(self):
        self.user = User.objects.create_user("tester", password="pass12345")
        self.client = Client()
        self.client.login(username="tester", password="pass12345")
        self.product = ProductCache.objects.create(
            barcode="3017620422003",
            name="Nutella",
            found=True,
            normalized={"nutrients": {"energy_kcal_100g": 200}},
        )

    def test_add_entry_valid(self):
        response = self.client.post(
            "/diary/api/add/",
            data='{"barcode": "3017620422003", "amount": 150, "unit": "g", "meal_type": "lunch"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        entry = DiaryEntry.objects.get(user=self.user)
        self.assertEqual(entry.calories, 300.0)

    def test_add_entry_negative_amount(self):
        response = self.client.post(
            "/diary/api/add/",
            data='{"barcode": "3017620422003", "amount": -50, "unit": "g"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(DiaryEntry.objects.count(), 0)

    def test_add_entry_zero_amount(self):
        response = self.client.post(
            "/diary/api/add/",
            data='{"barcode": "3017620422003", "amount": 0, "unit": "g"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_add_entry_invalid_string(self):
        response = self.client.post(
            "/diary/api/add/",
            data='{"barcode": "3017620422003", "amount": "abc", "unit": "g"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_remove_own_entry(self):
        entry = DiaryEntry.objects.create(
            user=self.user,
            product=self.product,
            amount=100,
            unit="g",
            eaten_at=timezone.now(),
        )
        response = self.client.post(
            "/diary/api/remove/",
            data=f'{{"id": {entry.id}}}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(DiaryEntry.objects.filter(id=entry.id).exists())

    def test_cannot_remove_other_user_entry(self):
        other = User.objects.create_user("other", password="pass12345")
        entry = DiaryEntry.objects.create(
            user=other,
            product=self.product,
            amount=100,
            unit="g",
            eaten_at=timezone.now(),
        )
        response = self.client.post(
            "/diary/api/remove/",
            data=f'{{"id": {entry.id}}}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertTrue(DiaryEntry.objects.filter(id=entry.id).exists())

    def test_diary_page_groups_by_meal(self):
        for meal in ["breakfast", "lunch", "dinner", "snack"]:
            entry = DiaryEntry(
                user=self.user, product=self.product, amount=100, unit="g",
                meal_type=meal, eaten_at=timezone.now(),
            )
            entry.recalculate()
            entry.save()
        response = self.client.get("/diary/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        for label in ["Завтрак", "Обед", "Ужин", "Перекус"]:
            self.assertIn(label, content)

    def test_update_recalculates(self):
        entry = DiaryEntry.objects.create(
            user=self.user,
            product=self.product,
            amount=100,
            unit="g",
            eaten_at=timezone.now(),
        )
        response = self.client.post(
            "/diary/api/update/",
            data=f'{{"id": {entry.id}, "amount": 200}}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        entry.refresh_from_db()
        self.assertEqual(entry.calories, 400.0)
