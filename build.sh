#!/usr/bin/env bash
# Скрипт сборки для Render. Выполняется на этапе build.
set -o errexit  # прервать при любой ошибке

# Установка зависимостей
pip install --upgrade pip
pip install -r requirements.txt

# Сбор статики (WhiteNoise будет отдавать её в production)
python manage.py collectstatic --no-input

# Примечание: миграции применяются отдельно (preDeployCommand в render.yaml),
# чтобы база была обновлена до переключения трафика на новую версию.
