# Справочник конфигурации

FastID читает `.env`, затем `.env.local`, вместе с переменными окружения. Переменные окружения имеют приоритет; `.env.local` переопределяет `.env`. При относительных путях запускайте процесс из корня репозитория. Большинство настроек имеет префикс `FASTID_`; вложенные группы используют дополнительные префиксы ниже. Списки и словари задаются в JSON.

Эксплуатационные runtime-настройки — включая `FASTID_PUBLIC_URL`, `FASTID_BEHIND_PROXY`, политики аутентификации, ограничение частоты запросов, брендинг, правовые сведения, доставку SMTP/Telegram и параметры вебхуков — можно также просматривать и менять на лету в **Admin → Settings → System Settings** (`/admin/system-settings`) без перезапуска сервера. Настройки запуска (URL БД и Redis, ключи JWT, пути монтирования маршрутов, учётные данные админки и CORS) задаются только через переменные окружения.

## Основные настройки и секреты

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `FASTID_ENV` | `prod` | Метка окружения: `local`, `test`, `dev`, `prod` |
| `FASTID_DEBUG` | `false` | Режим отладки |
| `FASTID_BEHIND_PROXY` | `true` | Обработка заголовков прокси |
| `FASTID_PUBLIC_URL` | не задано | Канонический внешний базовый HTTP(S) URL с необязательным префиксом пути; без query и fragment |
| `FASTID_API_PATH` | `/api/v1` | Путь подключения API |
| `FASTID_ADMIN_PATH` | `/admin` | Путь панели администратора |
| `FASTID_FRONTEND_PATH` | пусто | Путь интерфейса аккаунта |
| `FASTID_DEFAULT_LOCALE` | `en` | Язык интерфейса по умолчанию (`en`, `ru`) |
| `FASTID_ADMIN_EMAIL` | `admin@fastid.com` | Имя входа в панель |
| `FASTID_ADMIN_PASSWORD` | не задано | Пароль панели администратора и начального суперпользователя; обязателен для входа в `/admin` и автосоздания суперпользователя |
| `FASTID_JWT_KEY` | `certs/secret.key` | Файл секрета HMAC/сессии |
| `FASTID_JWT_PRIVATE_KEY` | `certs/jwt-private.pem` | RSA-ключ подписи ID token |
| `FASTID_JWT_PUBLIC_KEY` | `certs/jwt-public.pem` | Соответствующий открытый RSA-ключ для JWKS |
| `FASTID_JWT_ALGORITHM` | `HS256` | Алгоритм access/refresh/verification token |
| `FASTID_JWT_ID_ALGORITHM` | `RS256` | Алгоритм ID token; discovery объявляет RS256 |
| `FASTID_JWT_ACCESS_EXPIRES_IN` | `3600` | Срок жизни access token, секунды |
| `FASTID_JWT_REFRESH_EXPIRES_IN` | `43200` | Срок жизни refresh token, секунды (12 часов) |
| `FASTID_JWT_VERIFY_TOKEN_EXPIRES_IN` | `300` | Срок жизни verification token, секунды |
| `FASTID_AUTHORIZATION_CODE_EXPIRES_IN` | `300` | Срок жизни кода авторизации, секунды |
| `FASTID_VERIFICATION_CODE_EXPIRES_IN` | `300` | Срок жизни OTP, секунды |
| `FASTID_APP_EXPIRES_IN_SECONDS` | `60` | Срок жизни кеша клиента приложения |

Указанный срок refresh token - фактическое значение кода по умолчанию (`30 * 24 * 60` секунд). Задайте его явно, если политика требует другую длительность.

По умолчанию хеширование паролей использует Argon2 с совместимостью bcrypt. Настройки: `FASTID_HASH_DEFAULT`, `FASTID_HASH_SCHEMAS`, `FASTID_ARGON2_TIME_COST` (`2`), `FASTID_ARGON2_MEMORY_COST` (`19456` KiB), `FASTID_ARGON2_PARALLELISM` (`1`), `FASTID_ARGON2_SALT_LEN` (`16`) и `FASTID_ARGON2_HASH_LEN` (`32`).

## PostgreSQL и Redis

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `FASTID_DB_URL` | обязательно | Асинхронный SQLAlchemy URL, обычно `postgresql+asyncpg://...` |
| `FASTID_DB_ECHO` | `false` | Вывод SQL |
| `FASTID_DB_POOL_SIZE` | `20` | Запрошенное число подключений базы на рабочий процесс |
| `FASTID_DB_MAX_OVERFLOW` | `0` | Запрошенный overflow на рабочий процесс |
| `FASTID_DB_CONNECTION_BUDGET` | `100` | Общий бюджет подключений процессов |
| `FASTID_DB_WORKERS` | `1` | Число рабочих процессов; также читает `FASTID_GUNICORN_WORKERS` |
| `FASTID_DB_POOL_RECYCLE` | `3600` | Возраст переподключения, секунды |
| `FASTID_DB_POOL_TIMEOUT` | `30` | Ожидание подключения из пула, секунды |
| `FASTID_DB_POOL_PRE_PING` | `true` | Проверять подключение перед использованием |
| `FASTID_DB_CONNECT_TIMEOUT` | `10` | Таймаут подключения asyncpg, секунды |
| `FASTID_DB_COMMAND_TIMEOUT` | `60` | Таймаут команды asyncpg, секунды |
| `FASTID_REDIS_URL` | локальная заглушка | Redis URL с учётными данными; задайте явно |
| `FASTID_REDIS_MAJOR_KEY` | имя сервиса из оформления | Пространство ключей Redis |
| `FASTID_REDIS_POOL_SIZE` | `20` | Подключений на процесс |
| `FASTID_REDIS_POOL_TIMEOUT` | `5` | Ожидание пула, секунды |
| `FASTID_REDIS_SOCKET_TIMEOUT` | `5` | Таймаут сокета, секунды |
| `FASTID_REDIS_SOCKET_CONNECT_TIMEOUT` | `5` | Таймаут подключения, секунды |
| `FASTID_REDIS_HEALTH_CHECK_INTERVAL` | `30` | Интервал проверки подключения, секунды |

