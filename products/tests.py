"""
Автоматические тесты приложения products.

Сетевые ответы Open Food Facts замоканны, чтобы не расходовать лимит API.
Само приложение использует реальные запросы; заглушки применяются только в тестах.
"""

from unittest import mock

import requests
from django.contrib.auth.models import User
from django.test import Client, TestCase

from accounts.models import UserPreferences
from . import analyzer, services
from .models import FavoriteProduct, ProductCache, ScanHistory
from .validators import BarcodeError, validate_barcode


# --- Примеры ответов API для тестов (структура v3.6) ---

V3_PRODUCT = {
    "code": "3017620422003",
    "status": "success",
    "result": {"id": "product_found"},
    "product": {
        "code": "3017620422003",
        "product_name": "Nutella",
        "brands": "Ferrero",
        "quantity": "400 g",
        "image_front_url": "https://images.openfoodfacts.org/test.jpg",
        "ingredients_text": "sugar, palm oil, HAZELNUTS, skimmed MILK powder",
        "nutriscore_grade": "e",
        "nova_group": 4,
        "additives_tags": ["en:e322"],
        "allergens_tags": ["en:milk", "en:nuts"],
        "traces_tags": ["en:soybeans"],
        "categories_tags": ["en:spreads", "en:chocolate-spreads"],
        "labels_tags": ["en:vegetarian"],
        "ingredients_analysis_tags": ["en:non-vegan", "en:vegetarian"],
        "nutrition": {
            "aggregated_set": {
                "per": "100g",
                "nutrients": {
                    "energy-kcal": {"value": 539, "unit": "kcal"},
                    "proteins": {"value": 6.3},
                    "fat": {"value": 30.9},
                    "saturated-fat": {"value": 10.6},
                    "carbohydrates": {"value": 57.5},
                    "sugars": {"value": 56.3},
                    "salt": {"value": 0.107},
                    "fiber": {"value": 0},
                },
            }
        },
    },
}


class FakeResponse:
    """Имитация ответа requests для тестов."""

    def __init__(self, payload, status_code=200, headers=None):
        self._payload = payload
        self.status_code = status_code
        self.headers = headers or {}

    def json(self):
        return self._payload


class BarcodeValidationTests(TestCase):
    """Валидация штрихкодов."""

    def test_valid_ean13(self):
        self.assertEqual(validate_barcode("3017620422003"), "3017620422003")

    def test_valid_ean8(self):
        # Корректный EAN-8
        self.assertEqual(validate_barcode("96385074"), "96385074")

    def test_invalid_check_digit(self):
        with self.assertRaises(BarcodeError):
            validate_barcode("3017620422004")

    def test_non_digits(self):
        with self.assertRaises(BarcodeError):
            validate_barcode("30176204abc")

    def test_wrong_length(self):
        with self.assertRaises(BarcodeError):
            validate_barcode("12345")

    def test_leading_zeros_preserved(self):
        # Штрихкод с ведущим нулём должен сохраняться строкой
        self.assertTrue(validate_barcode("0000000000000").startswith("0"))


class NormalizationTests(TestCase):
    """Нормализация данных API."""

    def test_normalize_v3(self):
        normalized = services.normalize_product(V3_PRODUCT["product"], source="v3")
        self.assertEqual(normalized["name"], "Nutella")
        self.assertEqual(normalized["brand"], "Ferrero")
        self.assertEqual(normalized["nutrients"]["energy_kcal_100g"], 539.0)
        self.assertEqual(normalized["nutrients"]["sugars_100g"], 56.3)
        self.assertEqual(normalized["basis_unit"], "г")

    def test_missing_fields_are_none(self):
        product = {"code": "1234567890128", "product_name": "Test"}
        normalized = services.normalize_product(product, source="v3")
        # Отсутствующие значения должны быть None, а не 0
        self.assertIsNone(normalized["nutrients"]["sugars_100g"])
        self.assertIsNone(normalized["nutriscore_grade"])

    def test_prefers_russian_name(self):
        product = dict(V3_PRODUCT["product"])
        product["product_name_ru"] = "Нутелла"
        normalized = services.normalize_product(product, source="v3")
        self.assertEqual(normalized["name"], "Нутелла")


