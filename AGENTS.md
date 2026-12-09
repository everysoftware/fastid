# Локальные правила работы агента

## Язык, заметки, инфраструктура и проверки

- Все внутренние заметки, планы, спецификации, ADR и отчёты писать по-русски. Все сообщения коммитов, заголовки и описания Pull Request, комментарии в коде, docstring и технические сообщения писать по-английски. Публичный корневой `README.md` писать по-английски. Переводы интерфейса и документации сохранять на соответствующем языке локализации.
- Не коммитить в репозиторий серверные конфиги деплоя (Nginx, Compose продакшена, скрипты сервера), IP-адреса серверов и секреты инфраструктуры. Не упоминать персональную инфраструктуру владельца в коде, workflow, документации, коммитах и PR; использовать нейтральные имена параметров и секретов.
- `docs/` — документация продукта FastID, собираемая MkDocs. Не помещать туда планы, спецификации или другие рабочие материалы агента.
- **Обязательное обновление продуктовой документации (`docs/`):** при добавлении или изменении пользовательских возможностей, API-эндпоинтов, настроек (`ENV` / runtime System Settings), разделов админ-панели, OAuth/OIDC-поведения или модели безопасности обязательно обновлять соответствующие страницы в **обоих языках** — `docs/docs/` (EN) и `docs/translations/ru/` (RU) (а при добавлении новых страниц также `docs/mkdocs.yml` и `docs/mkdocs.ru.yml`) в том же PR до коммита и создания Pull Request. Не оставлять в документации устаревшие утверждения, противоречащие текущей реализации. При изменении `docs/` проверять строгую сборку обеих локалей (`mkdocs build --strict`).
- **Обязательное обновление переводов (`fastid/locales/ru.json`):** при любом добавлении или изменении пользовательских строк интерфейса, шаблонов (`templates/`), `SettingDefinition` (label/description/section), `column_labels` / `name` в админ-панели или вызовов `_()` / `translate()` обязательно обновлять русские переводы в `fastid/locales/ru.json` в том же PR и проверять полноту переводов тестом `tests/unit/test_i18n_completeness.py`.
- При использовании Superpowers переопределять его стандартный путь `docs/superpowers/`: спецификации и планы сохранять в `notes/superpowers/specs/` и `notes/superpowers/plans/`.
- Принятые архитектурные решения фиксировать отдельно в `notes/adr/`, не оставлять единственную запись о решении в плане или артефакте Superpowers.
- В `notes/` FastID хранить только архитектуру IAM и связанные ADR. Методики benchmark, результаты, профили и анализ хранить в соседнем репозитории `fastid-benchmark/`.
- При добавлении/изменении доменов, конфигураций `BaseSettings` или междоменных зависимостей обновлять архитектурную схему командой `.venv/bin/python scripts/generate_architecture_docs.py` и проверять соблюдение SRP через `.venv/bin/python scripts/generate_architecture_docs.py --check-srp`.
- Перед каждым коммитом, push и созданием PR обязательны успешные проверки: `.venv/bin/mypy .`, полный `.venv/bin/pre-commit run --all-files` и тесты проекта (`.venv/bin/pytest . -m "not slow"`). Не обходить hooks через `--no-verify`, `SKIP` или отключение проверок.
- Любые изменения UI, шаблонов (`templates/`), стилей (`static/css/`) или фронтенда (пользовательских страниц и админ-панели) перед коммитом, push и созданием PR обязательно проверять и полировать с помощью скилла `impeccable` (аудит контраста, типографики, отступов, состояний фокуса и ошибок, светлой и тёмной тем, адаптивности и мобильных touch targets).

## Архитектура FastID и FastAPI Best Practices

