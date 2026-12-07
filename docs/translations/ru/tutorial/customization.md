# Оформление, язык и политики

## Оформление сервиса

Общее оформление установки использует префикс `FASTID_BRANDING_`:

| Переменная | Значение по умолчанию или назначение |
| --- | --- |
| `FASTID_BRANDING_TITLE` | `FastID` |
| `FASTID_BRANDING_SERVICE_NAME` | `fastid`; также задаёт пространство ключей Redis по умолчанию |
| `FASTID_BRANDING_API_SWAGGER_TITLE` | `<title> API` |
| `FASTID_BRANDING_FRONTEND_SWAGGER_TITLE` | `<title> Frontend` |
| `FASTID_BRANDING_ADMIN_SWAGGER_TITLE` | `<title> Admin` |
| `FASTID_BRANDING_ADMIN_FAVICON_URL` | Frontend `/static/assets/favicon.png` |
| `FASTID_BRANDING_ADMIN_LOGO_URL` | Frontend `/static/assets/logo_text.png` |
| `FASTID_BRANDING_NOTIFY_FROM` | Название сервиса; отображаемое имя отправителя почты |

Шаблоны страниц находятся в `templates/pages/`, ресурсы - в `static/`. Frontend использует Jinja. Шаблоны уведомлений - записи базы, редактируемые в панели. Это настройка на уровне исходников; визуального редактора тем нет.

## Оформление приложения

Каждое приложение может задать `logo_url`, `description`, `homepage_url`, `privacy_policy_url` и `terms_of_service_url` через Apps в панели или привилегированный API приложений. Поля необязательны. URL-поля принимают HTTP(S)-адреса и пути от корня origin FastID. Для локального логотипа демонстрации используйте `/static/apps/playground.svg`.

![Приложение на экране согласия](../img/screenshots/consent.png)

Экран согласия показывает имя приложения, логотип, описание и настроенные ссылки вместе с зарегистрированным адресом callback. Client secret никогда не передаётся в эти публичные шаблоны страниц. Политики приложения отделены от политик FastID.

## Язык

Интерфейс аккаунта поддерживает английский и русский. Установите `FASTID_DEFAULT_LOCALE=en` или `ru`; пользователь может изменить язык через интерфейс. Определение языка использует query, cookie, предпочтение браузера и значение по умолчанию в таком порядке. Каталоги переводов находятся в `fastid/locales/en.json` и `fastid/locales/ru.json`; при отсутствии перевода используется исходный английский текст. См. [аккаунты](accounts.md#language).

## Условия и конфиденциальность { #terms-and-privacy }

FastID предоставляет `/terms` и `/privacy` со ссылками на странице регистрации. Настройте сведения об установке:

```dotenv
FASTID_LEGAL_OPERATOR_NAME=Your operator name
FASTID_LEGAL_CONTACT_EMAIL=privacy@example.com
FASTID_LEGAL_UPDATED_ON=7 December 2026
FASTID_LEGAL_IS_DRAFT=true
```

По умолчанию включён статус черновика. Перед публикацией окончательной версии проверьте и адаптируйте сами шаблоны политик под размещение, сроки хранения, провайдеров и правовой контекст. Конфигурация подставляет сведения об операторе, но не создаёт планировщик хранения или процесс соблюдения законодательства. Регистрация ссылается на эти документы, но не создаёт серверный реестр принятия юридических условий.
