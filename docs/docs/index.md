# FastID

## One account for your applications

FastID is a self-hosted authentication service with OAuth login, account management and an administration workspace. It combines a FastAPI API with server-rendered account pages, PostgreSQL persistence and Redis-backed temporary state.

[Open FastID](https://fastid-demo.evsoft.dev){ .md-button .md-button--primary }
[Run locally](tutorial/setup.md){ .md-button }
[Connect an application](tutorial/get_started.md){ .md-button }
[OAuth demo](https://fastid-playground.evsoft.dev){ .md-button }

![FastID sign in](img/screenshots/login.png)

Users register, sign in with a password or a configured provider, update their profile and decide which personal data to share with applications. Administrators manage applications, users, providers, notifications and webhooks in one workspace.

Start with the [feature overview](overview.md), then follow the [user guide](tutorial/index.md). The [OAuth reference](tutorial/oauth.md) explains consent, scopes, PKCE and token boundaries; [configuration](tutorial/configuration.md) lists the settings used by the actual service.
