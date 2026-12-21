# OAuth и OpenID Connect

## Конечные точки

Локальный issuer по умолчанию - `http://localhost:8012`. Задайте в `FASTID_PUBLIC_URL` канонический внешний URL, чтобы токены и discovery использовали один адрес.

| Назначение | Путь по умолчанию |
| --- | --- |
| Авторизация и согласие в браузере | `/authorize` |
| Обмен токенов | `/api/v1/token` |
| Интроспекция токенов (RFC 7662) | `/api/v1/introspect` |
| Информация о пользователе | `/api/v1/userinfo` |
| Discovery | `/.well-known/openid-configuration` |
| Открытые ключи ID token | `/.well-known/jwks.json` |

Discovery объявляет `code`, grants Authorization Code и Refresh Token, публичные идентификаторы субъектов и ID token RS256. Читайте актуальные метаданные вместо жёстко заданных имён хостов. FastID реализует эти функции OIDC; документация не заявляет о сертификации соответствия.

## Поток Authorization Code

1. Зарегистрируйте клиента и его точный callback URL в **Admin → Settings → Apps**. Несколько redirect URI разделяются `;`; шаблоны с wildcard не поддерживаются.
2. Создайте непредсказуемый `state`, связанный с сессией, и PKCE verifier. Вычислите challenge SHA-256 в base64url без заполнения.
3. Перенаправьте браузер на `/authorize` с `response_type=code`, `client_id`, `redirect_uri`, `scope`, `state`, `code_challenge` и `code_challenge_method=S256`.
4. Пользователь входит и подтверждает выбранные разрешения либо отклоняет запрос.
5. Проверьте `state` callback до использования кода или обработки ошибки. Обменяйте успешный код с сервера приложения.
6. Используйте access token для userinfo. Проверьте ID token, прежде чем полагаться на содержащиеся в нём данные идентичности.

Пример URL авторизации; клиент должен выполнить URL-кодирование значений:

```text
http://localhost:8012/authorize?response_type=code&client_id=CLIENT_ID&redirect_uri=http%3A%2F%2Flocalhost%3A8742%2Fcallback&scope=openid%20email%20name&state=RANDOM_STATE&code_challenge=PKCE_CHALLENGE&code_challenge_method=S256
```

Обмен с кодированием формы:

```bash
curl --request POST http://localhost:8012/api/v1/token \
  --data-urlencode grant_type=authorization_code \
  --data-urlencode client_id=CLIENT_ID \
  --data-urlencode client_secret=CLIENT_SECRET \
  --data-urlencode code=AUTHORIZATION_CODE \
  --data-urlencode redirect_uri=http://localhost:8742/callback \
  --data-urlencode code_verifier=ORIGINAL_PKCE_VERIFIER
```

`redirect_uri` должен совпадать со значением запроса авторизации. Коды одноразовые и по умолчанию действуют 300 секунд. PKCE поддерживает **S256**, но не `plain`; verifier должен содержать 43–128 допустимых символов. В текущем серверном контракте PKCE необязателен, однако включённые клиенты его используют. Он не заменяет аутентификацию клиента: реализация по-прежнему требует `client_id` и `client_secret` при обмене кода.

## Согласие { #consent }

![Согласие](../img/screenshots/consent.png)

FastID показывает имя приложения, необязательные логотип и описание, адрес callback и настроенные ссылки на сайт и политики. Согласие запрашивается после входа. Стандартные разрешения профиля (`email`, `name`) включены по умолчанию и могут быть сняты пользователем; `offline_access` по умолчанию выключено. Запрошенный `openid` остаётся частью подтверждения. Отказ возвращает `error=access_denied` и исходный `state` на зарегистрированный callback.

Подтверждение согласия связано с сессией браузера, пользователем и кешированным запросом, защищено одноразовым CSRF-значением и действует десять минут. FastID не предоставляет постоянное запоминание согласия или страницу отзыва разрешений приложений.

## Scopes и возвращаемые данные

