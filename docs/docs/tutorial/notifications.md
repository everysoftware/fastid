# Notifications and verification

FastID sends email and Telegram messages for welcome notifications and verification codes. Templates are stored in the database; successful sends create notification records visible in the admin panel. Delivery runs in application background tasks, without a separate durable job queue.

## SMTP email

Configure the SMTP connection:

```dotenv
FASTID_SMTP_ENABLED=true
FASTID_SMTP_SSL=true
FASTID_SMTP_HOST=smtp.example.com
FASTID_SMTP_PORT=465
FASTID_SMTP_AUTH=true
FASTID_SMTP_USERNAME=account@example.com
FASTID_SMTP_PASSWORD=your-smtp-password
FASTID_SMTP_FROM_EMAIL=identity@example.com
FASTID_BRANDING_NOTIFY_FROM=Your identity service
```

`FASTID_SMTP_FROM_EMAIL` defaults to the SMTP username; the branding setting supplies the sender display name. `FASTID_SMTP_SSL` selects implicit SSL. The configuration does not expose a STARTTLS option.

SMTP is optional and disabled by default (`FASTID_SMTP_ENABLED=false`) in the default Compose stack, so FastID starts and serves authentication without any SMTP dependency. For local development, `compose-dev.yml` adds Mailpit on port 1025 and enables SMTP; open `http://localhost:8025` to read captured messages, including verification codes. Mailpit is a local capture service, not external email delivery.

## Telegram delivery

```dotenv
FASTID_TELEGRAM_NOTIFICATION_ENABLED=true
FASTID_TELEGRAM_BOT_TOKEN=your-bot-token
```

Create and configure the bot with BotFather. The user needs a Telegram contact known to FastID, and the bot must be permitted to send to that user. Delivery settings are separate from the Telegram OAuth Provider credentials used for login.

Contact priority defaults to Telegram before email (`FASTID_CONTACT_PRIORITY={"telegram":0,"email":1}`). Selecting a preferred contact is not automatic retry/failover if its delivery fails. Verify that enabled channels and user contact data agree.

## Templates

Edit **Settings → Email Templates** and **Telegram Templates** in the admin panel. Email templates include a `base` template and content templates such as `welcome` and `code`; each email record has a subject and Jinja source. Templates render user data and supplied context; OTP templates receive `code`. Treat template editing as trusted operator access.

## OTP flow

`/api/v1/otp/send` selects a contact and sends a verification code. `/api/v1/otp/verify` consumes the code and creates a short-lived verification token/cookie. Recovery can locate the user by email; authenticated account actions use the account's contacts. Codes and verification tokens expire after 300 seconds by default, configured with `FASTID_VERIFICATION_CODE_EXPIRES_IN` and `FASTID_JWT_VERIFY_TOKEN_EXPIRES_IN`.

See the [API guide](api.md) and live Swagger UI for action-specific request schemas. Ensure notification delivery works before relying on password recovery, email changes or other verified actions.
