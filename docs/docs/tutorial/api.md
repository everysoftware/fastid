# API reference

The running service exposes Swagger UI at `/api/v1/docs` and its OpenAPI schema at `/api/v1/openapi.json` with the default API mount. Use that schema for request fields, response models and authentication requirements. [OAuth and OIDC](oauth.md) covers the public client flow and its scope-specific response behavior.

## API areas

| Area | Default paths and purpose |
| --- | --- |
| Authentication | `/api/v1/register`, `/login`, `/login/mfa`, `/token`, `/introspect`, `/userinfo`, `/logout` |
| MFA & Passkeys | `/api/v1/mfa/totp/*`, `/api/v1/mfa/passkeys/*` |
| Profile | `/api/v1/users/me/profile`, `/users/me/email`, `/users/me/password`, `/users/me` |
| Avatar | `/api/v1/users/me/avatar` |
| Verification | `/api/v1/otp/send`, `/otp/verify` |
| Provider login/linking | `/api/v1/oauth/login/{provider}`, `/oauth/callback/{provider}`, `/oauth/revoke/{provider}` |
| RBAC | Privileged `/api/v1/rbac/roles`, `/rbac/permissions`, `/rbac/users/{user_id}/*` |
| Management | Privileged `/api/v1/apps` and `/users/` routes listed in Swagger |

Paths in a row after the first share the `/api/v1` prefix. Notification-send endpoints are `/api/v1/email/send` and `/api/v1/telegram/send`. Webhook event schemas appear in OpenAPI as outbound webhooks; webhook configuration is managed through the admin panel, not a webhook CRUD API. Browser pages such as `/profile`, `/settings` and `/authorize` are separate from these JSON APIs. Delegated application tokens can read scope-filtered userinfo; they cannot use first-party account management APIs.

## Avatars

Authenticated first-party clients upload with `POST /api/v1/users/me/avatar`. Send raw JPEG, PNG or WebP bytes with matching `Content-Type` and `X-FastID-Avatar: 1`. The limit is 5 MB and 16 megapixels; animated images are rejected. Accepted photos become 256×256 WebP without embedded metadata.

`GET` returns the current owner's image or 404. `DELETE` removes it and requires the same request header. Browser calls must come from the FastID origin. The user response includes `has_avatar`; raw photo bytes are excluded from JSON. Delegated OAuth tokens cannot access this endpoint.

## Discovery and policies

OIDC metadata and RSA public keys are served at `/.well-known/openid-configuration` and `/.well-known/jwks.json`. Public `/home`, `/terms` and `/privacy` describe FastID itself (including OAuth/Google verification information without requiring sign-in); client policies are configured separately in the app record. See [customization](customization.md).
