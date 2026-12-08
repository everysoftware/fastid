# Accounts and profile

## Registration and sign in

FastID provides `/register`, `/login` and `/restore` pages. Users can register with their name, email and password, sign in with their credentials, recover access through verification codes, or choose an enabled [social provider](social.md). The login flow can continue to a requesting OAuth application after authentication.

![Sign in](../img/screenshots/login.png)

## Profile

The account menu opens `/profile` for first and last name and an account photo. Photo upload accepts JPEG, PNG or WebP, up to 5 MB and 16 megapixels. Animated images are rejected. FastID normalizes accepted images to 256×256 WebP and removes embedded metadata. Users can replace or remove their photo.

![Profile](../img/screenshots/profile.png)

The photo belongs to the FastID account and is stored in the database. It is not a public image URL and is not included in OAuth userinfo or ID tokens. See the [avatar API](api.md#avatars) for first-party integrations.

## Settings and verification

`/settings` groups email, password, two-factor authentication, passkeys, connected services and account deletion. Users can connect and disconnect supported providers. Changing email or password and deleting an account go through the verification flow. Configure a working [notification channel](notifications.md) so users can receive the necessary OTP codes. Password recovery starts at `/restore`.

![Account settings](../img/screenshots/settings.png)

## Two-factor authentication (TOTP)

Open `/settings/two-factor` to enable RFC 6238 TOTP authentication with Google Authenticator, 1Password, Authy, Bitwarden or any compatible authenticator app. FastID generates an inline SVG QR code and manual secret key, encrypts the secret at rest, prevents 30-second code replay, and issues 8 single-use recovery codes upon confirmation. When 2FA is active, `/login` and OAuth `/authorize` prompt for a 6-digit authenticator code, a recovery code, or a registered passkey.

![Two-factor authentication](../img/screenshots/two-factor.png)

## Passkeys (WebAuthn)

Open `/settings/passkeys` to register, rename or remove WebAuthn / FIDO2 passkeys (Touch ID, Face ID, Windows Hello or hardware security keys). Passkeys support both one-click passwordless sign-in on `/login` and `/authorize` and verification as a second factor alongside TOTP.

![Passkeys](../img/screenshots/passkeys.png)

Account deletion removes the active user record. Version history, notification and webhook delivery records have separate storage behavior; operators must define their retention and removal procedures. The current service does not provide a scheduled retention/purge system.

## Language

English (`en`) and Russian (`ru`) are available. FastID chooses language in this order: valid `?lang=`, the `lang` cookie, the browser's `Accept-Language`, then `FASTID_DEFAULT_LOCALE` (default `en`). Choosing a language through the query parameter remembers it for a year. Responses include `Content-Language`.
