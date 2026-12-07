# Connect your first application

## Register a client

Sign in at `http://localhost:8012/admin/`, then open **Settings → Apps → Create**. Give the app a name. FastID suggests a URL-friendly slug as you type, transliterating Cyrillic names and removing accents. You can edit the slug directly; clearing it enables automatic suggestions again. The slug must be unique.

Add `http://localhost:8742/callback` as a **Redirect URI** for the demo. Use **Add redirect URI** for another exact callback URL and the remove button to delete a row. Save and copy the generated client ID and client secret.

Optionally add a logo, description, homepage, privacy policy and terms of service. These help users identify your app on the [consent page](oauth.md#consent). Keep the client secret on your backend.

## Interactive demo

From the repository root, install the Python dependencies and configure the demo:

```bash
uv sync --locked
cp examples/demo/.env.example .env.demo
chmod 600 .env.demo
```

Set `FASTID_DEMO_CLIENT_ID` and `FASTID_DEMO_CLIENT_SECRET` in `.env.demo`. Its default provider is `http://localhost:8012`; its redirect URI is `http://localhost:8742/callback`.

```bash
uv run --locked uvicorn examples.demo.app:app --host localhost --port 8742
```

Open `http://localhost:8742` using the same hostname as the callback. Without credentials, the demo displays setup instructions. Restart after changing its configuration.

![Interactive demo](../img/screenshots/demo.png)

Try these flows:

- Sign in with `openid` only and observe an identifier without email or name.
- Request email and name, then approve only email in FastID. Compare requested and granted scopes and userinfo.
- Deny consent and inspect the `access_denied` result.
- Request and approve `offline_access`, then refresh tokens.
- Inspect verified ID token claims, JWKS discovery and the session activity log.

The demo validates state, uses PKCE S256, and verifies ID token signature, issuer, audience and expiry. Access and refresh token claims are decoded for diagnostics; FastID validates them when they are used. Tokens and the PKCE verifier stay in server memory; only an opaque session ID is stored in the browser. Run one worker. Restarting clears all demo sessions. Demo logout clears its session and does not revoke tokens or end the FastID session.

## Minimal examples

Configure `.env.examples`:

```dotenv
FASTID_URL=http://localhost:8012
FASTID_CLIENT_ID=your-client-id
FASTID_CLIENT_SECRET=your-client-secret
FASTID_REDIRECT_URI=http://localhost:8000/callback
```

Register this exact callback in the app, then run one example:

```bash
uv run --locked uvicorn examples.basic.httpx_client:app --port 8000
```

Or use `examples.basic.fastlink_client:app` for FastLink. Visit `http://localhost:8000/login`; the callback returns userinfo JSON. Both examples validate callback state and use PKCE. The HTTPX example does not establish a local identity from an ID token. The full demo includes ID token verification. Legacy entry points `examples/httpx.py` and `examples/fastlink.py` remain available.

Continue with the [OAuth contract](oauth.md) to implement your own client.
