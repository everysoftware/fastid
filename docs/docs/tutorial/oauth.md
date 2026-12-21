# OAuth and OpenID Connect

## Endpoints

The default local issuer is `http://localhost:8012`. Set `FASTID_PUBLIC_URL` to the canonical externally visible URL so tokens and discovery agree.

| Purpose | Default path |
| --- | --- |
| Browser authorization and consent | `/authorize` |
| Token exchange | `/api/v1/token` |
| Token introspection (RFC 7662) | `/api/v1/introspect` |
| User information | `/api/v1/userinfo` |
| Discovery | `/.well-known/openid-configuration` |
| ID token public keys | `/.well-known/jwks.json` |

Discovery advertises `code`, Authorization Code and Refresh Token grants, public subject identifiers and RS256 ID tokens. Read live metadata instead of hard-coding hostnames. FastID implements these OIDC features; this documentation does not claim a conformance certification.

## Authorization Code flow

1. Register the client and its exact callback URL under **Admin → Settings → Apps**. Multiple redirect URIs use `;` as separator; no wildcard matching is performed.
2. Generate an unpredictable, session-bound `state` and a PKCE verifier. Compute the base64url SHA-256 challenge without padding.
3. Redirect the browser to `/authorize` with `response_type=code`, `client_id`, `redirect_uri`, `scope`, `state`, `code_challenge` and `code_challenge_method=S256`.
4. The user signs in and approves selected permissions or denies the request.
5. Validate callback `state` before consuming a code or processing an error. Exchange a successful code from your backend.
6. Use the returned access token for userinfo. Verify an ID token before relying on its identity claims.

An example authorization URL, with values URL-encoded by your client:

```text
http://localhost:8012/authorize?response_type=code&client_id=CLIENT_ID&redirect_uri=http%3A%2F%2Flocalhost%3A8742%2Fcallback&scope=openid%20email%20name&state=RANDOM_STATE&code_challenge=PKCE_CHALLENGE&code_challenge_method=S256
```

Exchange using form encoding:

```bash
curl --request POST http://localhost:8012/api/v1/token \
  --data-urlencode grant_type=authorization_code \
  --data-urlencode client_id=CLIENT_ID \
  --data-urlencode client_secret=CLIENT_SECRET \
  --data-urlencode code=AUTHORIZATION_CODE \
  --data-urlencode redirect_uri=http://localhost:8742/callback \
  --data-urlencode code_verifier=ORIGINAL_PKCE_VERIFIER
```

The `redirect_uri` must match the value used to authorize. Codes are single use and expire after 300 seconds by default. PKCE supports **S256**, not `plain`; a verifier must be 43–128 allowed characters. PKCE is optional in the current server contract, but the included clients use it. It does not replace client authentication: this implementation still requires `client_id` and `client_secret` when exchanging a code.

## Consent

![Consent](../img/screenshots/consent.png)

FastID displays the application name, optional logo and description, callback destination and configured homepage/policy links. Consent is shown after authentication. Standard profile permissions (`email`, `name`) are preselected by default and can be toggled off; `offline_access` starts unchecked. `openid`, when requested, remains part of approval. Denial returns `error=access_denied` and the original `state` to the registered callback.

Consent submissions are bound to the browser session, user and cached request, protected by a single-use CSRF value and expire after ten minutes. FastID does not provide a persistent remembered-consent or authorized-app revocation page.

## Scopes and returned data

Only the following scopes are accepted by browser authorization:

| Scope | Meaning |
| --- | --- |
| `openid` | Issue an ID token identifying the user through `sub` |
| `email` | Share email and its verification state |
| `name` | Share name fields |
| `offline_access` | Issue a refresh token |

Use `name`, not `profile`. `admin` is not accepted by browser authorization. Always read `scope` from the token response: requested permissions may have been declined.

For delegated tokens, userinfo always returns `sub`, `id`, `roles` and `permissions` (resolved for the token's client application and global assignments). With `name`, it adds `first_name` and `last_name`; with `email`, it adds `email` and `is_verified`. These userinfo field names follow FastID's API rather than the standard OIDC email/name claim spelling. Access tokens also carry `roles` and `permissions` claims for downstream authorization. An ID token uses `name`, `given_name`, `family_name`, `email` and `email_verified`, restricted by the granted scopes. Avatars are not shared by this OAuth flow.

```bash
curl http://localhost:8012/api/v1/userinfo \
  --header "Authorization: Bearer $ACCESS_TOKEN"
```

Validate ID token signature using JWKS, allow RS256, and check issuer, audience, required claims and expiry. JWKS publishes the RSA ID-token verification key; it does not provide a public verification key for HS256 access or refresh tokens.

## Refresh

```bash
curl --request POST http://localhost:8012/api/v1/token \
  --data-urlencode grant_type=refresh_token \
  --data-urlencode client_id=CLIENT_ID \
  --data-urlencode client_secret=CLIENT_SECRET \
  --data-urlencode refresh_token=REFRESH_TOKEN
```

Refresh preserves the existing scopes and client binding. Store the returned tokens securely. The current implementation does not invalidate the previous refresh token when issuing a replacement. A client cannot use refresh to expand the user's grant.

## Token introspection (RFC 7662)

Resource servers and registered OAuth applications can validate access tokens server-side using `POST /api/v1/introspect` authenticated with `client_id` and `client_secret`:

```bash
curl --request POST http://localhost:8012/api/v1/introspect \
  --data-urlencode token=ACCESS_TOKEN \
  --data-urlencode client_id=CLIENT_ID \
  --data-urlencode client_secret=CLIENT_SECRET
```

A valid, unexpired access token returns `{"active": true, "sub": "...", "scope": "...", "client_id": "...", "iss": "...", "iat": ..., "exp": ..., "roles": [...], "permissions": [...]}`. Invalid, malformed, or expired tokens return `{"active": false}`.

## Other token grants

`POST /api/v1/token` also accepts `password` and `client_credentials`. They are not advertised in OIDC discovery.

| Grant | Inputs and behavior |
| --- | --- |
| `password` | `username` (email), `password`, `scope`; authenticates a FastID user directly and issues first-party tokens |
| `client_credentials` | `client_id`, `client_secret`, `scope`; issues an application access token without a user, ID token or refresh token |

The password grant exposes user credentials to the caller and bypasses browser consent; use the browser flow for applications. Client credentials authenticates the application, not an end user, and does not provide userinfo. The current client-credentials implementation has no per-application scope allowlist: treat scope strings as token metadata, not proof of an enforced authorization policy.

`POST /api/v1/login` is the first-party password login endpoint and also sets the browser access cookie. `GET /api/v1/logout` clears account/verification cookies; it does not revoke already issued bearer tokens. There is no OAuth token revocation endpoint in the current implementation.
