"""
Настройки Django-проекта FoodLens.

Проект: FoodLens — интеллектуальный сканер и анализатор продуктов питания.
Все секреты и контактные данные читаются из переменных окружения (.env).
"""

from pathlib import Path
import os

from dotenv import load_dotenv

# Пути внутри проекта
BASE_DIR = Path(__file__).resolve().parent.parent

# Загружаем переменные окружения из файла .env (если он есть)
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    """Читает булево значение из переменной окружения."""
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default=None):
    """Читает список значений через запятую из переменной окружения."""
    value = os.getenv(name)
    if not value:
        return default or []
    return [item.strip() for item in value.split(",") if item.strip()]


# SECURITY WARNING: секретный ключ хранится в переменной окружения DJANGO_SECRET_KEY
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    # Значение-заглушка только для локального запуска, если .env ещё не создан.
    SECRET_KEY = "django-insecure-foodlens-local-development-only-key-change-me"

# DEBUG разрешён только для локальной разработки
DEBUG = env_bool("DJANGO_DEBUG", True)

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])

# Render автоматически передаёт внешний хост приложения
RENDER_EXTERNAL_HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

# Домены, которым доверяем для CSRF (нужно для форм на домене Render)
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [])
if RENDER_EXTERNAL_HOSTNAME:
    origin = f"https://{RENDER_EXTERNAL_HOSTNAME}"
    if origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(origin)

# Приложение разделено на независимые Django-приложения
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Собственные приложения FoodLens
    "core",
    "products",
    "accounts",
    "diary",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise отдаёт статику в production без отдельного веб-сервера
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "foodlens.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site_context",
            ],
        },
    },
]

WSGI_APPLICATION = "foodlens.wsgi.application"
ASGI_APPLICATION = "foodlens.asgi.application"

# База данных.
# В production (Render) используется PostgreSQL через переменную DATABASE_URL.
# Локально без DATABASE_URL — SQLite через Django ORM.
if os.getenv("DATABASE_URL"):
    import dj_database_url

    DATABASES = {
        "default": dj_database_url.config(
            default=os.getenv("DATABASE_URL"),
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Валидаторы паролей Django
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ru-ru"
TIME_ZONE = "Europe/Moscow"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# WhiteNoise: сжатие и кэширование статики в production
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Маршруты аутентификации
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:index"
LOGOUT_REDIRECT_URL = "core:index"

# Сообщения (messages) отображаются с помощью Bootstrap-подобных классов
from django.contrib.messages import constants as messages_constants  # noqa: E402

MESSAGE_TAGS = {
    messages_constants.DEBUG: "debug",
    messages_constants.INFO: "info",
    messages_constants.SUCCESS: "success",
    messages_constants.WARNING: "warning",
    messages_constants.ERROR: "error",
}

# --- Настройки интеграции с Open Food Facts ---
OFF_BASE_URL = "https://world.openfoodfacts.org"
OFF_PRODUCT_URL = OFF_BASE_URL + "/api/v3.6/product/{barcode}.json"
OFF_SEARCH_URL = OFF_BASE_URL + "/api/v2/search"
OFF_CONTACT_EMAIL = os.getenv("OFF_CONTACT_EMAIL", "foodlens@example.com")
OFF_USER_AGENT = f"FoodLens/1.0 ({OFF_CONTACT_EMAIL})"
OFF_TIMEOUT = int(os.getenv("OFF_TIMEOUT", "15"))
OFF_CACHE_TTL_HOURS = int(os.getenv("OFF_CACHE_TTL_HOURS", "24"))
OFF_MAX_RETRIES = int(os.getenv("OFF_MAX_RETRIES", "3"))
# Консервативные лимиты: не более 15 запросов продукта и 10 поисков в минуту
OFF_PRODUCT_RATE_LIMIT = int(os.getenv("OFF_PRODUCT_RATE_LIMIT", "15"))
OFF_SEARCH_RATE_LIMIT = int(os.getenv("OFF_SEARCH_RATE_LIMIT", "10"))

# Ограничения на размер пользовательских запросов и загружаемых данных
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024  # 5 МБ
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# --- Настройки безопасности ---
CSRF_COOKIE_HTTPONLY = False  # JS должен уметь читать токен для Fetch-запросов
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_HTTPONLY = True

# В production (DEBUG=False) включаем защиту cookie только по HTTPS
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # Render терминирует TLS на своём прокси и передаёт исходную схему
    # в заголовке X-Forwarded-Proto. Без этого SECURE_SSL_REDIRECT зациклится.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", False)
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