class ServiceTests(TestCase):
    """Получение продукта, кэширование и обработка ошибок."""

    @mock.patch("products.services.requests.get")
    def test_get_product_and_cache(self, mock_get):
        mock_get.return_value = FakeResponse(V3_PRODUCT)
        product, from_cache = services.get_product("3017620422003")
        self.assertFalse(from_cache)
        self.assertEqual(product.name, "Nutella")
        self.assertEqual(ProductCache.objects.count(), 1)

        # Повторный запрос должен использовать кэш без обращения к сети
        mock_get.reset_mock()
        product2, from_cache2 = services.get_product("3017620422003")
        self.assertTrue(from_cache2)
        mock_get.assert_not_called()

    @mock.patch("products.services.requests.get")
    def test_product_not_found(self, mock_get):
        mock_get.return_value = FakeResponse(
            {"status": "failure", "result": {"id": "product_not_found"}}
        )
        with self.assertRaises(services.ProductNotFound):
            services.get_product("1234567890128")

    @mock.patch("products.services.requests.get")
    def test_network_error(self, mock_get):
        mock_get.side_effect = requests.exceptions.ConnectionError("нет сети")
        with self.assertRaises(services.OpenFoodFactsError):
            services.get_product("3017620422003")

    @mock.patch("products.services.requests.get")
    def test_rate_limited(self, mock_get):
        mock_get.return_value = FakeResponse({}, status_code=429, headers={"Retry-After": "0"})
        with self.assertRaises(services.RateLimited):
            services.get_product("3017620422003")

    @mock.patch("products.services.requests.get")
    def test_bad_json(self, mock_get):
        response = FakeResponse(None)
        response.json = mock.Mock(side_effect=ValueError("bad json"))
        mock_get.return_value = response
        with self.assertRaises(services.OpenFoodFactsError):
            services.get_product("3017620422003")


class AnalyzerTests(TestCase):
    """Персональный анализ продукта."""

    def setUp(self):
        self.user = User.objects.create_user("tester", password="pass12345")
        self.prefs = UserPreferences.objects.create(user=self.user)

    def test_sugar_control_warning(self):
        self.prefs.sugar_control = True
        self.prefs.max_sugar = 10
        normalized = services.normalize_product(V3_PRODUCT["product"], source="v3")
        results = analyzer.analyze_product(normalized, self.prefs)
        sugar = next(r for r in results if r["title"] == "Сахар")
        self.assertEqual(sugar["level"], "warning")

    def test_sugar_control_ok(self):
        self.prefs.sugar_control = True
        self.prefs.max_sugar = 100
        normalized = services.normalize_product(V3_PRODUCT["product"], source="v3")
        results = analyzer.analyze_product(normalized, self.prefs)
        sugar = next(r for r in results if r["title"] == "Сахар")
        self.assertEqual(sugar["level"], "ok")

    def test_missing_data_unknown(self):
        self.prefs.sugar_control = True
        self.prefs.max_sugar = 10
        normalized = {"nutrients": {}}
        results = analyzer.analyze_product(normalized, self.prefs)
        sugar = next(r for r in results if r["title"] == "Сахар")
        self.assertEqual(sugar["level"], "unknown")

    def test_allergen_detection(self):
        self.prefs.tracked_allergens = ["en:milk", "en:nuts"]
        normalized = services.normalize_product(V3_PRODUCT["product"], source="v3")
        results = analyzer.analyze_product(normalized, self.prefs)
        allergens = next(r for r in results if r["title"] == "Аллергены")
        self.assertEqual(allergens["level"], "warning")
        self.assertIn("Молоко", allergens["message"])

    def test_vegan_detection(self):
        self.prefs.vegan = True
        normalized = services.normalize_product(V3_PRODUCT["product"], source="v3")
        results = analyzer.analyze_product(normalized, self.prefs)
        vegan = next(r for r in results if r["title"] == "Веганство")
        self.assertEqual(vegan["level"], "warning")

    def test_halal_detection(self):
        self.prefs.halal = True
        product = {"code": "1", "ingredients_text": "pork fat, sugar", "labels_tags": []}
        normalized = services.normalize_product(product, source="v3")
        results = analyzer.analyze_product(normalized, self.prefs)
        halal = next(r for r in results if r["title"] == "Халяль")
        self.assertEqual(halal["level"], "warning")

    def test_halal_no_data(self):
        self.prefs.halal = True
        normalized = {"ingredients_text": "", "labels_tags": []}
        results = analyzer.analyze_product(normalized, self.prefs)
        halal = next(r for r in results if r["title"] == "Халяль")
        self.assertEqual(halal["level"], "unknown")

    def test_no_preferences_empty(self):
        results = analyzer.analyze_product({}, None)
        self.assertEqual(results, [])