Браузерная авторизация принимает только следующие scopes:

| Scope | Значение |
| --- | --- |
| `openid` | Выпустить ID token с идентификатором пользователя в `sub` |
| `email` | Передать почту и состояние её подтверждения |
| `name` | Передать поля имени |
| `offline_access` | Выпустить refresh token |

Используйте `name`, а не `profile`. Браузерная авторизация не принимает `admin`. Всегда читайте `scope` из ответа с токенами: пользователь мог отклонить запрошенные разрешения.

Для делегированных токенов userinfo всегда возвращает `sub`, `id`, `roles` и `permissions` (вычисленные для клиентского приложения токена и глобальных назначений). При `name` добавляются `first_name` и `last_name`, при `email` - `email` и `is_verified`. Эти имена полей следуют API FastID, а не стандартным именам claims OIDC для почты и имени. Access-токены также содержат claims `roles` и `permissions` для авторизации в клиентских сервисах. ID token использует `name`, `given_name`, `family_name`, `email` и `email_verified`, ограниченные выданными scopes. Аватары через этот OAuth-поток не передаются.

```bash
curl http://localhost:8012/api/v1/userinfo \
  --header "Authorization: Bearer $ACCESS_TOKEN"
```

Проверяйте подпись ID token по JWKS, разрешайте RS256, проверяйте issuer, audience, обязательные claims и срок действия. JWKS публикует RSA-ключ проверки ID token; публичного ключа для проверки access или refresh token HS256 он не предоставляет.

## Обновление токенов

```bash
curl --request POST http://localhost:8012/api/v1/token \
  --data-urlencode grant_type=refresh_token \
  --data-urlencode client_id=CLIENT_ID \
  --data-urlencode client_secret=CLIENT_SECRET \
  --data-urlencode refresh_token=REFRESH_TOKEN
```

Обновление сохраняет scopes и привязку к клиенту. Безопасно храните возвращённые токены. Текущая реализация не делает предыдущий refresh token недействительным при выдаче замены. Клиент не может расширить разрешения пользователя через обновление.

## Интроспекция токенов (RFC 7662)

Серверы ресурсов и зарегистрированные OAuth-приложения могут проверять access-токены на стороне сервера через `POST /api/v1/introspect` с аутентификацией по `client_id` и `client_secret`:

```bash
curl --request POST http://localhost:8012/api/v1/introspect \
  --data-urlencode token=ACCESS_TOKEN \
  --data-urlencode client_id=CLIENT_ID \
  --data-urlencode client_secret=CLIENT_SECRET
```

Для действительного неистёкшего access-токена возвращается `{"active": true, "sub": "...", "scope": "...", "client_id": "...", "iss": "...", "iat": ..., "exp": ..., "roles": [...], "permissions": [...]}`. Для недействительных, повреждённых или истёкших токенов возвращается `{"active": false}`.

## Другие grants

`POST /api/v1/token` также принимает `password` и `client_credentials`. Они не объявляются в OIDC discovery.

| Grant | Входные данные и поведение |
| --- | --- |
| `password` | `username` (почта), `password`, `scope`; напрямую аутентифицирует пользователя FastID и выдаёт собственные токены аккаунта |
| `client_credentials` | `client_id`, `client_secret`, `scope`; выдаёт access token приложения без пользователя, ID token и refresh token |

Password grant раскрывает пароль вызывающему приложению и обходит браузерное согласие; используйте для приложений браузерный поток. Client credentials аутентифицирует приложение, а не пользователя, и не предоставляет userinfo. У текущей реализации client credentials нет отдельного списка разрешённых scopes на приложение: воспринимайте строки scopes как метаданные токена, а не доказательство действующей политики авторизации.

`POST /api/v1/login` - собственная конечная точка входа по паролю, также устанавливающая access cookie браузера. `GET /api/v1/logout` очищает cookie аккаунта и подтверждения; уже выданные bearer-токены не отзываются. В текущей реализации нет конечной точки отзыва OAuth-токенов.
