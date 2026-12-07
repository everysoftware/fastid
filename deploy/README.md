# Развёртывание homelab

Документация GitHub Pages: <https://fastid.evsoft.dev>.
FastID: <https://fastid-demo.evsoft.dev>. Playground: <https://fastid-playground.evsoft.dev>.
DNS-имена FastID и Playground должны быть проксированы Cloudflare на `159.195.33.231`, режим TLS - Full (strict).
Nginx использует существующий Cloudflare Origin CA сертификат `*.evsoft.dev`:
`/etc/nginx/ssl/evsoft.dev/origin.pem` и `origin.key`. Этот сертификат предназначен для соединения Cloudflare с origin.

## Автоматический выпуск

После успешного workflow `Run all tests` для push в `master` запускается `Deploy`.
Выпуск использует именно `head_sha` проверенного запуска. Параллельные deploy сериализованы.
Docker Hub публикует отдельный образ, но deploy от его времени публикации не зависит.

GitHub repository secrets:

- `HOMELAB_HOST` - адрес SSH сервера;
- `HOMELAB_DEPLOY_KEY` - отдельный приватный Ed25519 ключ;
- `HOMELAB_KNOWN_HOSTS` - закреплённый публичный SSH host key сервера.

Ключ в `/root/.ssh/authorized_keys` ограничен `restrict,command="/usr/local/sbin/fastid-ssh-command"`.
Разрешена только команда `deploy <40 hex SHA>`. Dispatcher запускает root-owned
`/usr/local/sbin/fastid-deploy`; скрипт принимает только текущий `origin/master` из публичного
`https://github.com/everysoftware/fastid.git`. Скрипты устанавливаются администратором из
`ssh-command.sh` и `deploy.sh` с правами `0700`. Выпуск не заменяет эти файлы автоматически.
После изменения скрипта его необходимо обновить отдельно по административному SSH.

## Состояние сервера

Рабочий каталог - `/opt/fastid`. Существующие `.env`, `certs/`, база FastID в
`platform-postgres-1` и Redis в `platform-redis-1` сохраняются. Сети Docker `platform` и
`observability` должны существовать. Порты контейнеров доступны только через loopback:
FastID `8012`, demo `8742`. Nginx-конфигурация: `nginx.conf`.

Скрипт собирает два immutable образа `fastid-local:<SHA>` и `fastid-demo-local:<SHA>`,
затем сохраняет конфигурацию и `pg_dump -Fc` в `backups/<UTC>-<SHA>/` с закрытыми правами.
До замены приложения выполняется `alembic upgrade head`. Пользовательские данные не очищаются.
OAuth-клиент `fastid-playground` создаётся или обновляется через ORM с callback
`https://fastid-playground.evsoft.dev/callback`. Существующие client ID и secret сохраняются;
credentials записываются только в `/opt/fastid/.env.demo` с правами `0600`.
Demo работает с одним worker: OAuth-сессии находятся в памяти и сбрасываются при выпуске.

Документация собирается отдельно в образе `fastid-docs-local:<SHA>` из зафиксированных
Poetry docs-зависимостей с `mkdocs build --strict`. Статические файлы размещаются в
`/opt/fastid/docs-releases/<SHA>`, ссылка `docs-site` переключается после успешных проверок.
Nginx временно отдаёт эту же документацию на старом origin `fastid.evsoft.dev`, пока DNS
переходит на GitHub Pages. Он не перенаправляет этот домен в приложение или Playground.
В backup сохраняются также nginx-конфигурация и предыдущая цель `docs-site`.
После healthcheck скрипт устанавливает `nginx.conf`, проверяет `nginx -t` и перезагружает nginx.

GitHub Pages использует ветку `gh-pages`, корень `/`, custom domain `fastid.evsoft.dev`.
В DNS нужна CNAME-запись `fastid` → `everysoftware.github.io`.
Workflow `Docs` публикует только push в `master` или явно запущенную владельцем
`workflow_dispatch` выбранную ветку. `docs/docs/CNAME` включается в опубликованный сайт;
его отсутствие или неверное значение останавливает выпуск. При первом переносе домена
необходимо дождаться выпуска HTTPS-сертификата GitHub Pages перед включением HTTPS enforcement.
Сертификат Cloudflare Origin CA остаётся только на homelab; GitHub Pages выпускает свой сертификат.

Смена issuer с `https://fastid.evsoft.dev` на `https://fastid-demo.evsoft.dev` требует нового
входа пользователей. Подписывающие ключи и секреты OAuth-клиента при этом не меняются.
Playground использует provider `https://fastid-demo.evsoft.dev`, callback
`https://fastid-playground.evsoft.dev/callback`. Политики и условия стандартного Playground
переносятся на новый backend-домен; пользовательские policy URL сохраняются.

Compose ждёт readiness FastID и HTTP-ответ demo. Дополнительно проверяются оба локальных HTTP endpoint.
После успешного выпуска SHA записывается в `deployed-sha`, выбор образов - в `.release.env`.

## Ручная проверка

```sh
ssh homelab /usr/local/sbin/fastid-deploy <SHA-current-master>
curl --fail https://fastid-demo.evsoft.dev/readiness
curl --fail https://fastid-demo.evsoft.dev/.well-known/openid-configuration
curl --fail https://fastid-playground.evsoft.dev/
curl --fail https://fastid.evsoft.dev/
```

Проверка OAuth: открыть demo, выбрать разрешения, нажать вход, войти или зарегистрироваться
в FastID и подтвердить согласие. После callback demo показывает профиль и сроки токенов.
Проверить обновление токенов и выход. Внешний HTTPS нужен для Secure cookies.

Для административного предварительного выпуска ветки допускается второй аргумент - путь к
проверенному снимку исходников на сервере. Этот режим недоступен ограниченному CI SSH ключу.
Он не заменяет проверки GitHub для последующего выпуска master.

## Возврат предыдущего приложения

Не удалять старые Docker-образы и backups до проверки выпуска. В каталоге backup сохранены
предыдущие `compose.yaml`, `nginx.conf`, `.env`, `.env.demo`, `.release.env` (если существовали) и ID старого образа.
Чтобы вернуть конфигурацию, скопировать эти файлы обратно и запустить соответствующий compose:

```sh
cd /opt/fastid
docker compose --env-file .env --env-file .release.env -f compose.yaml up -d --wait
```

Для первого перехода со старого compose без `.release.env` запускать `docker compose -f compose.yaml up -d --wait`.
Возврат образа не отменяет миграции: совместимость схемы нужно проверить отдельно.
Восстановление `database.dump` выполняется вручную только после остановки записи и проверки
резервной копии; автоматического разрушительного восстановления базы нет.
