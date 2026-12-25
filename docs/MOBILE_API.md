# Finova mobile API (v1)

JSON API for the Finova mobile app, mounted at `/api/v1/`. Code: `apps/api/`. Tests: `tests/test_api.py`.

The API is a thin layer over the same services the web app uses (`apps/wallet/services.py`, `apps/wallet/custody.py`, `apps/money_requests/services.py`, `apps/accounts/services.py`). It never bypasses them, so permission checks, `require_activity_access` (active account, verified email, approved KYC), daily limits, idempotency, rate limits and audit logging behave the same on web and mobile.

## Conventions

- Request bodies are JSON with `Content-Type: application/json`. Other content types get `415`.
- Every path ends with `/`. Unknown paths return a JSON `404`.
- Money is never a float. Amounts are sent as decimal strings (`"12.50"`, at most two decimals) and returned as `{"minor": 1250, "currency": "USDT", "display": "12.50"}`.
- Counterparties are shown as `{"name", "transfer_key"}`. Other users' email addresses are never returned.
- Lists are paginated with `?page=` and `?page_size=` (max 50) and return `{results, page, page_size, total_pages, total, has_next}`.
- Responses carry `Cache-Control: no-store`.

### Errors

All errors share one shape:

```json
{"error": {"code": "validation_error", "message": "Check the highlighted fields.", "fields": {"amount": ["This is more than your available USDT."]}}}
```

| Status | Codes |
| --- | --- |
| 400 | `validation_error`, `invalid_json`, `invalid_field`, `invalid_page`, `invalid_filter`, `draft_required`, `draft_invalid`, `recipient_unavailable` |
| 401 | `not_authenticated`, `invalid_credentials`, `invalid_refresh_token` |
| 403 | `forbidden`, `kyc_required`, `email_unverified`, `invalid_password` |
| 404 | `not_found` |
| 405 | `method_not_allowed` |
| 409 | `kyc_already_submitted` |
| 410 | `draft_expired` |
| 413 | `too_large` |
| 415 | `unsupported_media_type` |
| 429 | `rate_limited` (with `Retry-After` header and `retry_after` field) |
| 503 | `temporarily_unavailable`, `custody_unavailable`, `email_unavailable`, `kyc_unavailable` |

Messages are safe to show to users.

## Authentication

Send `Authorization: Bearer <access_token>` on every authenticated request. Session cookies are ignored on `/api/` paths (the middleware resets the user to anonymous first), which is why API views can skip CSRF safely.

- **Access token**: opaque, prefix `fna_`, valid 15 minutes (`API_ACCESS_TOKEN_SECONDS`).
- **Refresh token**: opaque, prefix `fnr_`, valid 30 days (`API_REFRESH_TOKEN_SECONDS`), rotated on every use. Presenting an already-rotated refresh token is treated as theft: the whole device session is revoked and audited as `api.refresh_reuse`.
- **Device session**: at most 90 days in total (`API_SESSION_MAX_SECONDS`), at most 10 active per user (oldest revoked first).
- Only SHA-256 digests of tokens are stored (`apps.api.models.MobileSession`).
- Every session is bound to the user's password hash. Changing or resetting the password, or deactivating the account, invalidates all device sessions.
- The app stores tokens only in the iOS Keychain / Android Keystore via `expo-secure-store`.

## Rate limits

Enforced by `security/rate_limits.py` (Redis-backed, fail closed in production):

| Path | Limit |
| --- | --- |
| `auth/login/` | 30 per IP and 10 per email, per 5 minutes (shared with web login) |
| `auth/register/` | 5 per IP per hour |
| `auth/password-reset/` | 5 per IP per hour |
| `auth/refresh/` | 60 per IP per 5 minutes |
| `auth/verify-email/` | 3 per user per hour |
| Any authenticated write | 60 per user per minute |
| `transfers/confirm/`, `custody/withdrawals/confirm/`, `money-requests/<id>/accept/`, `tasks/<id>/fund/`, `tasks/<id>/release/`, `me/delete/` | additionally 10 per user per 5 minutes |
| Writes under `assistant/` | additionally 15 per user per minute (shared with the web assistant) |

## KYC gating

When `KYC_ENFORCEMENT_ENABLED` is on, users without approved KYC are view-only. Any write outside `auth/`, `me/`, `kyc/` and `meta/` returns `403 kyc_required` before reaching the view. The services check again.

## Money confirmations

Money never moves in one call. Each flow is review, then confirm:

