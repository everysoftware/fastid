# Administration

Open `/admin/` and use `FASTID_ADMIN_EMAIL` and `FASTID_ADMIN_PASSWORD`. This is a separate administration session authenticated through deployment credentials, not an ordinary account's email/password. A user's `is_superuser` flag controls privileged API access; it does not replace admin-panel credentials.

![Administration](../img/screenshots/admin.png)

## Entities

**Users** exposes identity fields, active/verified/superuser flags and timestamps. Its password field hashes a supplied password; leaving it blank while editing preserves the current hash. Raw password hashes and avatar image bytes are excluded from the user details form. **OAuth Accounts** shows linked provider identities. **Notifications** shows stored notification records and templates used.

## Applications and settings

**Apps** manages name, slug, client credentials, active status, exact redirect URIs and [consent branding](customization.md). Multiple redirect URIs are separated with semicolons. Updating or deleting an application through the admin panel invalidates its client cache.

**OAuth Providers** configures Google, Yandex, VK and Telegram credentials and enabled status. Providers are seeded disabled and edited in place. Credentials are database configuration, not provider environment variables.

**Email Templates** and **Telegram Templates** store editable message templates. **Webhooks** configures event destinations and secrets; **Webhook Events** is a read-only record of request bodies, responses and status codes. See [notifications](notifications.md) and [webhooks](webhooks.md).

## User Tools

Open **Entities → User Tools** (`/admin/user-tools`) or use **Generate Token** and **Impersonate** actions on a user.

- **Register:** create a user with a hashed password and explicit active, verified and superuser flags.
- **Generate token:** create a first-party access token, delegated OAuth access token, ID token or refresh token. Choose the user, optional application, scopes and lifetime. Delegated OAuth access tokens require an application. `admin` scope can only be issued for a superuser. Custom TTL is limited to 60 seconds–30 days. The page shows the signed token, header and claims.
- **Impersonate:** replace the current FastID browser access cookie with a session for an active user, then open the profile, settings or home page. **Stop impersonation** removes that cookie; it does not restore an earlier user session. The separate admin login stays available.

These tools grant direct access to identity and signed credentials. Restrict the admin panel to trusted operators. Tool POST requests require the admin session's CSRF value, and responses use `Cache-Control: no-store`.

## Version history

The **Versioning** section exposes read-only transactions and versions for users, connected accounts, applications, providers, email/Telegram templates and webhooks. Inspect operation types, transaction times and stored changes. This is model change history, not a complete security-event audit log or an automatic retention policy.
