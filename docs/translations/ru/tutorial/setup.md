# Запуск FastID

## Установка релиза через Compose

Опубликованные образы сейчас предназначены для Linux AMD64. Установите Docker с Compose, curl и OpenSSL. Запустите установщик в пустом каталоге, чтобы загрузить последний стабильный релиз с [GitHub Releases](https://github.com/everysoftware/fastid/releases/latest):

```bash
mkdir fastid && cd fastid
curl -fsSL https://github.com/everysoftware/fastid/releases/latest/download/install.sh | sh
# Review .env: public URL, administrator email and SMTP settings.
docker compose pull && docker compose up -d --wait
```

Чтобы установить конкретную версию или предварительный релиз (например, с суффиксом `-rc.1`), передайте тег аргументом: `curl -fsSL https://github.com/everysoftware/fastid/releases/latest/download/install.sh | sh -s -- v1.0.0`.

Установщик загружает `compose.yaml`, примеры окружения, скрипт инициализации ключей и `release.json`, проверяет `SHA256SUMS`, при первой установке создаёт секреты и ключи подписи. Существующие `.env` и ключи сохраняются при обновлениях. Compose содержит неизменяемые digest образов FastID и Playground: серверы не клонируют и не собирают исходники.

| Сервис | Локальный URL |
| --- | --- |
| Страницы аккаунта | `http://localhost:8012` |
| Администрирование | `http://localhost:8012/admin/` |
| Swagger UI | `http://localhost:8012/api/v1/docs` |
| Необязательный Playground | `http://localhost:8742` |

Используйте учётные данные администратора из `.env`. Вход администратора отделён от пользовательского аккаунта FastID. SMTP необязателен и отключён по умолчанию (`FASTID_SMTP_ENABLED=false`) в основном комплекте Compose; настройте SMTP-провайдера в `.env` или в панели администратора, если нужна отправка писем пользователям. Порты по умолчанию привязаны к loopback; разместите HTTPS reverse proxy перед FastID и задайте его канонический адрес в `FASTID_PUBLIC_URL`.

PostgreSQL и Redis используют постоянные именованные тома. Ключи подключаются из `certs/`; сохраняйте их резервные копии и не меняйте при перезапусках. Остановка: `docker compose down`; добавление `-v` удаляет тома базы. При запуске контейнер применяет миграции до обработки запросов.

## Необязательный OAuth Playground

Создайте OAuth-приложение в панели администратора и зарегистрируйте callback `http://localhost:8742/callback`. Затем:

```bash
cp .env.demo.example .env.demo
chmod 600 .env.demo
# Set FASTID_DEMO_CLIENT_ID and FASTID_DEMO_CLIENT_SECRET in .env.demo.
docker compose --profile playground up -d
```

Playground использует внутренний адрес Compose для серверных запросов, сохраняя публичные issuer и адреса браузера. Для удалённой установки обновите адреса провайдера и callback в `.env.demo` и зарегистрируйте точный публичный callback в FastID. Playground использует один рабочий процесс и хранит сессии в памяти; перезапуск очищает их.

## Обновление и версии

Сохраните резервные копии PostgreSQL, `.env`, `.env.demo` и `certs/`. В том же каталоге установки повторно запустите установщик (или передайте нужный тег через `sh -s -- vX.Y.Z`), прочитайте примечания к релизу, затем выполните `docker compose pull && docker compose up -d --wait`. Установщик заменяет файлы релиза и примеры окружения, сохраняя фактическую конфигурацию и ключи. Для отката миграций может потребоваться восстановление базы: замена образа сама по себе не отменяет миграцию.

Релизы используют `vMAJOR.MINOR.PATCH` с необязательными суффиксами предварительных релизов. Docker-теги `MAJOR.MINOR.PATCH` и `MAJOR.MINOR.PATCH-playground` версионированы; только стабильные релизы обновляют псевдонимы приложения `MAJOR`, `MAJOR.MINOR` и `latest`. Файлы релиза всегда используют digest образов. `release.json` фиксирует обе ссылки на образы и коммит исходников; `SHA256SUMS` покрывает загружаемые файлы.

## Разработка с Compose

Для разработки нужны исходники. Создайте локальные учётные данные и ключи тем же скриптом инициализации:

```bash
git clone https://github.com/everysoftware/fastid.git
cd fastid
cp packaging/env.example .env.example
sh packaging/generate-keys.sh
docker compose -f compose.yml -f compose-dev.yml up -d --build --wait
```

Конфигурация разработки собирает текущие исходники и подключает код, шаблоны и статические файлы. PostgreSQL доступен на `localhost:5412`, Redis - на `localhost:6312`, а также добавляется Mailpit (`http://localhost:8025`) с включённым SMTP для локальной проверки писем. Для установки опубликованных образов используйте комплект релиза.

## Запуск Python из исходников

Используйте Python 3.12+ и uv. Создайте ключи и `.env`, как описано выше, запустите зависимости и настройте локальный процесс на опубликованные порты:

```bash
uv sync --locked
docker compose -f compose.yml -f compose-dev.yml up -d postgres redis mailpit --wait
```

Добавьте в `.env.local`, подставив пароли из `.env`:

```dotenv
FASTID_DB_URL=postgresql+asyncpg://fastid:YOUR_POSTGRES_PASSWORD@localhost:5412/fastid
FASTID_REDIS_URL=redis://:YOUR_REDIS_PASSWORD@localhost:6312/0
FASTID_SMTP_ENABLED=true
FASTID_SMTP_HOST=localhost
FASTID_SMTP_PORT=1025
FASTID_PUBLIC_URL=http://localhost:8012
```

```bash
uv run --locked alembic upgrade head
uv run --locked uvicorn fastid.core.app:core_app --host localhost --port 8012 --reload
```

Запускайте из корня репозитория, чтобы относительные пути ключей, шаблонов и ресурсов разрешались правильно. Не запускайте одновременно приложение Compose на порту 8012.

## Дальнейшие шаги

[Создайте OAuth-приложение](get_started.md), настройте [внешних провайдеров](social.md) и [доставку уведомлений](notifications.md). Перед публичным запуском настройте канонический URL, секреты, политики оператора и жизненный цикл данных; см. [конфигурацию](configuration.md) и [безопасность](security.md).
