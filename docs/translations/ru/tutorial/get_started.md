# Подключение первого приложения

## Регистрация клиента

Войдите на `http://localhost:8012/admin/`, затем откройте **Settings → Apps → Create**. Задайте имя приложения. При вводе FastID предлагает slug для URL, транслитерируя кириллицу и убирая диакритику. Slug можно изменить вручную; очистка поля снова включает автоматические предложения. Slug должен быть уникальным.

Добавьте `http://localhost:8742/callback` как **Redirect URI** для демонстрации. **Add redirect URI** добавляет ещё один точный callback URL, кнопка удаления убирает строку. Сохраните и скопируйте созданные client ID и client secret.

При желании добавьте логотип, описание, главную страницу, политику конфиденциальности и условия использования. Они помогают пользователям узнать приложение на [экране согласия](oauth.md#consent). Храните client secret на сервере приложения.

## Интерактивная демонстрация

Из корня репозитория установите Python-зависимости и настройте демонстрацию:

```bash
uv sync --locked
cp examples/demo/.env.example .env.demo
chmod 600 .env.demo
```

Задайте `FASTID_DEMO_CLIENT_ID` и `FASTID_DEMO_CLIENT_SECRET` в `.env.demo`. Провайдер по умолчанию - `http://localhost:8012`, redirect URI - `http://localhost:8742/callback`.

```bash
uv run --locked uvicorn examples.demo.app:app --host localhost --port 8742
```

Откройте `http://localhost:8742` с тем же именем хоста, что и у callback. Без учётных данных демонстрация показывает инструкции настройки. После изменения конфигурации перезапустите процесс.

![Интерактивная демонстрация](../img/screenshots/demo.png)

Попробуйте следующие сценарии:

- Войдите только с `openid`: вернётся идентификатор без почты и имени.
- Запросите почту и имя, затем разрешите в FastID только почту. Сравните запрошенные и выданные scopes и userinfo.
- Откажите в согласии и изучите результат `access_denied`.
- Запросите и разрешите `offline_access`, затем обновите токены.
- Изучите проверенные claims ID token, получение JWKS и журнал активности сессии.

Демонстрация проверяет state, использует PKCE S256 и проверяет подпись ID token, issuer, audience и срок действия. Claims access и refresh token декодируются для диагностики; FastID проверяет эти токены при использовании. Токены и PKCE verifier остаются в памяти сервера; браузер хранит только непрозрачный идентификатор сессии. Используйте один рабочий процесс. Перезапуск очищает все сессии демонстрации. Выход из демонстрации очищает её сессию, но не отзывает токены и не завершает сессию FastID.

## Минимальные примеры

Настройте `.env.examples`:

```dotenv
FASTID_URL=http://localhost:8012
FASTID_CLIENT_ID=your-client-id
FASTID_CLIENT_SECRET=your-client-secret
FASTID_REDIRECT_URI=http://localhost:8000/callback
```

Зарегистрируйте в приложении этот точный callback и запустите один пример:

```bash
uv run --locked uvicorn examples.basic.httpx_client:app --port 8000
```

Для FastLink используйте `examples.basic.fastlink_client:app`. Откройте `http://localhost:8000/login`; callback возвращает userinfo в JSON. Оба примера проверяют state callback и используют PKCE. Пример HTTPX не устанавливает локальную идентичность из ID token. Полная демонстрация включает проверку ID token. Старые точки входа `examples/httpx.py` и `examples/fastlink.py` доступны по-прежнему.

Для собственного клиента изучите [контракт OAuth](oauth.md).