class ApiEndpointTests(TestCase):
    """Внутренние JSON-эндпоинты."""

    def setUp(self):
        self.user = User.objects.create_user("tester", password="pass12345")
        self.client = Client()

    @mock.patch("products.services.requests.get")
    def test_api_product_ok(self, mock_get):
        mock_get.return_value = FakeResponse(V3_PRODUCT)
        response = self.client.get("/api/product/3017620422003/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["data"]["name"], "Nutella")

    def test_api_product_invalid_barcode(self):
        response = self.client.get("/api/product/12345/")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    @mock.patch("products.services.requests.get")
    def test_api_product_not_found(self, mock_get):
        mock_get.return_value = FakeResponse(
            {"status": "failure", "result": {"id": "product_not_found"}}
        )
        response = self.client.get("/api/product/1234567890128/")
        self.assertEqual(response.status_code, 404)

    def test_compare_requires_two_products(self):
        response = self.client.post(
            "/api/compare/",
            data='{"barcodes": ["3017620422003"]}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_favorites_requires_login(self):
        response = self.client.post(
            "/api/favorites/add/",
            data='{"barcode": "3017620422003"}',
            content_type="application/json",
        )
        # Должен перенаправить на страницу входа
        self.assertEqual(response.status_code, 302)


class FavoriteAndHistoryTests(TestCase):
    """Избранное и история сканирований."""

    def setUp(self):
        self.user = User.objects.create_user("tester", password="pass12345")
        self.client = Client()
        self.client.login(username="tester", password="pass12345")
        self.product = ProductCache.objects.create(
            barcode="3017620422003",
            name="Nutella",
            found=True,
            normalized={"name": "Nutella", "nutrients": {}},
        )

    def test_add_and_remove_favorite(self):
        response = self.client.post(
            "/api/favorites/add/",
            data='{"barcode": "3017620422003"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(FavoriteProduct.objects.filter(user=self.user).count(), 1)

        # Повторное добавление не создаёт дубликат
        self.client.post(
            "/api/favorites/add/",
            data='{"barcode": "3017620422003"}',
            content_type="application/json",
        )
        self.assertEqual(FavoriteProduct.objects.filter(user=self.user).count(), 1)

        self.client.post(
            "/api/favorites/remove/",
            data='{"barcode": "3017620422003"}',
            content_type="application/json",
        )
        self.assertEqual(FavoriteProduct.objects.filter(user=self.user).count(), 0)

    def test_user_data_isolation(self):
        """Пользователь не может удалить запись другого пользователя."""
        other = User.objects.create_user("other", password="pass12345")
        fav = FavoriteProduct.objects.create(user=other, product=self.product)
        # Пытаемся удалить чужую запись через свой аккаунт
        self.client.post(
            "/api/favorites/remove/",
            data='{"barcode": "3017620422003"}',
            content_type="application/json",
        )
        # Чужая запись должна остаться
        self.assertTrue(FavoriteProduct.objects.filter(id=fav.id).exists())

    def test_history_add(self):
        response = self.client.post(
            "/api/history/add/",
            data='{"barcode": "3017620422003", "method": "camera"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ScanHistory.objects.filter(user=self.user).count(), 1)
        self.assertEqual(ScanHistory.objects.first().method, "camera")
