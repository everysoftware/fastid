# Branding, language and policies

## Service branding

Deployment-wide branding uses the `FASTID_BRANDING_` prefix:

| Variable | Default or purpose |
| --- | --- |
| `FASTID_BRANDING_TITLE` | `FastID` |
| `FASTID_BRANDING_SERVICE_NAME` | `fastid`; also supplies the default Redis namespace |
| `FASTID_BRANDING_API_SWAGGER_TITLE` | `<title> API` |
| `FASTID_BRANDING_FRONTEND_SWAGGER_TITLE` | `<title> Frontend` |
| `FASTID_BRANDING_ADMIN_SWAGGER_TITLE` | `<title> Admin` |
| `FASTID_BRANDING_ADMIN_FAVICON_URL` | Frontend `/static/assets/favicon.png` |
| `FASTID_BRANDING_ADMIN_LOGO_URL` | Frontend `/static/assets/logo_text.png` |
| `FASTID_BRANDING_NOTIFY_FROM` | Branding title; display name for email sender |

Page templates live in `templates/pages/`; assets live in `static/`. The frontend uses Jinja templates. Notification templates are database records editable through the admin panel. This gives source-level customization; there is no visual theme editor.

## Application branding

Each app can set `logo_url`, `description`, `homepage_url`, `privacy_policy_url` and `terms_of_service_url` through admin Apps or the privileged application API. These fields are optional. URL fields accept HTTP(S) URLs and paths rooted at the FastID origin. For a local demo logo, use `/static/apps/playground.svg`.

![Application identity on consent](../img/screenshots/consent.png)

Consent shows the application's name, logo, description and configured links, alongside its registered callback destination. The client secret is never passed to these public page templates. The application's own policies are separate from FastID's policies.

## Language

The account UI supports English and Russian. Set `FASTID_DEFAULT_LOCALE=en` or `ru`; users can override the default through the interface. Locale detection uses query, cookie, browser preference and the default, in that order. Translation catalogs live in `fastid/locales/en.json` and `fastid/locales/ru.json`; missing translations fall back to the English source text. See [accounts](accounts.md#language).

## Terms and privacy

FastID serves `/terms` and `/privacy` with links from registration. Configure deployment details:

```dotenv
FASTID_LEGAL_OPERATOR_NAME=Your operator name
FASTID_LEGAL_CONTACT_EMAIL=privacy@example.com
FASTID_LEGAL_UPDATED_ON=7 December 2026
FASTID_LEGAL_IS_DRAFT=true
```

Draft status is enabled by default. Review and adapt the actual policy templates for your hosting, retention, providers and legal context before marking them final. Configuration substitutes operator details; it does not establish a retention scheduler or legal compliance process. Registration links to these documents but does not create a server-side legal-acceptance ledger.
