# Примеры FastID

| Каталог | Назначение | Запуск из корня репозитория |
| --- | --- | --- |
| `demo/` | Полное интерактивное демо OAuth/OIDC | `.venv/bin/uvicorn examples.demo.app:app --host localhost --port 8742` |
| `basic/httpx_client.py` | Короткий пример Authorization Code + PKCE через HTTPX | `.venv/bin/uvicorn examples.basic.httpx_client:app --port 8000` |
| `basic/fastlink_client.py` | Интеграция через библиотеку FastLink | `.venv/bin/uvicorn examples.basic.fastlink_client:app --port 8000` |

Примеры запускаются по одному: они используют один порт и callback. Старые `examples/httpx.py`, `examples/fastlink.py` и `examples/config.py` оставлены как совместимые точки входа. Установка зависимостей - штатная для репозитория, `uv sync --locked` (FastLink входит в dev-группу).

## Интерактивное демо

1. Запустите FastID на `http://localhost:8012` и создайте приложение в [админке](http://localhost:8012/admin/app/create). Redirect URI: **`http://localhost:8742/callback`**.
2. Скопируйте конфигурацию и задайте выданные credentials:

   ```bash
   cp examples/demo/.env.example .env.demo
   chmod 600 .env.demo
   ```

   Заполните `FASTID_DEMO_CLIENT_ID` и `FASTID_DEMO_CLIENT_SECRET`. `.env.demo` игнорируется Git. Не используйте credentials боевого приложения.

3. Запустите из корня репозитория:

   ```bash
   .venv/bin/uvicorn examples.demo.app:app --host localhost --port 8742
   ```

4. Откройте **http://localhost:8742**. Используйте именно `localhost`, а не `127.0.0.1`: cookie браузера должна вернуться на тот же hostname. Демо и FastID имеют разные имена cookie.

Без credentials демо запускается и показывает инструкцию подключения. После изменения `.env.demo` перезапустите демо. Для удалённого FastID используйте HTTPS и настройте его public URL так, чтобы discovery issuer совпадал с `FASTID_DEMO_PROVIDER_URL`. Все endpoints discovery должны иметь тот же origin.

### Что показать

- **Базовый вход:** не выбирайте дополнительные права. Демо получает идентификатор без email и имени.
- **Согласие:** запросите email и имя, затем разрешите только email на экране FastID. Сравните запрошенные и предоставленные scopes и ответ userinfo.
- **Отказ:** нажмите «Deny» на экране FastID. Демо объяснит результат и предложит повторить вход.
- **Фоновый доступ:** запросите и разрешите `offline_access`, затем нажмите «Обновить токены». Ограничения прав сохранятся.
- **Токены:** вкладка «Токены» показывает сроки и claims. ID token проверяется криптографически по JWKS: подпись RS256, issuer, audience, обязательные claims и срок действия. Access/refresh claims только декодируются для демонстрации; их валидность проверяет API FastID.
- **Discovery:** изучите настоящий документ обнаружения endpoints и журнал действий.
- **Выход:** очищает серверную сессию демо. Сессия FastID остаётся, ранее выданные токены не отзываются.

Регистрация, восстановление пароля и вход через настроенных внешних провайдеров доступны на стороне FastID при авторизации. Демо не дублирует админку и не запрашивает изменение аккаунта.

### Устройство и ограничения

`config.py` - отдельная конфигурация клиента; `oauth.py` - discovery, PKCE, обмен, refresh и проверка ID token; `sessions.py` - серверные сессии; `app.py` - маршруты; `templates/` и `static/` - интерфейс.

В cookie хранится случайный ID сессии, токены и verifier остаются на сервере. POST защищены CSRF, callback state одноразовый и действует 10 минут. При входе ID сессии меняется. Локальная сессия живёт час, максимум 512 сессий на процесс. Перезапуск очищает все сессии. Для production нужны общее хранилище, HTTPS и политика управления/отзыва токенов. Запускайте **один worker**. Не публикуйте эту диагностическую страницу с реальными токенами в общий доступ.

## Минимальные примеры

Настройки читаются из `.env.examples` и `.env.local` (или переменных окружения):

```dotenv
FASTID_URL=http://localhost:8012
FASTID_CLIENT_ID=your-client-id
FASTID_CLIENT_SECRET=your-client-secret
FASTID_REDIRECT_URI=http://localhost:8000/callback
```

Откройте `http://localhost:8000/login`. HTTPX-пример показывает обмен кода с PKCE и возвращает JSON userinfo. Он не использует ID token для установления локальной идентичности. FastLink-пример демонстрирует API сторонней библиотеки; его поведение зависит от установленной версии FastLink. Полноценная проверяемая реализация в этом репозитории - `demo/`.

## Оформление приложения в FastID

В админке Apps и API создания/обновления приложения доступны `logo_url`, `description`, `homepage_url`, `privacy_policy_url` и `terms_of_service_url`. Поля необязательны. Для локального Playground можно указать `/static/apps/playground.svg`; его копия используется в демо. Изображение и описание показываются при согласии, ссылки на сайт и документы - только при заполнении. Поддерживаются HTTP(S) URL и пути от корня FastID. Client secret в эти страницы не передаётся.

### Навигация Playground

«Подключение» содержит только выбор прав и начало входа. После согласия открывается «Аккаунт» с результатом; JSON userinfo, детали проверки и сравнение scopes раскрываются по запросу. «Токены» содержит access/ID/refresh token и обновление. «Диагностика» содержит сворачиваемые параметры/Discovery и журнал сессии. Разделы рендерятся отдельно на сервере (`?view=...`) и работают без JavaScript; токены не включаются в HTML остальных вкладок. Сообщения об ошибках не сохраняются после просмотра.
