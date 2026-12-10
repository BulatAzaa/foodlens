"""
Сервис взаимодействия с Open Food Facts API.

Здесь сосредоточена вся серверная логика обращения к внешнему API:
- построение и выполнение HTTP-запросов с корректным User-Agent;
- проверка статусов, обработка ошибок, повторные попытки;
- ограничение частоты запросов (rate limit);
- кэширование результатов в модели ProductCache;
- нормализация (адаптер) ответа API к единому внутреннему формату.

Все запросы к Open Food Facts выполняются ТОЛЬКО на сервере через requests.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from typing import Any, Optional

import requests
from django.conf import settings

from .models import ProductCache

logger = logging.getLogger(__name__)


class OpenFoodFactsError(Exception):
    """Базовая ошибка при обращении к Open Food Facts."""

    def __init__(self, message: str, *, code: str = "error", status: int = 502):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


class ProductNotFound(OpenFoodFactsError):
    """Продукт не найден в базе Open Food Facts."""

    def __init__(self, message: str = "Продукт не найден в базе Open Food Facts."):
        super().__init__(message, code="not_found", status=404)


class RateLimited(OpenFoodFactsError):
    """Превышен лимит запросов к API."""

    def __init__(self, message: str = "Превышен лимит запросов к API. Попробуйте позже."):
        super().__init__(message, code="rate_limited", status=429)


# ---------------------------------------------------------------------------
# Ограничитель частоты запросов (скользящее окно по времени)
# ---------------------------------------------------------------------------

class RateLimiter:
    """
    Простой потокобезопасный ограничитель частоты запросов.

    Ограничивает число вызовов в пределах скользящего окна (по умолчанию 60 секунд).
    Используется, чтобы не превышать лимиты Open Food Facts.
    """

    def __init__(self, max_calls: int, period_seconds: float = 60.0):
        self.max_calls = max_calls
        self.period = period_seconds
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def _cleanup(self, now: float) -> None:
        while self._calls and now - self._calls[0] > self.period:
            self._calls.popleft()

    def wait_seconds(self) -> float:
        """Возвращает, сколько секунд нужно подождать до следующего запроса (0 — можно сразу)."""
        with self._lock:
            now = time.monotonic()
            self._cleanup(now)
            if len(self._calls) < self.max_calls:
                return 0.0
            # Время до освобождения самого старого вызова
            return self.period - (now - self._calls[0])

    def acquire(self) -> None:
        """Блокирует выполнение до момента, когда запрос можно выполнить, и регистрирует его."""
        while True:
            with self._lock:
                now = time.monotonic()
                self._cleanup(now)
                if len(self._calls) < self.max_calls:
                    self._calls.append(now)
                    return
                wait = self.period - (now - self._calls[0])
            if wait > 0:
                time.sleep(min(wait, self.period))


# Отдельные ограничители для запросов продуктов и поиска
_product_limiter = RateLimiter(settings.OFF_PRODUCT_RATE_LIMIT)
_search_limiter = RateLimiter(settings.OFF_SEARCH_RATE_LIMIT)

# Блокировка для защиты от одновременных одинаковых запросов
_inflight_lock = threading.Lock()
_inflight: dict[str, threading.Event] = {}


def _http_get(url: str, params: Optional[dict] = None) -> requests.Response:
    """
    Выполняет GET-запрос к Open Food Facts с обработкой:
    - таймаута;
    - временных сетевых ошибок (ограниченные повторные попытки);
    - статусов 429/503 с учётом заголовка Retry-After.
    """
    headers = {
        "User-Agent": settings.OFF_USER_AGENT,
        "Accept": "application/json",
    }
    last_error: Optional[Exception] = None

    for attempt in range(settings.OFF_MAX_RETRIES):
        try:
            response = requests.get(
                url, params=params, headers=headers, timeout=settings.OFF_TIMEOUT
            )
        except requests.exceptions.Timeout as exc:
            last_error = exc
            logger.warning("Таймаут запроса к OF (попытка %s): %s", attempt + 1, url)
            time.sleep(1.5 * (attempt + 1))
            continue
        except requests.exceptions.RequestException as exc:
            last_error = exc
            logger.warning("Сетевая ошибка OF (попытка %s): %s", attempt + 1, exc)
            time.sleep(1.5 * (attempt + 1))
            continue

        # Успешный ответ
        if response.status_code == 200:
            return response

        # Продукт не найден
        if response.status_code == 404:
            raise ProductNotFound()

        # Превышен лимит запросов — учитываем Retry-After
        if response.status_code == 429:
            retry_after = _parse_retry_after(response)
            if attempt < settings.OFF_MAX_RETRIES - 1:
                time.sleep(min(retry_after, 10))
                continue
            raise RateLimited()

        # Временная недоступность сервиса — повторяем
        if response.status_code in (500, 502, 503, 504):
            retry_after = _parse_retry_after(response)
            logger.warning(
                "OF вернул статус %s (попытка %s)", response.status_code, attempt + 1
            )
            if attempt < settings.OFF_MAX_RETRIES - 1:
                time.sleep(min(retry_after or (1.5 * (attempt + 1)), 10))
                continue
            raise OpenFoodFactsError(
                "Сервис Open Food Facts временно недоступен. Попробуйте позже.",
                code="unavailable",
                status=503,
            )

        # Прочие неожиданные статусы
        raise OpenFoodFactsError(
            f"Неожиданный ответ сервиса (код {response.status_code}).",
            code="bad_status",
            status=502,
        )

    # Все попытки исчерпаны
    if isinstance(last_error, requests.exceptions.Timeout):
        raise OpenFoodFactsError(
            "Истекло время ожидания ответа от Open Food Facts.",
            code="timeout",
            status=504,
        )
    raise OpenFoodFactsError(
        "Не удалось связаться с Open Food Facts. Проверьте подключение к интернету.",
        code="network",
        status=502,
    )


def _parse_retry_after(response: requests.Response) -> float:
    """Извлекает значение заголовка Retry-After (в секундах), если он есть."""
    value = response.headers.get("Retry-After")
    if not value:
        return 0.0
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return 0.0


def _safe_json(response: requests.Response) -> dict:
    """Безопасно разбирает JSON-ответ, обрабатывая некорректный JSON."""
    try:
        return response.json()
    except (json.JSONDecodeError, ValueError) as exc:
        logger.error("Некорректный JSON от OF: %s", exc)
        raise OpenFoodFactsError(
            "Сервис вернул некорректный ответ (не удалось разобрать JSON).",
            code="bad_json",
            status=502,
        )


# ---------------------------------------------------------------------------
# Нормализация (адаптер) данных API v3.6
# ---------------------------------------------------------------------------

def _num(value: Any) -> Optional[float]:
    """Преобразует значение в число, сохраняя отсутствие данных как None (не ноль)."""
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return round(number, 4)


def _extract_nutrients_v3(product: dict) -> dict:
    """
    Извлекает пищевую ценность из структуры API v3.6:
    product.nutrition.aggregated_set.nutrients (на 100 г).
    """
    nutrients = {}
    nutrition = product.get("nutrition") or {}
    aggregated = nutrition.get("aggregated_set") or {}
    per = aggregated.get("per")  # например "100g"
    raw_nutrients = aggregated.get("nutrients") or {}

    def get(name: str) -> Optional[float]:
        item = raw_nutrients.get(name)
        if isinstance(item, dict):
            return _num(item.get("value"))
        return _num(item)

    nutrients["_per"] = per or "100g"
    nutrients["energy_kcal_100g"] = get("energy-kcal")
    nutrients["energy_kj_100g"] = get("energy")
    nutrients["proteins_100g"] = get("proteins")
    nutrients["fat_100g"] = get("fat")
    nutrients["saturated_fat_100g"] = get("saturated-fat")
    nutrients["carbohydrates_100g"] = get("carbohydrates")
    nutrients["sugars_100g"] = get("sugars")
    nutrients["salt_100g"] = get("salt")
    nutrients["sodium_100g"] = get("sodium")
    nutrients["fiber_100g"] = get("fiber")
    return nutrients


def _extract_nutrients_v2(product: dict) -> dict:
    """
    Извлекает пищевую ценность из «плоской» структуры (v2/search):
    значения вида <name>_100g.
    """
    nutriments = product.get("nutriments") or {}
    nutrients = {
        "_per": "100g",
        "energy_kcal_100g": _num(nutriments.get("energy-kcal_100g")),
        "energy_kj_100g": _num(nutriments.get("energy-kj_100g") or nutriments.get("energy_100g")),
        "proteins_100g": _num(nutriments.get("proteins_100g")),
        "fat_100g": _num(nutriments.get("fat_100g")),
        "saturated_fat_100g": _num(nutriments.get("saturated-fat_100g")),
        "carbohydrates_100g": _num(nutriments.get("carbohydrates_100g")),
        "sugars_100g": _num(nutriments.get("sugars_100g")),
        "salt_100g": _num(nutriments.get("salt_100g")),
        "sodium_100g": _num(nutriments.get("sodium_100g")),
        "fiber_100g": _num(nutriments.get("fiber_100g")),
    }
    return nutrients


def _first(*values: Any) -> Any:
    """Возвращает первое непустое значение."""
    for value in values:
        if value not in (None, "", []):
            return value
    return None


def normalize_product(product: dict, *, source: str = "v3") -> dict:
    """
    Адаптер нормализации: приводит ответ Open Food Facts к единому внутреннему формату.

    В первую очередь используются русскоязычные поля (product_name_ru,
    ingredients_text_ru), при их отсутствии — оригинальные.
    Отсутствующие значения сохраняются как None.
    """
    if not isinstance(product, dict):
        raise OpenFoodFactsError("Некорректная структура данных продукта.", code="bad_data")

    if source == "v3":
        nutrients = _extract_nutrients_v3(product)
    else:
        nutrients = _extract_nutrients_v2(product)

    # Определяем единицу измерения для пищевой ценности (100 г или 100 мл)
    per = nutrients.get("_per") or "100g"
    if "ml" in str(per).lower():
        basis_unit = "мл"
    elif "g" in str(per).lower():
        basis_unit = "г"
    else:
        basis_unit = None

    normalized = {
        "code": str(product.get("code") or ""),
        "name": _first(product.get("product_name_ru"), product.get("product_name")) or "",
        "name_original": product.get("product_name") or "",
        "brand": product.get("brands") or "",
        "image_url": product.get("image_front_url") or product.get("image_url") or "",
        "quantity": product.get("quantity") or "",
        "categories": product.get("categories_tags") or [],
        "categories_text": product.get("categories") or "",
        "labels_tags": product.get("labels_tags") or [],
        "ingredients_text": _first(
            product.get("ingredients_text_ru"), product.get("ingredients_text")
        )
        or "",
        "ingredients_analysis_tags": product.get("ingredients_analysis_tags") or [],
        "nutriscore_grade": (product.get("nutriscore_grade") or "").lower() or None,
        "nova_group": product.get("nova_group") or None,
        "additives_tags": product.get("additives_tags") or [],
        "allergens_tags": product.get("allergens_tags") or [],
        "traces_tags": product.get("traces_tags") or [],
        "basis_unit": basis_unit,
        "nutrients": {
            key: value for key, value in nutrients.items() if not key.startswith("_")
        },
    }
    return normalized


def normalize_search_product(product: dict) -> dict:
    """Нормализует продукт из результатов поиска (v2/search)."""
    return normalize_product(product, source="v2")


# ---------------------------------------------------------------------------
# Публичные функции сервиса
# ---------------------------------------------------------------------------

def get_product(barcode: str, *, force_refresh: bool = False) -> tuple[ProductCache, bool]:
    """
    Возвращает продукт по штрихкоду.

    Порядок работы:
    1. Проверяем актуальную запись в кэше (ProductCache).
    2. При отсутствии или устаревании — обращаемся к Open Food Facts.
    3. При временной ошибке API и наличии старого кэша — возвращаем кэш.

    Возвращает кортеж (ProductCache, from_cache), где from_cache указывает,
    что данные взяты из кэша без обращения к сети.
    """
    ttl = settings.OFF_CACHE_TTL_HOURS

    cached = ProductCache.objects.filter(barcode=barcode).first()
    if cached and cached.is_fresh(ttl) and not force_refresh:
        return cached, True

    # Защита от одновременных одинаковых запросов
    with _inflight_lock:
        if barcode in _inflight:
            event = _inflight[barcode]
            waiter = True
        else:
            event = threading.Event()
            _inflight[barcode] = event
            waiter = False

    if waiter:
        # Ждём завершения параллельного запроса и возвращаем его результат
        event.wait(timeout=settings.OFF_TIMEOUT + 5)
        result = ProductCache.objects.filter(barcode=barcode).first()
        if result:
            return result, True
        # Если параллельный запрос не дал результата — делаем свой
        return get_product(barcode, force_refresh=force_refresh)

    try:
        try:
            data = _fetch_product_from_api(barcode)
        except OpenFoodFactsError as exc:
            # При временной ошибке API разрешено вернуть старый кэш с пометкой
            if cached and exc.code in ("network", "timeout", "unavailable", "rate_limited"):
                return cached, True
            raise

        if data is None:
            # Продукт отсутствует в базе — кэшируем факт отсутствия
            cache = _save_not_found(barcode)
            raise ProductNotFound()

        normalized = normalize_product(data, source="v3")
        cache = _save_product(barcode, data, normalized)
        return cache, False
    finally:
        with _inflight_lock:
            _inflight.pop(barcode, None)
        event.set()


def _fetch_product_from_api(barcode: str) -> Optional[dict]:
    """Выполняет запрос продукта к Open Food Facts и возвращает словарь product или None."""
    _product_limiter.acquire()
    url = settings.OFF_PRODUCT_URL.format(barcode=barcode)
    response = _http_get(url)
    payload = _safe_json(response)

    # API v3.6: result может быть product_found / product_not_found
    result = payload.get("result")
    result_id = result.get("id") if isinstance(result, dict) else None
    status = payload.get("status")
    product = payload.get("product")

    if status in (0, "0", "failure") and not product:
        return None
    if result_id == "product_not_found":
        return None
    if not product:
        return None
    return product


def _save_product(barcode: str, raw: dict, normalized: dict) -> ProductCache:
    """Сохраняет (создаёт или обновляет) продукт в кэше."""
    cache, _ = ProductCache.objects.update_or_create(
        barcode=barcode,
        defaults={
            "name": normalized.get("name") or normalized.get("name_original") or "",
            "brand": normalized.get("brand") or "",
            "image_url": normalized.get("image_url") or "",
            "normalized": normalized,
            "raw": raw,
            "found": True,
        },
    )
    return cache


def _save_not_found(barcode: str) -> ProductCache:
    """Кэширует факт отсутствия продукта в базе."""
    cache, _ = ProductCache.objects.update_or_create(
        barcode=barcode,
        defaults={
            "name": "",
            "brand": "",
            "image_url": "",
            "normalized": {},
            "raw": {},
            "found": False,
        },
    )
    return cache


def search_products(
    *,
    categories_tags: str,
    fields: str,
    page_size: int = 20,
    page: int = 1,
    extra_params: Optional[dict] = None,
) -> list[dict]:
    """
    Структурированный поиск продуктов по категории через v2/search.

    Возвращает список нормализованных продуктов. Ограничивает размер выборки.
    """
    if page_size > 50:
        page_size = 50

    _search_limiter.acquire()
    params = {
        "categories_tags": categories_tags,
        "fields": fields,
        "page_size": page_size,
        "page": page,
    }
    if extra_params:
        params.update(extra_params)

    response = _http_get(settings.OFF_SEARCH_URL, params=params)
    payload = _safe_json(response)
    products = payload.get("products") or []

    normalized = []
    for product in products:
        try:
            normalized.append(normalize_search_product(product))
        except OpenFoodFactsError:
            continue
    return normalized
