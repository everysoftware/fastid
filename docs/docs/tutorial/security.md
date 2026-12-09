# Security model and boundaries

## Credentials and identity

Passwords use Argon2 by default, with bcrypt support for existing hashes. Access, refresh and verification JWTs use the configured HMAC key; ID tokens use a separate RSA keypair and RS256 by default. Keep key files, database credentials and application secrets private and stable. Set `FASTID_ADMIN_PASSWORD` explicitly before starting FastID to create the initial superuser and enable `/admin` sign-in; when unset, no default superuser password is created.

Set `FASTID_PUBLIC_URL` so discovery, token issuer and client configuration use the same canonical external URL. Use HTTPS for a public installation and configure proxy trust and browser-cookie behavior for the actual environment. `FASTID_BEHIND_PROXY` defaults to `true`; do not assume arbitrary forwarded headers are trustworthy.

## Application access

Browser Authorization Code requests validate the registered client, active status, exact redirect URI and scope allowlist. Consent can reduce optional scopes. Codes and consent requests are single use. PKCE S256 binds a code to the client's verifier; client secret authentication remains required. Clients must validate callback state and verify ID tokens before establishing their own sessions.

Delegated OAuth access tokens are bound to a client and restricted to userinfo. They cannot change profiles, email, password, provider links or avatars, delete accounts, or exercise privileged administration APIs. First-party account tokens and application client-credentials tokens have different purposes; avoid treating all bearer tokens as equivalent.

FastID provides an RFC 7662 token introspection endpoint (`POST /api/v1/introspect`) for registered OAuth clients to validate access tokens and inspect their `roles` and `permissions` claims. There is no token revocation endpoint, remembered-consent management or refresh-token reuse detection. Logout clears browser cookies; already issued tokens remain valid according to their lifetime and server checks. Plan token storage and expiry accordingly.

## Rate limiting and abuse protection

FastID includes Redis-backed sliding-window rate limiting on sensitive authentication and verification endpoints: `/api/v1/register`, `/api/v1/login`, `/api/v1/login/mfa`, `/api/v1/token`, `/api/v1/otp/send`, and `/api/v1/otp/verify`. Limits are enforced both per client IP (respecting `FASTID_BEHIND_PROXY` / `X-Forwarded-For`) and per account identifier (email, login challenge, or OTP contact) where applicable.

Exceeded limits return `HTTP 429 Too Many Requests` with error code `rate_limit_exceeded` and a `Retry-After` header. All rate-limit thresholds and the global toggle can be configured via `FASTID_RATE_LIMIT_*` environment variables or updated live in **Admin → Settings → System Settings**.

## Role-based access control (RBAC)

FastID supports global and per-application **Roles** and custom **Permissions** (`permission_slug`, e.g. `billing:read`). Roles and direct permissions can be assigned to users via **Admin → Entities** or the privileged `/api/v1/rbac/*` API. Effective `roles` and `permissions` are embedded in issued access JWTs and returned by `/api/v1/userinfo` and `POST /api/v1/introspect`. Superusers (`is_superuser`) retain full administrative privileges.

## Account changes and photos

Sensitive account actions use short-lived OTP verification and a verification token. OTP validation consumes the code. Notifications need a working configured channel. Avatar writes additionally require `X-FastID-Avatar: 1`, a supported image content type and valid first-party authentication; browser requests are checked against the FastID origin. Photos are decoded, size-limited, resized and normalized without metadata. They are private account data rather than public OAuth profile images.

Consent pages use no-store caching, no-referrer, frame blocking and a constrained content security policy. Admin User Tools also uses session CSRF checks and no-store responses. These controls describe those specific surfaces; they are not a claim that every route uses the same policy.

## Operator access and records

Admin User Tools can generate signed credentials and impersonate active users. Protect access to the panel and inspect records according to your operational policies. Version history captures supported model changes; it is not a complete security-event log. Notification records, webhook payloads and version records can contain personal data, and webhook events may include request/response bodies. Set access, backup and retention policies for those stores.

FastID includes built-in TOTP MFA, WebAuthn passkeys, RBAC roles/permissions, RFC 7662 token introspection, and Redis-backed rate limiting, but currently has no organization/tenant management, token revocation endpoint, or automatic retention/purge scheduler. Do not promise those unimplemented capabilities to downstream applications. The public terms/privacy templates remain drafts until adapted to the deployment.