Основано на [zhanymkanov/fastapi-best-practices](https://github.com/zhanymkanov/fastapi-best-practices/blob/master/AGENTS.md), [Kludex/fastapi-tips](https://github.com/Kludex/fastapi-tips) и доменной архитектуре FastID.

### Доменная структура модулей

Код организуется по доменам (`fastid/{domain}/`), а не по типам файлов. Каждый файл внутри домена имеет строго одну зону ответственности:

```
fastid/{domain}/
├── router.py        # API endpoints (FastAPI APIRouter)
├── schemas.py       # Только Pydantic DTO / схемы запросов и ответов
├── models.py        # Только SQLAlchemy ORM модели
├── repositories.py  # Репозитории (SQLAlchemyRepository) и Specification
├── use_cases.py / *_service.py  # Только классы бизнес-логики (сервисы / use cases)
├── dependencies.py  # FastAPI-зависимости (Annotated[T, Depends(...)])
├── config.py        # Доменные BaseSettings (pydantic-settings)
├── constants.py     # Неизменяемые константы и коды домена
├── exceptions.py    # Доменные исключения
└── utils.py         # Вспомогательные функции домена
```

### Жёсткие правила разделения слоёв и структуры модулей

- **Одна ответственность на файл (primary vs exceptions vs dependencies vs helpers — БЕЗ ИСКЛЮЧЕНИЙ):**
  - Каждый основной модуль домена (сервисы `*_service.py` / `use_cases.py`, роутеры `router.py`, админ-представления `admin/views/*.py`, HTTP-клиенты, репозитории `repositories.py`, схемы `schemas.py`, инфраструктурные абстракции вроде `rate_limit.py` / `manager.py`) обязан содержать **только** свою основную сущность.
  - **Исключения (`*Error` / `Exception` / `ClientError`)** разрешается объявлять **исключительно** в `exceptions.py` соответствующего домена — никогда внутри сервиса, роутера, view, клиента, репозитория или абстракции.
  - **FastAPI-зависимости (`Annotated[..., Depends(...)]`, `*Dep`, функции-провайдеры для `Depends`)** разрешается объявлять **исключительно** в `dependencies.py` соответствующего домена.
  - **Схемы и dataclass-состояния** выносятся в `schemas.py`, **вспомогательные функции** (парсинг форм/заголовков/IP, форматирование, валидаторы, рендеринг/санитизация, CSRF-хелперы) — в `utils.py`, **константы** — в `constants.py`, **настройки** — в `config.py`. Перед коммитом обязательно проверять, что ни один новый или изменённый файл не нарушает эту раскладку.
- **Публичный API всегда сверху (`public-first`):** в каждом модуле и классе публичные классы, функции и методы располагаются в начале файла/класса, а защищённые/приватные (`_method`, `_helper`) — ниже. Разработчик, открывая файл, должен сразу видеть публичный интерфейс модуля.
- **Тонкие эндпоинты и протокольно-независимые сервисы:**
  - Тела эндпоинтов в `router.py` должны быть максимально лаконичными: принять валидированный ввод через зависимости/схемы, вызвать use-case и вернуть ответ. Повторяющуюся транспортную логику выносить в интерфейсные примитивы, зависимости и хелперы (`dependencies.py`, `utils.py`, `transport.py`).
  - Сервисы и use-case должны оставаться независимыми от HTTP-протокола насколько возможно: не парсить в них сырые HTTP-заголовки, не выставлять cookies и не конструировать HTTP-ответы/редиректы внутри бизнес-логики.
- **Общение с базой данных — только через репозитории (`repositories.py`) и `SQLAlchemyUOW`.** Запрещено вызывать сырые методы SQLAlchemy (`uow.session.scalar`, `uow.session.execute`, `uow.session.add`, `uow.session.delete`, `uow.session.get` и т.д.) напрямую в сервисах, use-case или роутерах. Любые новые сущности обязаны иметь собственный репозиторий в `repositories.py` (наследник `SQLAlchemyRepository`) и свойство в `SQLAlchemyUOW` (`fastid/database/uow.py`).
- **Specification-first фильтрация:** при любой фильтрации всегда отдавать приоритет созданию отдельной `Specification` (наследник `ClauseSpecification` в `repositories.py`) и вызову методов `SQLAlchemyRepository` (`find`, `find_or_none`, `list_all`, `get_many`, `count`, `exists`, `delete_many`, `update_many`) вместо ручной генерации ORM query-builder запросов. Комбинировать спецификации через операторы `&`, `|`, `~`.
- **Кросс-доменные импорты** — всегда явные, без `import *`.
- **SQL-first, Pydantic-second:** фильтрация, подсчёт (`count`), сортировка и соединения выполняются в SQL через методы репозиториев и спецификации, а Pydantic используется для валидации входов/выходов, не для трансформации коллекций в Python.

### FastAPI, Pydantic, Async, БД и тесты (вкл. FastAPI Tips)

- **Uvicorn performance (`uvloop` + `httptools`):** в продакшен-зависимостях использовать `uvloop` (с маркером `sys_platform != 'win32'`) и `httptools` для максимальной производительности event loop и HTTP-парсера.
- **Async vs Sync маршруты и зависимости:** отдавать приоритет `async def` как для маршрутов, так и для лёгких FastAPI-зависимостей — обычные `def` маршруты и `def` зависимости выполняются в thread pool (`run_in_threadpool` / `anyio.to_thread.run_sync`, по умолчанию всего 40 потоков), что создаёт накладные расходы и риск исчерпания пула. При необходимости размер пула настраивается в `lifespan` через `anyio.to_thread.current_default_thread_limiter().total_tokens`. Блокирующий I/O и тяжёлый CPU-код (например, хэширование паролей) никогда не выполнять в event loop — явно выносить через `anyio.to_thread.run_sync`.
- **Pure ASGI Middleware вместо `BaseHTTPMiddleware`:** для нового middleware предпочитать Pure ASGI middleware вместо `BaseHTTPMiddleware` и `@app.middleware("http")`, чтобы избегать накладных расходов и проблем со стримингом/контекстом.
- **Lifespan State вместо `app.state`:** объекты жизненного цикла (HTTP-клиенты, пулы и т.п.) предпочтительно передавать через ASGI Lifespan State (`yield {"client": ...}` с доступом через `request.state`) вместо мутации `app.state`.
- **WebSockets:** использовать `async for data in websocket.iter_text()` (или `iter_bytes`/`iter_json`) вместо `while True`, а при необходимости освобождения ресурсов корректно обрабатывать `WebSocketDisconnect`.
- **Отладка блокировок event loop:** использовать `PYTHONASYNCIODEBUG=1` при локальном профилировании для выявления корутин, блокирующих event loop дольше 100 мс.
- **Зависимости:** использовать современный синтаксис `Annotated[T, Depends(...)]` вместо `param = Depends(...)`; валидировать сущности внутри зависимостей и переиспользовать их цепочками.
- **Pydantic v2:** использовать встроенные валидаторы (`Field`, `StrEnum`, `EmailStr`, `AnyUrl`), `@field_serializer` вместо устаревшего `json_encoders`, и `pydantic-settings` с доменными `BaseSettings`. Не совмещать противоречивые `Field(ge=..., default=None)`.
- **JWT:** использовать `PyJWT` (не `python-jose`).
- **SQLAlchemy 2.0 async и Alembic:** единое именование (`lower_case_snake`, суффикс `_at` для `datetime`, согласованные имена FK и индексов по `POSTGRES_INDEXES_NAMING_CONVENTION`). Миграции должны быть статическими, обратимыми (`upgrade` / `downgrade`) и проходить `tests/db/test_up_to_date.py`.
- **BackgroundTasks:** использовать только для коротких (<1 с) fire-and-forget задач внутри процесса (отправка писем, вебхуков), не требующих гарантированных ретраев.
- **Тесты:** использовать `httpx.AsyncClient` с `ASGITransport` (и `asgi-lifespan` / `LifespanManager` при необходимости событий `lifespan`) вместо синхронного `TestClient`, и `app.dependency_overrides` вместо monkeypatch внутренних деталей. Для новых асинхронных тестов учитывать возможность `pytest.mark.anyio` (с фикстурой `anyio_backend = "asyncio"`), сохраняя единообразие с существующей конфигурацией pytest проекта.
