# Account-event webhooks

Configure destinations under **Admin → Settings → Webhooks**. Each webhook belongs to an app and has an event type, destination URL and shared signing secret. FastID selects destinations by event type and sends them from application background tasks.

## Events and delivery records

Supported types are `user_registration`, `user_login`, `user_update_profile`, `user_change_email`, `user_change_password` and `user_delete`. Payloads contain an `event` envelope (`event_type`, `event_id`, `timestamp`) and event-specific `data`. Login events are emitted by the password login and user token-authorization routes; their presence is not a promise of a complete login audit across every authentication path.

**Webhook Events** stores each delivery's request headers/body, HTTP status and response content. These records are read-only in the admin panel. Delivery uses in-process background execution; the service does not provide a durable retry queue or replay UI. Consumers should handle duplicate events and their own processing failures.

## Verify signatures

The defaults are:

| Setting | Default |
| --- | --- |
| `FASTID_WEBHOOK_SIGNATURE_ALGORITHM` | `sha256` |
| `FASTID_WEBHOOK_SIGNATURE_HEADER` | `X-Webhook-Signature` |
| `FASTID_WEBHOOK_TIMESTAMP_HEADER` | `X-Webhook-Timestamp` |
| `FASTID_WEBHOOK_ID_HEADER` | `X-Webhook-Id` |
| `FASTID_WEBHOOK_TOLERANCE_SECONDS` | `300` |
| `FASTID_WEBHOOK_PAGE_EXPIRES_IN_SECONDS` | `60` (destination cache) |

To reproduce the signature, serialize the parsed JSON body with sorted keys and compact separators (Python: `json.dumps(payload, sort_keys=True, separators=(",", ":"))`). Prefix it with the delivery ID and Unix timestamp as `id.timestamp.json`. Compute HMAC with the shared secret and configured hash, then compare the hexadecimal digest in constant time. The header delivery ID differs from the payload's event ID.

Reject timestamps outside your accepted tolerance and deduplicate delivery/event IDs. The helper `fastid.security.webhooks.verify_headers` verifies the signature and timestamp using the service settings; consumers still need their own replay/deduplication storage. Algorithms supported by configuration are `sha256`, `sha512` and `sha1`; retain SHA-256 unless you have an explicit compatibility requirement.
