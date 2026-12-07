# Get Started

## Create App

To start using FastID, you need to [create](http://localhost:8012/admin/app/create) an application in the admin panel.
This will allow you to use FastID for
authentication in your application.

![Sign In](../img/admin_create_app.png)

Once you have created an application, you can use the standard OAuth 2.0 flow to authenticate users. FastID supports the
authorization code flow, which is the most secure and recommended way to authenticate users.

## Interactive Demo

The full demo is in `examples/demo/`. It shows requested and granted permissions, userinfo, verified ID token
claims, access/refresh tokens, refresh and the discovery document.

Create an OAuth application with redirect URI `http://localhost:8742/callback`, then run from the repository root:

```bash
cp examples/demo/.env.example .env.demo
chmod 600 .env.demo
# Fill in FASTID_DEMO_CLIENT_ID and FASTID_DEMO_CLIENT_SECRET
.venv/bin/uvicorn examples.demo.app:app --host localhost --port 8742
```

Open `http://localhost:8742`. Choose optional scopes, enter FastID, and grant or deny access on the consent screen.
The client validates state, uses PKCE S256, and checks ID token signature, issuer, audience and expiry through JWKS.
Tokens stay in the demo server's memory. Run one worker; restarting ends demo sessions.

## Minimal Examples

`examples/basic/httpx_client.py` demonstrates Authorization Code + PKCE with HTTPX.
`examples/basic/fastlink_client.py` demonstrates the same integration through FastLink.
Both validate the callback state and use the configured redirect URI for the code exchange.

Configure `FASTID_URL`, `FASTID_CLIENT_ID`, `FASTID_CLIENT_SECRET` and `FASTID_REDIRECT_URI` in `.env.examples`.
Launch one example at a time:

```bash
.venv/bin/uvicorn examples.basic.httpx_client:app --port 8000
# Alternative:
.venv/bin/uvicorn examples.basic.fastlink_client:app --port 8000
```

Visit `http://localhost:8000/login`. These examples return userinfo JSON; use the full demo for an interactive UI.
The old `examples/httpx.py` and `examples/fastlink.py` entry points remain compatible.

## Results

In this example, we define two routes:

1. `/login`: Redirects the user to the FastID authorization page.
2. `/callback`: Handles the callback from FastID after the user has logged in. It exchanges the authorization code for
   an access token and retrieves the user's information.

Run the FastAPI application:

```bash
.venv/bin/uvicorn examples.basic.httpx_client:app --port 8000
```

Visit [http://localhost:8000/login](http://localhost:8000/login) to start the authentication process. You will be
redirected to the FastID login page, where you can log in with your credentials or use a third-party provider.

![Login](../img/oauth_consent.png)

After logging in, FastID shows a consent screen with the application, destination and requested permissions.
The user can allow access, choose optional permissions, or deny the request (`error=access_denied`).
Only `openid`, `email`, `name` and `offline_access` are accepted in this flow. Optional permissions are unchecked
by default; the token response contains the scopes actually granted. Applications must handle missing optional data.
`openid` alone shares an identifier, without email or name. `offline_access` allows issuing refresh tokens.

Exchange the code using the same `redirect_uri` used in the authorization request. Codes are single use.
PKCE supports `S256`: send `code_challenge` and `code_challenge_method=S256` when authorizing and the
original `code_verifier` when exchanging the code. Confidential clients still authenticate with their secret.
Refresh requests must include the same client credentials; granted data restrictions remain in effect.

After approval, you will be redirected to the `/callback` route.

![Test Response](../img/oauth_callback.png)