1. `.../preview/` validates input with the same Django form the web uses and returns a signed `draft_token` (valid 10 minutes, bound to the user, carries its own idempotency key). No money moves.
2. `.../confirm/` takes `{"draft_token", "password"}`. The password is checked server-side (`403 invalid_password`), then the service posts with `step_up_verified=True`.

Confirming the same draft twice returns the same transfer or withdrawal; it never posts twice. The app adds a device biometric prompt (Face ID, fingerprint, or device passcode) before sending the password, where the device supports it. Biometrics never replace the password.

## Endpoints

### Meta

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| GET | `meta/` | No | `{api_version, min_app_version, kyc_enforced, custody_networks}`. The app blocks itself when its version is below `min_app_version` (`API_MIN_APP_VERSION`). |

### Auth and devices

| Method | Path | Auth | Body | Response |
| --- | --- | --- | --- | --- |
| POST | `auth/login/` | No | `email, password, device_name?, platform? (ios, android)` | `200 {tokens, user}`; `401 invalid_credentials` |
| POST | `auth/register/` | No | `name, email, password, password_confirm, device_name?, platform?` | `201 {tokens, user, verification_email_sent}`; field errors use these names |
| POST | `auth/refresh/` | No | `refresh_token` | `200 {tokens, user}`; `401 invalid_refresh_token` |
| POST | `auth/logout/` | Yes | none | Revokes this device |
| POST | `auth/password-reset/` | No | `email` | Always `202`, so accounts cannot be enumerated. The emailed link opens the web reset page. |
| POST | `auth/verify-email/` | Yes | none | `{sent, already_verified}` |
| GET | `auth/sessions/` | Yes | | Active devices, with `current` flag |
| DELETE | `auth/sessions/<uuid>/` | Yes | | Revoke one of your devices (POST also accepted) |

`tokens` is `{access_token, access_expires_at, refresh_token, refresh_expires_at, token_type, session_id}`.

### Account

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| GET | `me/` | | `{user}`: email, name, public_name, transfer_key, is_verified, country, country_name, local_currency, timezone, kyc, can_move_money |
| PATCH | `me/` | `name?, country? (ISO 3166 alpha-2, or empty), timezone?` | Same validation as web settings |
| GET | `countries/` | | Public. `[{code, name, currency}]` for the country picker |
| POST | `me/delete/` | `password, confirm: true` | Deactivates the account (`apps.accounts.services.deactivate_account`) and revokes every device |
| GET | `kyc/` | | `{kyc, document_types}` |
| POST | `kyc/` | **multipart/form-data**: `legal_name, date_of_birth (YYYY-MM-DD), country_code, document_type (PASSPORT, NATIONAL_ID, DRIVING_LICENCE), document_number, consent=true` and files `document_front`, `document_back` (NID and driving licence only), `face_still`, `face_video` | `201`; `409` when already pending or approved; `415` for a JSON body. See *Identity verification media* below |
| GET | `activity/` | | Your audit events, paginated |

