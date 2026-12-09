# Administration

Open `/admin/` and use `FASTID_ADMIN_EMAIL` and `FASTID_ADMIN_PASSWORD`. This is a separate administration session authenticated through deployment credentials, not an ordinary account's email/password. A user's `is_superuser` flag controls privileged API access; it does not replace admin-panel credentials.

![Administration](../img/screenshots/admin.png)

## Entities

**Users** exposes identity fields, active/verified/superuser flags and timestamps. Its password field hashes a supplied password; leaving it blank while editing preserves the current hash. Raw password hashes, avatar image bytes, TOTP secrets and passkey credentials are excluded from the user details form; operators can use **Reset 2FA** and **Reset Passkeys** actions to clear a user's MFA credentials if access is lost. **Roles** and **Permissions** manage global and per-application RBAC roles, permission slugs, role-permission links, and direct user assignments (also manageable via `/api/v1/rbac/*`). **OAuth Accounts** shows linked provider identities. **Notifications** shows stored notification records and templates used.

## Applications and settings

**Apps** manages name, slug, client credentials, active status, exact redirect URIs and [consent branding](customization.md). On creation, the slug follows the application name automatically, including Cyrillic transliteration and accent normalization. Editing the slug stops automatic updates; clearing it enables them again. Existing nonempty slugs remain unchanged when renaming an application. Add each exact callback URL in its own row with **Add redirect URI**, and use the remove button to delete a row. Updating or deleting an application through the admin panel invalidates its client cache.

**OAuth Providers** configures built-in providers (Google, Yandex, VK, Telegram) and custom OAuth 2.0 / OIDC providers, including OIDC discovery, manual endpoints, PKCE, appearance, and optional JSON dot-path field mappings (`token_mapping` / `userinfo_mapping`). Built-in providers are seeded disabled and edited in place. Credentials are database configuration, not provider environment variables.

**System Settings** (`/admin/system-settings`) lets operators inspect and override runtime configuration live — including public URL (`FASTID_PUBLIC_URL`), proxy mode (`FASTID_BEHIND_PROXY`), auth and MFA policies, Redis rate limiting, branding, legal pages, notification channels, and webhook signing/delivery parameters — with one-click reset to environment defaults.

**Email Templates** and **Telegram Templates** store editable message templates. **Webhooks** configures event destinations and secrets; **Webhook Events** is a read-only record of request bodies, responses and status codes. See [notifications](notifications.md) and [webhooks](webhooks.md).

## User Tools

Open **Entities → User Tools** (`/admin/user-tools`) or use **Generate Token** and **Impersonate** actions on a user.

- **Register:** create a user with a hashed password and explicit active, verified and superuser flags.
- **Generate token:** create a first-party access token, delegated OAuth access token, ID token or refresh token. Choose the user, optional application, scopes and lifetime. Delegated OAuth access tokens require an application. `admin` scope can only be issued for a superuser. Custom TTL is limited to 60 seconds–30 days. The page shows the signed token, header and claims.
- **Impersonate:** replace the current FastID browser access cookie with a session for an active user, then open the profile, settings or home page. **Stop impersonation** removes that cookie; it does not restore an earlier user session. The separate admin login stays available.

These tools grant direct access to identity and signed credentials. Restrict the admin panel to trusted operators. Tool POST requests require the admin session's CSRF value, and responses use `Cache-Control: no-store`.

![User Tools](../img/screenshots/user-tools.png)

## App Tools

Open **Settings → App Tools** (`/admin/app-tools`). The Apps list also provides **Generate App Token** and **Rotate Client Secret** actions for a selected application.

- **Register app:** create an OAuth client with a name, an automatically suggested editable unique slug, active status and optional consent branding. FastID generates the client ID and a strong client secret on the server. Add exact HTTP(S) callback URLs with **Add redirect URI** and remove individual rows as needed; leave callbacks empty for service-only clients. Branding URLs may also be local absolute paths.
- **Generate app token:** issue a signed Client Credentials access JWT for an active application. Choose a lifetime of 60 seconds–30 days and optional space-separated scopes. The `sub` claim is the application's database ID, matching the Client Credentials grant. These tokens do not represent users and cannot be used for `/userinfo` or account management. The page shows the signed token, header and claims.
- **Rotate client secret:** select an application and explicitly confirm replacement. The client ID, callbacks and branding remain unchanged. The previous secret stops authenticating immediately, including cached client lookups; copy the replacement into the application's server configuration. Already issued JWTs remain valid until expiration. Rotating the Playground secret also requires updating the demo configuration.

Client secrets are shown after creation or rotation, behind a disclosure control. Keep them out of frontend and mobile code. App Tools uses the separate admin session, CSRF validation and `Cache-Control: no-store`, like User Tools.

![App Tools](../img/screenshots/app-tools.png)

## Template Editor

Open **Settings → Template Editor** (`/admin/template-editor`) or use the **Visual Editor** action from **Email Templates** or **Telegram Templates**. The split-screen workspace provides formatting snippets, click-to-insert Jinja2 variables, editable JSON sample data, a sandboxed live preview (Desktop and Mobile widths for Email, chat-bubble preview for Telegram), and one-click reset to built-in defaults.

![Template Editor](../img/screenshots/template-editor.png)

## Version history

The **Versioning** section exposes read-only transactions and versions for users, connected accounts, applications, providers, email/Telegram templates and webhooks. Inspect operation types, transaction times and stored changes. This is model change history, not a complete security-event audit log or an automatic retention policy.
