<p align="center">
    <a href="https://github.com/everysoftware/fastid"><img src="https://raw.githubusercontent.com/everysoftware/fastid/master/img/logo_text.png" alt="FastID"></a>
</p>
<p align="center">
    <em>FastID authentication platform, high security, lightning fast, easy-to-use, customizable.</em>
</p>

<p align="center">
    <a href="https://github.com/everysoftware/fastid/actions/workflows/test.yml" target="_blank">
        <img src="https://github.com/everysoftware/fastid/actions/workflows/test.yml/badge.svg" alt="Test">
    </a>
    <a href="https://coverage-badge.samuelcolvin.workers.dev/redirect/everysoftware/fastid" target="_blank">
        <img src="https://coverage-badge.samuelcolvin.workers.dev/everysoftware/fastid.svg" alt="Coverage">
    </a>
    <a href="https://github.com/everysoftware/fastid/actions/workflows/codeql.yml" target="_blank">
        <img src="https://github.com/everysoftware/fastid/actions/workflows/codeql.yml/badge.svg" alt="CodeQL">
    </a>
    <a href="https://github.com/everysoftware/fastid/actions/workflows/test.yml" target="_blank">
        <img src="https://img.shields.io/github/actions/workflow/status/everysoftware/fastid/test.yml?label=Bandit+Scan" alt="Bandit">
    </a>
    <a href="https://img.shields.io/github/license/everysoftware/fastid.png" target="_blank">
        <img src="https://img.shields.io/github/license/everysoftware/fastid.png" alt="License">
    </a>
</p>

---

**Live Demo:** [https://fastid.evsoft.dev](https://fastid.evsoft.dev)

**Documentation:** [https://everysoftware.github.io/fastid](https://everysoftware.github.io/fastid)

**Source Code:** [https://github.com/everysoftware/fastid](https://github.com/everysoftware/fastid)

---

## Features

* **Secure**: Reliable authentication without exposing user credentials to the clients (thanks
  to [OAuth 2.0](https://oauth.net/) and [OpenID Connect](https://openid.net/)).
* **Fast**: Powered by [FastAPI](https://fastapi.tiangolo.com/) (one of the fastest Python web frameworks
  available)
  and [SQLAlchemy](https://www.sqlalchemy.org/).
* **Easy-to-use**: Comes with an admin dashboard to manage users and applications. Built-in user profile pages for
  account management.
* **Quickly start**: Supports sign up with Google, Yandex, etc. Advanced integration with Telegram.
* **In touch with users**: Greets users after registration and verifies their actions via OTP.
* **Customizable**: Changes the appearance with custom templates for pages and email messages. Functionality can be
  extended with plugins.
* **Observable**: Monitor the platform's performance with 3 pills of observability: logging, metrics and tracing
  complied. Fully compatible with [OpenTelemetry](https://opentelemetry.io/).

## Installation

### Download the Compose file

```bash
wget https://raw.githubusercontent.com/everysoftware/fastid/refs/heads/master/compose.yml
```

### Generate keys

```bash
mkdir certs
openssl rand -base64 32 > certs/secret.key
openssl genrsa -out certs/jwt-private.pem 2048
openssl rsa -in certs/jwt-private.pem -pubout -out certs/jwt-public.pem
```

### Set environment variables

Create a `.env` file with the following content:

```text
POSTGRES_PASSWORD=YOUR_POSTGRES_PASSWORD
REDIS_PASSWORD=YOUR_REDIS_PASSWORD
```

You can generate strong random passwords using the following command:

```bash
cat > .env << EOF
POSTGRES_PASSWORD=$(openssl rand -base64 32 | tr -d '\n')
REDIS_PASSWORD=$(openssl rand -base64 32 | tr -d '\n')
EOF
```

### Install and start FastID

```bash
docker compose up -d --build --wait
```

### Access FastID

FastID is available at [http://localhost:8012](http://localhost:8012):

![Sign In](img/signin.png)
![Profile](img/profile1.png)
![Connections](img/profile2.png)

Admin panel is available at: [http://localhost:8012/admin/](http://localhost:8012/admin/):

![Admin Login](img/admin_login.png)
![Admin Users](img/admin_users.png)

## Get Started

Start FastID and create an OAuth application in the [admin panel](http://localhost:8012/admin/app/create).
Set its redirect URI to `http://localhost:8742/callback`.

### Interactive demo

Explore the complete login flow, granular consent, userinfo, tokens, refresh and OIDC discovery in a standalone demo:

```bash
cp examples/demo/.env.example .env.demo
chmod 600 .env.demo
# Set FASTID_DEMO_CLIENT_ID and FASTID_DEMO_CLIENT_SECRET in .env.demo
.venv/bin/uvicorn examples.demo.app:app --host localhost --port 8742
```

Open [http://localhost:8742](http://localhost:8742). Request email, name or offline access, then choose which
permissions to grant on FastID's consent screen. The dashboard compares requested and granted scopes, verifies
ID tokens using JWKS, and lets you refresh tokens and reload userinfo.

The demo keeps tokens on its server and stores only an opaque session ID in the browser cookie. It is intended for
local use with one worker; restarting clears its in-memory sessions. Logging out of the demo does not revoke tokens
or end the FastID session.

See the [examples guide](examples/README.md) for setup and scenarios. Minimal integrations live in
[`examples/basic/`](examples/basic/): HTTPX and FastLink examples both demonstrate state validation and PKCE.
The original `examples/httpx.py` and `examples/fastlink.py` entry points remain available.

**Made with ❤️**
