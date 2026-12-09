# Справочник API

Работающий сервис предоставляет Swagger UI на `/api/v1/docs` и OpenAPI-схему на `/api/v1/openapi.json` при стандартном пути API. Используйте схему для полей запросов, моделей ответов и требований аутентификации. [OAuth и OIDC](oauth.md) описывает публичный поток клиента и поведение ответов в зависимости от scopes.

## Разделы API

| Раздел | Пути по умолчанию и назначение |
| --- | --- |
| Аутентификация | `/api/v1/register`, `/login`, `/login/mfa`, `/token`, `/introspect`, `/userinfo`, `/logout` |
| MFA и Passkeys | `/api/v1/mfa/totp/*`, `/api/v1/mfa/passkeys/*` |
| Профиль | `/api/v1/users/me/profile`, `/users/me/email`, `/users/me/password`, `/users/me` |
| Аватар | `/api/v1/users/me/avatar` |
| Подтверждение | `/api/v1/otp/send`, `/otp/verify` |
| Вход/подключение провайдера | `/api/v1/oauth/login/{provider}`, `/oauth/callback/{provider}`, `/oauth/revoke/{provider}` |
| RBAC | Привилегированные `/api/v1/rbac/roles`, `/rbac/permissions`, `/rbac/users/{user_id}/*` |
| Управление | Привилегированные маршруты `/api/v1/apps` и `/users/`, перечисленные в Swagger |

Пути после первого в каждой строке используют общий префикс `/api/v1`. Отправка уведомлений: `/api/v1/email/send` и `/api/v1/telegram/send`. Схемы событий вебхуков отображаются в OpenAPI как исходящие webhooks; настройка вебхуков выполняется в панели, а не через CRUD API вебхуков. Браузерные страницы `/profile`, `/settings` и `/authorize` отделены от JSON API. Делегированные токены приложений могут читать userinfo с фильтрацией по scopes, но не использовать собственные API управления аккаунтом.

## Аватары { #avatars }

Аутентифицированные собственные клиенты загружают фото через `POST /api/v1/users/me/avatar`. Отправьте сырые байты JPEG, PNG или WebP с соответствующим `Content-Type` и `X-FastID-Avatar: 1`. Лимит - 5 MB и 16 мегапикселей; анимированные изображения отклоняются. Принятое фото преобразуется в WebP 256×256 без встроенных метаданных.

`GET` возвращает изображение текущего владельца или 404. `DELETE` удаляет его и требует тот же заголовок запроса. Запросы браузера должны поступать с origin FastID. Ответ пользователя включает `has_avatar`; байты фото исключены из JSON. Делегированные OAuth-токены не имеют доступа к этому endpoint.

## Discovery и политики

Метаданные OIDC и открытые RSA-ключи доступны на `/.well-known/openid-configuration` и `/.well-known/jwks.json`. Публичные `/home`, `/terms` и `/privacy` описывают сам FastID (включая публичную домашнюю страницу без входа для верификации OAuth/Google); политики клиента настраиваются отдельно в записи приложения. См. [оформление](customization.md).
