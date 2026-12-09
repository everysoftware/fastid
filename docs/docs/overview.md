# What you can do with FastID

## Sign in and manage an account

Use email/password registration and login, TOTP authenticator MFA and WebAuthn passkeys, or enable built-in Google, Yandex, VK, Telegram and custom OAuth 2.0 / OIDC providers. The account menu separates **Profile** (name and photo) from **Settings** (email, password, 2FA, passkeys, connected services and deletion). Recovery and sensitive changes use verification codes delivered through configured channels.

![Profile](img/screenshots/profile.png)
![Settings](img/screenshots/settings.png)

The interface supports English and Russian. Language selection persists in a cookie; browser language provides an initial preference. See [account management](tutorial/accounts.md).

## Connect applications with user consent

Authorization Code login supports PKCE S256. Consent identifies the requesting application and destination, links to its policies, and lets the user grant optional email, name and offline access separately. Discovery and JWKS support ID token validation.

![Consent](img/screenshots/consent.png)

The [interactive demo](tutorial/get_started.md) shows the whole round trip, granted permissions, userinfo, token verification, refresh and diagnostics. The token API also provides password and client credentials grants; see [their distinct purposes and limits](tutorial/oauth.md).

## Administer the service

Manage users, RBAC roles and custom permissions, connected accounts, OAuth applications, built-in and custom identity providers, and live runtime system settings. Edit email and Telegram templates, configure signed account-event webhooks, inspect delivery records and view model version history. User Tools supports account creation, token generation and browser impersonation.

![Admin workspace](img/screenshots/admin.png)

See [administration](tutorial/admin.md), [notifications](tutorial/notifications.md) and [webhooks](tutorial/webhooks.md).

## Make it yours and operate it

Configure deployment branding and client-specific consent branding, customize Jinja templates and static assets, and publish deployment-specific terms and privacy pages. Prometheus metrics and OpenTelemetry traces integrate with external monitoring systems. [Configuration](tutorial/configuration.md), [customization](tutorial/customization.md), [security](tutorial/security.md) and [observability](tutorial/observability.md) describe these features and their boundaries.