Пулы базы ограничивают каждый рабочий процесс его долей общего бюджета подключений. Entrypoint контейнера передаёт в расчёт разрешённое число процессов Gunicorn. Оставляйте запас для миграций и других клиентов базы. Пулы Redis создаются на процесс; общего бюджета подключений Redis нет. `FASTID_REDIS_SOCKET_KEEPALIVE` и `FASTID_REDIS_RETRY_ON_TIMEOUT` по умолчанию равны `true`.

Базовый Compose принимает `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, необязательные `POSTGRES_USER`/`POSTGRES_DB` (оба `fastid`) и необязательные переопределения URL. Внутренние URL сервисов строятся автоматически.

## Ограничение частоты запросов (Rate Limiting)

Все параметры ограничения частоты запросов можно задать через переменные окружения или изменить на лету в **Admin → Settings → System Settings**.

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `FASTID_RATE_LIMIT_ENABLED` | `true` (`false` в `test`) | Включить ограничение частоты запросов на базе Redis для эндпоинтов auth и OTP |
| `FASTID_RATE_LIMIT_WINDOW_SECONDS` | `60` | Длительность скользящего окна в секундах (`10`–`3600`) |
| `FASTID_RATE_LIMIT_REGISTER_MAX` | `5` | Максимум попыток регистрации на IP или email за окно |
| `FASTID_RATE_LIMIT_LOGIN_MAX` | `10` | Максимум попыток входа (пароль, passkey, MFA) на IP или аккаунт за окно |
| `FASTID_RATE_LIMIT_OTP_MAX` | `5` | Максимум запросов отправки/проверки OTP на IP или контакт за окно |
| `FASTID_RATE_LIMIT_TOKEN_MAX` | `30` | Максимум запросов к OAuth `/api/v1/token` на IP за окно |

## Другие настройки

| Группа | Переменные и документация |
| --- | --- |
| SMTP | `FASTID_SMTP_ENABLED`, `FASTID_SMTP_HOST`, `FASTID_SMTP_PORT`, `FASTID_SMTP_SSL`, `FASTID_SMTP_AUTH`, `FASTID_SMTP_USERNAME`, `FASTID_SMTP_PASSWORD`, `FASTID_SMTP_FROM_EMAIL`; [уведомления](notifications.md) |
| Доставка Telegram | `FASTID_TELEGRAM_NOTIFICATION_ENABLED`, `FASTID_TELEGRAM_BOT_TOKEN`; [уведомления](notifications.md) |
| Приоритет контактов | `FASTID_CONTACT_PRIORITY`, по умолчанию `{"telegram":0,"email":1}` |
| API CORS | `FASTID_CORS_ORIGINS`, по умолчанию `["*"]`; `FASTID_CORS_ORIGIN_REGEX`, по умолчанию не задано |
| Оформление | `FASTID_BRANDING_*`; [оформление](customization.md) |
| Правовые сведения | `FASTID_LEGAL_*`; [политики](customization.md#terms-and-privacy) |
| Телеметрия | `FASTID_METRICS_ENABLED`, `FASTID_TRACING_ENABLED`, `FASTID_OTLP_ENDPOINT`, `FASTID_BRANDING_SERVICE_NAME`, `FASTID_ENVIRONMENT`; [наблюдаемость](observability.md) |
| Вебхуки | `FASTID_WEBHOOK_*`; [вебхуки](webhooks.md) |

Учётные данные внешних провайдеров сохраняются в базе через панель администратора, а не читаются из переменных окружения.

## Процесс контейнера

Production entrypoint поддерживает `FASTID_GUNICORN_WORKERS` (число CPU по умолчанию), `FASTID_GUNICORN_APP` (`fastid.core.app:core_app`), `FASTID_GUNICORN_WORKER_CLASS`, `FASTID_GUNICORN_BIND` (`0.0.0.0:8000`), `FASTID_GUNICORN_WORKER_CONNECTIONS` (`1000`), `FASTID_GUNICORN_BACKLOG` (`4096`), `FASTID_GUNICORN_TIMEOUT` (`120`), `FASTID_GUNICORN_GRACEFUL_TIMEOUT` (`30`), `FASTID_GUNICORN_KEEP_ALIVE` (`30`), `FASTID_GUNICORN_MAX_REQUESTS` (`10000`) и `FASTID_GUNICORN_MAX_REQUESTS_JITTER` (`2000`). Таймауты заданы в секундах.

Entrypoint разработки использует `FASTID_UVICORN_APP`, `FASTID_UVICORN_HOST`, `FASTID_UVICORN_PORT` и `FASTID_UVICORN_RELOAD` (по умолчанию: основное приложение, `0.0.0.0`, `8000`, `1`). Они управляют процессом контейнера; ручной запуск Uvicorn использует аргументы CLI.
