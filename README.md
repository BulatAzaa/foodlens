# FoodLens — интеллектуальный сканер и анализатор продуктов питания

**Слоган:** «Узнай, что ты ешь».

FoodLens — веб-приложение на Django, которое позволяет сканировать штрихкод
продукта камерой, загружать фотографию штрихкода или вводить его вручную,
получать **реальные данные** о продукте из открытой базы
[Open Food Facts](https://world.openfoodfacts.org), анализировать состав и
пищевую ценность и получать персональные предупреждения.

---

## 1. Цель учебного проекта

Проект выполнен в рамках учебного задания по **промпт-инженерии**.
Основная цель — продемонстрировать практическое использование внешнего REST API:
получение реальных данных, их обработку, анализ, хранение и представление
в современном пользовательском интерфейсе. Приложение не использует
вымышленных данных и визуальных заглушек — все функции действительно работают.

---

## 2. Основные возможности

- **Сканирование штрихкодов** тремя способами: камера (`html5-qrcode`),
  загрузка фотографии, ручной ввод. Поддержка EAN-13, EAN-8, UPC-A, UPC-E
  с проверкой контрольной цифры.
- **Карточка продукта**: фотография, название, бренд, масса, состав,
  пищевая ценность на 100 г/мл, Nutri-Score, NOVA, аллергены, следы,
  пищевые добавки, отметки сертификации.
- **Визуализация** (Chart.js): кольцевая диаграмма БЖУ, цветовая шкала
  Nutri-Score, шкала NOVA, оценка сахара в чайных ложках.
- **Персональный анализ** (`products/analyzer.py`): контроль сахара, соли,
  калорий, аллергенов, вегетарианский, веганский и халяль-режимы.
- **Сравнение** 2–3 продуктов по ключевым показателям с диаграммами
  и текстовыми выводами.
- **Поиск альтернатив** в той же категории (меньше сахара/соли/калорий,
  больше белка, лучший Nutri-Score).
- **История сканирований**, **избранное**, **дневник питания** с расчётом
  фактически потреблённых нутриентов и графиком за 7 дней.
- **Регистрация и авторизация** (стандартная система Django), личный кабинет,
  персональные настройки, светлая и тёмная темы.
- **Адаптивный интерфейс**: боковая навигация на компьютере, нижняя панель
  на смартфоне, поддержка экранов от 320 px.

---

## 3. Используемые технологии

| Технология | Назначение |
|---|---|
| Python 3.12+ (проверено на 3.14) | Язык программирования |
| Django 5.2 LTS | Веб-фреймворк |
| SQLite | База данных |
| Django ORM | Работа с базой данных |
| Django Templates | Серверные шаблоны |
| HTML5 / CSS3 / JavaScript ES6+ | Интерфейс |
| requests | Запросы к Open Food Facts |
| python-dotenv | Переменные окружения |
| html5-qrcode | Сканирование штрихкодов |
| Chart.js | Графики и диаграммы |
| Lucide Icons | Иконки интерфейса |
| Fetch API | Асинхронные запросы из браузера |

Все технологии и библиотеки **бесплатны**. Node.js, React, npm не используются.
Django REST Framework не требуется — для внутренних эндпоинтов используется
стандартный `JsonResponse`.

---

## 4. Внешний API и библиотеки

- **Open Food Facts API** — https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/
- **Получение продукта (v3.6)**: `GET https://world.openfoodfacts.org/api/v3.6/product/{barcode}.json`
- **Поиск по категориям (v2)**: `GET https://world.openfoodfacts.org/api/v2/search`
- **html5-qrcode** — https://github.com/mebjas/html5-qrcode
- **Chart.js** — https://www.chartjs.org/
- **Lucide Icons** — https://lucide.dev/

### Принцип работы внешнего API

1. Приложение обращается к Open Food Facts **только с сервера** (через `requests`).
2. Задаётся собственный `User-Agent`: `FoodLens/1.0 (OFF_CONTACT_EMAIL)`.
3. Для чтения **API-ключ не требуется**; регистрация в Open Food Facts не нужна.

### Особенности API v3.6

В версии v3.6 пищевая ценность находится во **вложенной структуре**
`product.nutrition.aggregated_set.nutrients`, где каждое значение — объект
с полем `value`. В поиске (v2) данные «плоские»: `<name>_100g`.
В `products/services.py` реализован **адаптер нормализации**
(`normalize_product`, `normalize_search_product`), приводящий оба формата
к единому внутреннему виду.

### Обработка сбоев API

- Тайм-аут запросов (`OFF_TIMEOUT`).
- Проверка HTTP-статусов и обработка некорректного JSON.
- Повторные попытки при временных сетевых ошибках (`OFF_MAX_RETRIES`).
- Обработка 429 (лимит) и 503 (недоступность) с учётом заголовка `Retry-After`.
- Ограничение частоты: **до 15 запросов продуктов и до 10 поисковых в минуту**
  (класс `RateLimiter`).
- Защита от одновременных одинаковых запросов (`_inflight`).
- Кэширование результатов в модели `ProductCache` (TTL 24 часа).
- Запросы **не выполняются** при вводе каждого символа.

---

## 5. Архитектура приложения

```
FoodLens/
├── manage.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
│
├── foodlens/                 # конфигурация проекта
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
│
├── core/                     # главная страница, ошибки, общий контекст
│   ├── views.py
│   ├── urls.py
│   ├── context_processors.py
│   └── tests.py
│
├── products/                 # продукты, сканирование, анализ, сравнение
│   ├── models.py             # ProductCache, ScanHistory, FavoriteProduct
│   ├── views.py              # страницы + JSON-эндпоинты
│   ├── urls.py
│   ├── services.py           # интеграция с Open Food Facts
│   ├── analyzer.py           # персональный анализ
│   ├── additives.py          # справочник пищевых добавок
│   ├── validators.py         # валидация штрихкодов
│   ├── admin.py
│   ├── tests.py
│   └── migrations/
│
├── accounts/                 # регистрация, авторизация, настройки
│   ├── models.py             # UserPreferences
│   ├── views.py
│   ├── urls.py
│   ├── forms.py
│   ├── admin.py
│   ├── tests.py
│   └── migrations/
│
├── diary/                    # дневник питания
│   ├── models.py             # DiaryEntry
│   ├── views.py
│   ├── urls.py
│   ├── forms.py
│   ├── admin.py
│   ├── tests.py
│   └── migrations/
│
├── templates/                # HTML-шаблоны
│   ├── base.html
│   ├── index.html
│   ├── scanner.html
│   ├── product.html
│   ├── comparison.html
│   ├── history.html
│   ├── favorites.html
│   ├── diary.html
│   ├── settings.html
│   ├── profile.html
│   ├── 404.html
│   ├── 500.html
│   └── registration/
│       ├── login.html
│       └── register.html
│
└── static/
    ├── css/  (style.css, themes.css, responsive.css)
    ├── js/   (app.js, api.js, scanner.js, charts.js, product.js,
    │          comparison.js, diary.js, history.js, favorites.js, home.js)
    └── images/ (favicon.svg)
```

### Цепочка взаимодействия

```
Пользователь
   │  (камера / фото / ручной ввод)
   ▼
JavaScript (scanner.js, api.js)  ──Fetch──►  Django (внутренний API)
                                                  │
                                                  ▼
                                     products/services.py (requests)
                                                  │
                                                  ▼
                                    Open Food Facts API (JSON)
                                                  │
                              адаптер нормализации (normalize_product)
                                                  │
                              products/analyzer.py (персональный анализ)
                                                  │
                                                  ▼
                              JsonResponse  ──►  JavaScript  ──►  интерфейс
```

---

## 6. Структура базы данных

| Модель | Назначение | Ключевые поля |
|---|---|---|
| `ProductCache` | Кэш продукта из API | `barcode` (уникальный), `name`, `brand`, `image_url`, `normalized` (JSON), `raw` (JSON), `found`, `updated_at` |
| `UserPreferences` | Настройки питания | `user` (OneToOne), `sugar_control`, `max_sugar`, `salt_control`, `max_salt`, `calories_control`, `max_calories`, `vegetarian`, `vegan`, `halal`, `tracked_allergens`, `daily_calorie_goal`, `theme` |
| `ScanHistory` | История сканирований | `user`, `product`, `scanned_at`, `method` |
| `FavoriteProduct` | Избранное | `user`, `product`, `added_at`; уникальность `(user, product)` |
| `DiaryEntry` | Дневник питания | `user`, `product`, `amount`, `unit`, `calories`, `proteins`, `fat`, `carbohydrates`, `sugars`, `eaten_at`, `meal_type` |

Отсутствующие числовые значения хранятся как `NULL`, а не как нули.
Связи используют `ForeignKey` с `on_delete=CASCADE`, добавлены индексы
и ограничения уникальности.

---

## 7. Установка

### Создание виртуального окружения

```bash
python -m venv .venv
```

### Активация

```bash
.venv\Scripts\activate
```

> Если PowerShell блокирует активацию, используйте прямой запуск
> без изменения системных политик:
> ```bash
> .venv\Scripts\python.exe manage.py <команда>
> ```

### Установка зависимостей

```bash
python -m pip install -r requirements.txt
```

---

## 8. Настройка переменных окружения

Скопируйте `.env.example` в `.env` и заполните значения:

```env
DJANGO_SECRET_KEY=
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
OFF_CONTACT_EMAIL=
```

Сгенерировать секретный ключ:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Настоящий `SECRET_KEY` **не хранится в репозитории** (`.env` в `.gitignore`).

---

## 9. Запуск

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py check
python manage.py createsuperuser
python manage.py runserver
```

Приложение доступно по адресу: **http://127.0.0.1:8000/**
Административная панель: **http://127.0.0.1:8000/admin/**

---

## 10. Примеры штрихкодов для проверки

| Штрихкод | Продукт (пример) |
|---|---|
| `3017620422003` | Nutella |
| `5449000000996` | Coca-Cola |
| `5000159484695` | Snickers |
| `0000000000000` | Отсутствует в базе (проверка обработки «не найдено») |

Корректный штрихкод, для которого продукта нет в базе, возвращает понятное
сообщение «Продукт с таким штрихкодом не найден в базе Open Food Facts».

---

## 11. Бесплатность проекта

Проект полностью бесплатен: используются только открытые библиотеки
с разрешительными лицензиями и публичный API Open Food Facts без ключа.
Банковская карта и платная подписка **не требуются**.

---

## 12. Ограничения Open Food Facts

- База заполняется сообществом: часть полей может отсутствовать или быть
  неполной. Отсутствующие данные отображаются как «Нет данных».
- API имеет ограничения частоты запросов; возможны ответы 429/503.
- Данные могут содержать ошибки, внесённые добровольцами.
- Изображения и данные распространяются под лицензиями ODbL и CC BY-SA.
- Приложение **не выполняет массовое скачивание** базы.

---

## 13. Условия работы камеры

- Камера работает на **localhost** и по **HTTPS** (требование браузеров).
- При нескольких камерах можно выбрать нужную; на смартфоне предпочтительна
  задняя камера.
- При отказе в доступе или отсутствии камеры остаются доступными загрузка
  фотографии и ручной ввод.
- Изображения распознаются **в браузере** и не сохраняются на сервере.

---

## 14. Результаты тестов

Автоматические тесты (сетевые ответы замоканны, лимит API не расходуется):

```bash
python manage.py test
```

- **54 теста — OK.**
- Покрыто: валидация штрихкодов, нормализация API, обработка отсутствующего
  продукта и сетевых ошибок, кэширование, персональный анализ, аллергены,
  халяль-режим, математика дневника и группировка по приёмам пищи, регистрация,
  авторизация, изоляция пользовательских данных, избранное, история, настройки.

`python manage.py check` — «System check identified no issues».

Ручная проверка через запущенный сервер (`runserver`):

- `GET /api/product/3017620422003/` → 200, реальные данные Nutella
  (539 ккал, Nutri-Score E, NOVA 4, добавка E322).
- `GET /api/product/0000000000000/` → 404 («не найдено»).
- `GET /api/product/.../alternatives/?criterion=sugar` → 5 реальных альтернатив.
- Регистрация → настройки → избранное → дневник → история: все эндпоинты
  вернули корректные ответы; расчёт дневника (150 г × 539 ккал/100 г = 808.5 ккал)
  подтверждён.
- CSRF-защита: POST без токена отклоняется (403).

---

## 15. Известные ограничения и непроверенные функции

- **Сканирование камерой** в реальном браузере не проверялось в
  автоматическом режиме (нет доступа к физической камере в среде разработки).
  Код реализован по документации html5-qrcode; ручной ввод и загрузка фото
  работают через тот же серверный API.
- Полнота данных зависит от Open Food Facts: некоторые продукты имеют
  неполный состав или пищевую ценность.
- Автоматический анализ носит **справочный характер**, не является
  медицинским заключением и не заменяет проверку упаковки и официальной
  сертификации (в частности, для халяль-режима).

---

## 16. Источники и лицензии данных

- Данные о продуктах: **Open Food Facts** — https://world.openfoodfacts.org
- База данных: лицензия **ODbL** (Open Database License).
- Содержимое (текст): **CC BY-SA 4.0**.
- Изображения: **CC BY-SA 4.0**.
- Иконки: **Lucide** (ISC License).
- Графики: **Chart.js** (MIT License).
- Сканирование: **html5-qrcode** (Apache-2.0 / MIT).

Ссылки на источник и лицензии приведены в подвале сайта.

---

## 17. Деплой на Render

Проект подготовлен к хостингу на [Render](https://render.com): PostgreSQL, WhiteNoise для
статики и Gunicorn в качестве WSGI-сервера.

### Что уже готово в репозитории

- `render.yaml` — манифест Render (веб-сервис + база PostgreSQL, free-план, регион Frankfurt).
- `build.sh` — установка зависимостей и `collectstatic`.
- `Procfile` — команда запуска для ручной настройки сервиса.
- `requirements.txt` — включает `gunicorn`, `whitenoise`, `dj-database-url`, `psycopg[binary]`.

### Пошагово

1. **Установить git и создать репозиторий на GitHub.**
   ```bash
   git init
   git add .
   git commit -m "FoodLens: initial commit"
   git branch -M main
   git remote add origin https://github.com/<USER>/<REPO>.git
   git push -u origin main
   ```

2. **Создать сервис на Render.**
   - Зайти на https://dashboard.render.com → **New** → **Blueprint**.
   - Подключить GitHub-репозиторий. Render сам прочитает `render.yaml`
     и создаст веб-сервис `foodlens` и базу `foodlens-db`.

3. **Задать `OFF_CONTACT_EMAIL`** в настройках сервиса (Environment) — ваш контактный
   email для запросов к Open Food Facts. Остальные переменные Render подставит сам:
   `DJANGO_SECRET_KEY` (генерируется), `DJANGO_DEBUG=False`, `DATABASE_URL` из базы.

4. **Создать администратора** (после первого успешного деплоя). В Render → сервис →
   вкладка **Shell**:
   ```bash
   python manage.py createsuperuser
   ```

Приложение будет доступно по адресу вида `https://foodlens.onrender.com`.

### Переменные окружения (production)

| Переменная | Назначение |
|---|---|
| `DJANGO_SECRET_KEY` | секретный ключ Django (генерируется Render) |
| `DJANGO_DEBUG` | `False` в production |
| `DJANGO_SECURE_SSL_REDIRECT` | `True` — перенаправлять на HTTPS |
| `DATABASE_URL` | строка подключения к PostgreSQL (из Render DB) |
| `OFF_CONTACT_EMAIL` | контактный email для Open Food Facts |

`ALLOWED_HOSTS` и `CSRF_TRUSTED_ORIGINS` заполняются автоматически из
`RENDER_EXTERNAL_HOSTNAME`, отдельно задавать не нужно.

### Примечания

- На **free-плане** Render сервис «засыпает» после ~15 минут простоя; первый запрос
  после пробуждения может занять до минуты.
- Бесплатная база PostgreSQL на Render удаляется через 90 дней — для долгого
  хостинга потребуется платный план.

