# Локальные правила работы агента

## Язык, заметки, инфраструктура и проверки

- Все внутренние заметки, планы, спецификации, ADR и отчёты писать по-русски. Все сообщения коммитов, заголовки и описания Pull Request, комментарии в коде, docstring и технические сообщения писать по-английски. Публичный корневой `README.md` писать по-английски. Переводы интерфейса и документации сохранять на соответствующем языке локализации.
- Не коммитить в репозиторий серверные конфиги деплоя (Nginx, Compose продакшена, скрипты сервера), IP-адреса серверов и секреты инфраструктуры. Не упоминать персональную инфраструктуру владельца в коде, workflow, документации, коммитах и PR; использовать нейтральные имена параметров и секретов.
- `docs/` — документация продукта FastID, собираемая MkDocs. Не помещать туда планы, спецификации или другие рабочие материалы агента.
- При использовании Superpowers переопределять его стандартный путь `docs/superpowers/`: спецификации и планы сохранять в `notes/superpowers/specs/` и `notes/superpowers/plans/`.
- Принятые архитектурные решения фиксировать отдельно в `notes/adr/`, не оставлять единственную запись о решении в плане или артефакте Superpowers.
- В `notes/` FastID хранить только архитектуру IAM и связанные ADR. Методики benchmark, результаты, профили и анализ хранить в соседнем репозитории `fastid-benchmark/`.
- Перед каждым коммитом, push и созданием PR обязательны успешные проверки: `.venv/bin/mypy .`, полный `.venv/bin/pre-commit run --all-files` и тесты проекта (`.venv/bin/pytest . -m "not slow"`). Не обходить hooks через `--no-verify`, `SKIP` или отключение проверок.
- Любые изменения UI, шаблонов (`templates/`), стилей (`static/css/`) или фронтенда (пользовательских страниц и админ-панели) перед коммитом, push и созданием PR обязательно проверять и полировать с помощью скилла `impeccable` (аудит контраста, типографики, отступов, состояний фокуса и ошибок, светлой и тёмной тем, адаптивности и мобильных touch targets).

## Архитектура FastID и FastAPI Best Practices

Основано на [zhanymkanov/fastapi-best-practices](https://github.com/zhanymkanov/fastapi-best-practices/blob/master/AGENTS.md) и доменной архитектуре FastID.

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

### Жёсткие правила разделения слоёв

- **В файле сервиса (`*_service.py` / `use_cases.py`) хранится только сам класс сервиса/use-case.** Не помещать туда Pydantic DTO (они принадлежат `schemas.py`), глобальные константы (они принадлежат `constants.py` или `config.py`), зависимости `Annotated[..., Depends()]` (они принадлежат `dependencies.py`) и вспомогательные функции (они принадлежат `utils.py`).
- **Общение с базой данных — только через репозитории (`repositories.py`) и `SQLAlchemyUOW`.** Запрещено вызывать сырые методы SQLAlchemy (`uow.session.scalar`, `uow.session.execute`, `uow.session.add`, `uow.session.delete`, `uow.session.get` и т.д.) напрямую в сервисах, use-case или роутерах. Любые новые сущности обязаны иметь собственный репозиторий в `repositories.py` (наследник `SQLAlchemyRepository`) и свойство в `SQLAlchemyUOW` (`fastid/database/uow.py`).
- **Specification-first фильтрация:** при любой фильтрации всегда отдавать приоритет созданию отдельной `Specification` (наследник `ClauseSpecification` в `repositories.py`) и вызову методов `SQLAlchemyRepository` (`find`, `find_or_none`, `list_all`, `get_many`, `count`, `exists`, `delete_many`, `update_many`) вместо ручной генерации ORM query-builder запросов. Комбинировать спецификации через операторы `&`, `|`, `~`.
- **Кросс-доменные импорты** — всегда явные, без `import *`.
- **SQL-first, Pydantic-second:** фильтрация, подсчёт (`count`), сортировка и соединения выполняются в SQL через методы репозиториев и спецификации, а Pydantic используется для валидации входов/выходов, не для трансформации коллекций в Python.

### FastAPI, Pydantic, Async, БД и тесты

- **Async vs Sync маршруты:** для `await`-I/O использовать `async def`; блокирующий I/O или тяжёлый CPU-код (например, хэширование паролей) никогда не выполнять напрямую в event loop — выносить через `anyio.to_thread.run_sync` / `run_in_threadpool`.
- **Зависимости:** использовать современный синтаксис `Annotated[T, Depends(...)]` вместо `param = Depends(...)`; валидировать сущности внутри зависимостей и переиспользовать их цепочками.
- **Pydantic v2:** использовать встроенные валидаторы (`Field`, `StrEnum`, `EmailStr`, `AnyUrl`), `@field_serializer` вместо устаревшего `json_encoders`, и `pydantic-settings` с доменными `BaseSettings`. Не совмещать противоречивые `Field(ge=..., default=None)`.
- **JWT:** использовать `PyJWT` (не `python-jose`).
- **SQLAlchemy 2.0 async и Alembic:** единое именование (`lower_case_snake`, суффикс `_at` для `datetime`, согласованные имена FK и индексов по `POSTGRES_INDEXES_NAMING_CONVENTION`). Миграции должны быть статическими, обратимыми (`upgrade` / `downgrade`) и проходить `tests/db/test_up_to_date.py`.
- **BackgroundTasks:** использовать только для коротких (<1 с) fire-and-forget задач внутри процесса (отправка писем, вебхуков), не требующих гарантированных ретраев.
- **Тесты:** использовать `httpx.AsyncClient` с `ASGITransport` и `app.dependency_overrides` вместо monkeypatch внутренних деталей.