### Wallet and transfers

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| GET | `wallet/` | | USDT balance, reserved, available, legacy read-only balances (each with `usd_equivalent` at today's rate, or null), daily limit, ready custody networks |
| GET | `wallet/ledger/` | | Your ledger entries, newest first |
| GET | `transfers/` | | Transfers you sent or received |
| GET | `transfers/<uuid>/` | | `404` unless you are a party |
| POST | `transfers/preview/` | `recipient_key, amount` | Returns `draft_token`, recipient, amount, limits. Needs verified email |
| POST | `transfers/confirm/` | `draft_token, password` | `201 {transfer}` |

### Money requests

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| GET | `money-requests/?role=incoming\|outgoing\|all&status=` | | Paginated |
| POST | `money-requests/` | `payer_key, amount, note?` | `201`. Service limits: 5 per hour, 20 per day |
| GET | `money-requests/<uuid>/` | | Parties only |
| POST | `money-requests/<uuid>/accept/` | `password` | Payer only; pays immediately |
| POST | `money-requests/<uuid>/decline/` | | Payer only |
| POST | `money-requests/<uuid>/cancel/` | | Requester only |

### USDT custody (TON, Polygon via Fireblocks)

Disabled until every Fireblocks setting is configured; until then `enabled` is false, deposit addresses return `400`, and withdrawal previews return the address assessment with `draft_token: null`.

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| GET | `custody/` | | Networks with warnings, fees, minimums, your deposit addresses |
| POST | `custody/deposit-address/` | `network (TON, POLYGON)` | `201 {network, address, tag}` |
| GET | `custody/deposits/` | | Paginated |
| GET | `custody/withdrawals/` | | Paginated |
| GET | `custody/withdrawals/<uuid>/` | | Owner only |
| POST | `custody/withdrawals/preview/` | `network, destination, amount, confirm_network: true` | Runs the same address and watchlist assessment as web |
| POST | `custody/withdrawals/confirm/` | `draft_token, password` | `201 {withdrawal}`; reserves amount plus fee, then the Celery worker submits it |

### AI assistant

Writes go through `apps/assistant/services.py` (`respond_to_message`, `rename_conversation`, `set_conversation_starred`, `delete_message`, `delete_conversation`) and `apps/research/dispatch.queue_research`. Authenticated writes under `assistant/` share the web limit of 15 per user per minute.

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| GET | `assistant/conversations/?starred=1\|0` | | Your active chats, paginated (`starred=1` ordered by star time, `0` excludes starred) |
| POST | `assistant/conversations/` | `content` (1 to 4000 chars) | Creates the chat and runs the assistant; `201 {conversation, messages, sources}`. The same message within 15 seconds returns the existing chat (`200`) |
| GET | `assistant/conversations/<uuid>/` | | Chat with its last 100 messages and up to 30 research sources |
| PATCH | `assistant/conversations/<uuid>/` | `title?`, `starred?` (boolean) | Rename and star |
| DELETE | `assistant/conversations/<uuid>/` | | Soft delete, as on web |
| POST | `assistant/conversations/<uuid>/messages/` | `content` | Sends a message and returns the updated chat. An identical message within 5 seconds is ignored |
| DELETE | `assistant/conversations/<uuid>/messages/<id>/` | | Replaces the message with "Message deleted" |
| POST | `assistant/conversations/<uuid>/research/` | | `202 {started, detail}`; `400` when no search provider is configured |
| POST | `assistant/conversations/<uuid>/save-budget/` | | `201 {budget}` draft estimate |
| POST | `assistant/conversations/<uuid>/save-plan/` | | `201 {plan}` draft plan |
| POST | `assistant/sources/<uuid>/fetch/` | | `202`; queues evidence fetching for one of your sources |
| GET | `assistant/apps/` | | Active partner apps |
| GET | `assistant/apps/<slug>/` | | Partner app and up to 50 in-stock products |

Voice input on mobile uses the phone keyboard's dictation, so there is no audio endpoint and the app requests no microphone permission.

### Budgets and plans (read-only, as on web)

| Method | Path | Notes |
| --- | --- | --- |
| GET | `budgets/` | Your estimates, paginated |
| GET | `budgets/<uuid>/` | Range (null when unknown), line items, assumptions, exclusions, sources |
| GET | `plans/` | Your plans, paginated |
| GET | `plans/<uuid>/` | Requirements, deliverables, dependencies, risks, next actions |

### Shopping

Checkout stays off until a production payment processor is configured (`checkout_available` is always `false`), matching the web.

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| GET | `shopping/search/?query=&currency=` | | In-stock catalog items, cheapest first |
| POST | `shopping/items/<id>/proposal/` | `quantity` (1 to 100, default 1) | `201 {proposal}`: an immutable snapshot valid for 30 minutes. Needs verified email |
| GET | `shopping/proposals/` | | Your proposals |
| GET | `shopping/proposals/<uuid>/` | | Owner only |
| POST | `shopping/proposals/<uuid>/approve/` | `fingerprint` | Approves only if the terms still match the fingerprint |

### Tasks (AgentGuard)

Shared services: `create_task`, `submit_artifact`, `record_verification`, `fund_task`, `release_task`, `dispute_task` in `apps/agentguard/services.py` (the web views use the same functions). Funding reserves the owner's USDT and release pays the worker, so **the API requires the account password for both**; the app adds device biometrics. Both paths also get the sensitive-action limit (10 per user per 5 minutes).

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| GET | `tasks/?role=all\|owner\|worker` | | Tasks you created or were assigned |
| POST | `tasks/` | `worker_key, title, deadline (YYYY-MM-DDTHH:MM, UTC), budget, allowed_tools, allowed_actions, acceptance_criteria` (one per line) | `201`, task in `READY` |
| GET | `tasks/<uuid>/` | | Task, policy, criteria, artifacts, latest verification, payment, `can` flags for the UI, activity |
| POST | `tasks/<uuid>/submit/` | `text` (1 to 20000 chars) | Worker only. File uploads stay on the web form |
| POST | `tasks/<uuid>/verify/` | `verdict (PASS, FAIL, INCONCLUSIVE), notes` | Owner only, after a submission |
| POST | `tasks/<uuid>/fund/` | `amount, password` | Owner only; within the policy budget |
| POST | `tasks/<uuid>/release/` | `password` | Owner only; needs a passing verification |
| POST | `tasks/<uuid>/dispute/` | `reason` | Either party, while funded |

## Identity verification media

KYC needs document photos and a guided face video, on web (`/accounts/kyc/`) and mobile alike:

| File | Accepted | Size |
| --- | --- | --- |
| `document_front` | JPEG or PNG: passport photo page, or the front of a national ID (NID) or driving licence | 10 KB to 8 MB |
| `document_back` | JPEG or PNG; required for `NATIONAL_ID` and `DRIVING_LICENCE` | 10 KB to 8 MB |
| `face_still` | JPEG or PNG, facing the camera | 10 KB to 8 MB |
| `face_video` | WebM, MP4 or MOV, about 9 seconds without sound: look straight, turn left, turn right | 50 KB to 30 MB |

Types are checked from the file's leading bytes, not its name or declared type. Each file is encrypted with AES-GCM under `KYC_DATA_KEY` (authenticated data binds it to the user, record and kind) and written with a random name under `KYC_MEDIA_ROOT`. Administrators with the `view_identity_document` permission see the photos and play the video on the verification page in Django admin; every view is audited as `kyc.media_viewed`. A resubmission replaces earlier files, and account deletion removes them. Files are deleted 30 days after the approval or rejection by `python manage.py apply_retention` (run it daily); the record, file hashes and audit trail remain. Submissions are limited to 5 per user per hour.

Automated checks are pluggable (`apps/accounts/kyc_checks.py`). With `KYC_CHECK_PROVIDER` empty, review is manual. A configured provider runs in Celery after each submission and stores an `IdentityCheck` (status, score, reference) shown to reviewers; it never approves or rejects on its own.

## Currency and local estimates

All balances, prices and payments are USD/USDT. BDT and CNY are no longer price currencies: migrations `shopping 0005` and `budgets 0004` repriced older items to USD at the latest rate, and older BDT/CNY wallet balances stay as read-only ledger history.

A user's `country` picks a local currency (from Unicode CLDR via Babel). `user.local_currency` is `null` when no country is set, the country uses USD, or no rate is stored yet; otherwise:

```json
{"currency": "BDT", "per_usd": "122.25", "digits": 2, "updated_at": "2026-11-22T00:02:31+00:00",
 "attribution": {"text": "Rates By Exchange Rate API", "url": "https://www.exchangerate-api.com"}}
```

Clients show `about <amount x per_usd> <currency>` next to USD amounts, and must show the attribution link wherever estimates appear (a condition of the free ExchangeRate-API endpoint). Estimates are display-only and never used to move money.

Rates come from ExchangeRate-API: the open endpoint `https://open.er-api.com/v6/latest/USD` by default, or `https://v6.exchangerate-api.com/v6/<key>/latest/USD` when `EXCHANGERATE_API_KEY` is set. They update once a day. When stored rates are older than `FX_MAX_AGE_HOURS`, the next request queues one Celery refresh; `python manage.py refresh_fx_rates` refreshes on demand (suitable for a daily cron).

## Audit events added

`api.session_created`, `api.session_revoked`, `api.refresh_reuse`. Existing events (`transfer.posted`, `money_request.*`, `custody.*`, `kyc.submitted`, `account.deactivated`) are recorded by the shared services.

## Settings

| Variable | Default | Purpose |
| --- | --- | --- |
| `API_ACCESS_TOKEN_SECONDS` | `900` | Access token lifetime |
| `API_REFRESH_TOKEN_SECONDS` | `2592000` | Refresh token lifetime (30 days) |
| `API_SESSION_MAX_SECONDS` | `7776000` | Absolute device session lifetime (90 days) |
| `API_MIN_APP_VERSION` | `1.0.0` | Oldest app version allowed to run |
| `KYC_MEDIA_ROOT` | `media/kyc` | Private, persistent folder for encrypted identity photos and videos |
| `KYC_CHECK_PROVIDER` | empty | Automated identity check adapter name; empty means manual review |
| `EXCHANGERATE_API_KEY` | empty | Optional ExchangeRate-API key. Empty uses the free open endpoint (attribution required) |
| `FX_AUTO_REFRESH` | `True` | Queue a background refresh when rates are stale |
| `FX_MAX_AGE_HOURS` | `26` | Age after which rates count as stale |
| `FX_TIMEOUT_SECONDS` | `10` | Provider request timeout |

The app talks to the same host as the web app, so `DJANGO_ALLOWED_HOSTS` and TLS need no extra entries. No CORS configuration is required: native apps are not subject to browser CORS.
