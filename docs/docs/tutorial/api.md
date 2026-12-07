# API Docs

## Swagger UI

API docs are available at [http://localhost:8012/api/v1/docs](http://localhost:8012/api/v1/docs)

![API Docs](../img/api_docs.png)

## OpenID Connect

OpenID metadata is available
at [http://localhost:8012/.well-known/openid-configuration](http://localhost:8012/.well-known/openid-configuration).

```json
{
  "issuer": "http://localhost:8012",
  "authorization_endpoint": "http://localhost:8012/authorize",
  "token_endpoint": "http://localhost:8012/api/v1/token",
  "userinfo_endpoint": "http://localhost:8012/api/v1/userinfo",
  "jwks_uri": "http://localhost:8012/.well-known/jwks.json",
  "scopes_supported": [
    "openid",
    "email",
    "name",
    "offline_access"
  ],
  "response_types_supported": [
    "code"
  ],
  "grant_types_supported": [
    "authorization_code",
    "refresh_token"
  ],
  "subject_types_supported": [
    "public"
  ],
  "id_token_signing_alg_values_supported": [
    "RS256"
  ],
  "claims_supported": [
    "iss",
    "sub",
    "aud",
    "typ",
    "iat",
    "exp",
    "name",
    "given_name",
    "family_name",
    "email",
    "email_verified"
  ]
}
```

## Account pages and avatars

The FastID frontend provides `/profile` for the photo and name, and `/settings` for email, password,
connected services and account deletion. The account menu in the header links to both pages.

Authenticated first-party clients can upload a photo with `POST /api/v1/users/me/avatar`: send the raw
JPEG, PNG or WebP bytes with the matching `Content-Type` and `X-FastID-Avatar: 1` header.
The limit is 5 MB and 16 megapixels; animated images are rejected. Photos are normalized to 256×256 WebP
without embedded metadata. `GET /api/v1/users/me/avatar` returns the current owner's image or 404;
`DELETE` removes it and requires the same request header. Browser calls must come from the FastID origin.
The user response includes `has_avatar`; raw photo bytes are never included in the JSON user response.
OAuth tokens issued to applications cannot access these account-management endpoints.

## FastID policies

Public frontend pages `/terms` and `/privacy` describe FastID itself, separately from client application policies.
Deployment details are configured with `FASTID_LEGAL_OPERATOR_NAME`, `FASTID_LEGAL_CONTACT_EMAIL`,
`FASTID_LEGAL_UPDATED_ON` and `FASTID_LEGAL_IS_DRAFT`. Draft status is enabled by default because hosting,
retention schedules and applicable legal details must be completed for the actual deployment.
The registration form links to both documents; this does not add a server-side legal-acceptance ledger or change
the registration API contract.
