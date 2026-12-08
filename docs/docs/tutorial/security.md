# Security model and boundaries

## Credentials and identity

Passwords use Argon2 by default, with bcrypt support for existing hashes. Access, refresh and verification JWTs use the configured HMAC key; ID tokens use a separate RSA keypair and RS256 by default. Keep key files, database credentials and application secrets private and stable. Set `FASTID_ADMIN_PASSWORD` explicitly before starting FastID to create the initial superuser and enable `/admin` sign-in; when unset, no default superuser password is created.

Set `FASTID_PUBLIC_URL` so discovery, token issuer and client configuration use the same canonical external URL. Use HTTPS for a public installation and configure proxy trust and browser-cookie behavior for the actual environment. `FASTID_BEHIND_PROXY` defaults to `true`; do not assume arbitrary forwarded headers are trustworthy.

## Application access

Browser Authorization Code requests validate the registered client, active status, exact redirect URI and scope allowlist. Consent can reduce optional scopes. Codes and consent requests are single use. PKCE S256 binds a code to the client's verifier; client secret authentication remains required. Clients must validate callback state and verify ID tokens before establishing their own sessions.

Delegated OAuth access tokens are bound to a client and restricted to userinfo. They cannot change profiles, email, password, provider links or avatars, delete accounts, or exercise privileged administration APIs. First-party account tokens and application client-credentials tokens have different purposes; avoid treating all bearer tokens as equivalent.

There is no token introspection or revocation endpoint, remembered-consent management or refresh-token reuse detection. Logout clears browser cookies; already issued tokens remain valid according to their lifetime and server checks. Plan token storage and expiry accordingly.

## Account changes and photos

Sensitive account actions use short-lived OTP verification and a verification token. OTP validation consumes the code. Notifications need a working configured channel. Avatar writes additionally require `X-FastID-Avatar: 1`, a supported image content type and valid first-party authentication; browser requests are checked against the FastID origin. Photos are decoded, size-limited, resized and normalized without metadata. They are private account data rather than public OAuth profile images.

Consent pages use no-store caching, no-referrer, frame blocking and a constrained content security policy. Admin User Tools also uses session CSRF checks and no-store responses. These controls describe those specific surfaces; they are not a claim that every route uses the same policy.

## Operator access and records

Admin User Tools can generate signed credentials and impersonate active users. Protect access to the panel and inspect records according to your operational policies. Version history captures supported model changes; it is not a complete security-event log. Notification records, webhook payloads and version records can contain personal data, and webhook events may include request/response bodies. Set access, backup and retention policies for those stores.

FastID currently has no built-in MFA/passkey flow, organization/tenant management, configurable rate-limit service or automatic retention/purge scheduler. Do not promise those capabilities to downstream applications. The public terms/privacy templates remain drafts until adapted to the deployment.
