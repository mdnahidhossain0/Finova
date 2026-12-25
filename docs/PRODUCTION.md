# Production deployment and operations

Updated: 18 October 2026.

This repository includes a hardened deployment configuration. The running localhost
stack still uses development settings. External USDT custody and partner checkout
remain unavailable; production deployment is not proof of a completed financial launch.

## Runtime and secrets

Copy `.env.production.example` to `.env.production` and populate it through your
secret manager. Never commit real environment files. Use independent random Django,
KYC, and provider encryption keys. Keep encrypted recoverable copies outside the
application host. Losing a key makes retained ciphertext unreadable. Existing KYC
ciphertext must retain its original key; changing `KYC_DATA_KEY` requires controlled
re-encryption. AI credentials have versioned keys: keep old versions until migrated.

KYC document photos and face videos are encrypted with the same key and stored under
`KYC_MEDIA_ROOT` (default `/app/media/kyc`, inside the private media volume). Run
`python manage.py apply_retention` daily: it deletes these files 30 days after the review
decision. Back up the volume only with the same encryption and access controls as the
database.

Production settings require explicit hostnames, a high-entropy Django secret,
database password, a valid 32-byte KYC key, Redis cache URL, SMTP host, and sender.
KYC enforcement and secure cookies are always enabled in this settings module.

Use certificate verification for remote PostgreSQL, mounting the CA referenced by
`PGSSLROOTCERT`. Give the web/worker database role only application privileges;
run migrations with a separate role able to create constraints, functions and triggers.
Use authenticated TLS connections to remote Redis and the Celery broker.
Rate limits use a shared Redis cache and fail closed if it is unavailable.

## Deployment

The standalone production Compose file expects external PostgreSQL, Redis and SMTP.
It uses Gunicorn, contains no development mounts, and never runs `ensure_superuser`.
Create the first administrator interactively. Protect administrator access with MFA
at your identity provider or access proxy before exposing it publicly.

For Railway, use the `Dockerfile.production` image for both the web and Celery worker
services. Configure `python manage.py migrate --noinput` as the web service's
pre-deploy command, set the web health check to `/health/`, and provide Railway's
`DATABASE_URL`, `REDIS_URL`, and assigned public domain as described in the README's
Railway deployment section. The image builds the frontend and collects static assets
at web startup; migrations are deliberately not run by every replica.

```sh
docker compose -f compose.production.yaml build
docker compose -f compose.production.yaml run --rm web python manage.py check --deploy --fail-level WARNING
docker compose -f compose.production.yaml run --rm web python manage.py migrate --noinput
docker compose -f compose.production.yaml run --rm web python manage.py createsuperuser
docker compose -f compose.production.yaml up -d
docker compose -f compose.production.yaml exec web python manage.py runtime_health
docker compose -f compose.production.yaml exec web python manage.py reconcile_ledger
```

Back up before migration and run a single migration process before starting replicas.
Migrations never merge duplicate users, erase financial history, or silently repair
balances. Case-insensitive email collisions stop migration for explicit resolution.
Existing KYC consent dates are retained from submission.

Terminate HTTPS at a trusted reverse proxy; the web port binds to loopback.
Enable `DJANGO_BEHIND_HTTPS_PROXY` only when that proxy overwrites client-supplied
`X-Forwarded-Proto`. Set `TRUSTED_PROXY_IPS` to the actual peer addresses Django sees
and have the proxy overwrite `X-Real-IP`. Never trust arbitrary forwarded headers.
Example Nginx proxy headers:

```nginx
proxy_set_header Host $host;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Real-IP $remote_addr;
proxy_pass http://127.0.0.1:8000;
```

Configure certificate renewal, proxy size/time limits, worker monitoring, alerts,
and log retention. Do not log authentication tokens, identity documents, cookies,
authorization headers, or request bodies. Gunicorn access logging is disabled because
verification and recovery tokens appear in URLs.

WhiteNoise serves hashed static assets. Private media lives in its own volume;
do not expose it through a public web-server alias. Provide encrypted storage/backups.
The public health endpoint checks PostgreSQL; `runtime_health` also checks the cache.
Worker/broker monitoring is an additional infrastructure responsibility.

## AI and research

1. Configure `AI_CREDENTIAL_KEYS` and `AI_CREDENTIAL_ACTIVE_KEY_VERSION` using an
   independent AES-256 key. Preserve old versions needed to decrypt existing records.
2. Save and enable a provider in Operations → AI providers. Supply its exact model
   name and API key. Only a superadmin can edit these configurations.
3. Set `AI_PROVIDER_CONFIG_NAME` to that exact saved name and restart web/worker.
4. Custom OpenAI-compatible endpoints require an exact HTTPS hostname allowlist and
   an API-version base path. Requests use public DNS pinning, port 443, bounded
   responses, timeouts, and no redirects.
5. Test with synthetic shopping text and confirm Connected AI appears. Live model
   inference cannot be verified until valid credentials and a model are configured.

OpenAI uses the Responses API with strict JSON schema and `store:false`, following
[official structured-output documentation](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses).
Groq/compatible chat and Gemini replies also undergo strict local validation;
see [Groq JSON output](https://console.groq.com/docs/structured-outputs) and
[Gemini text generation](https://ai.google.dev/gemini-api/docs/text-generation).
Select a model supporting the provider's requested JSON mode.

The gateway sends bounded conversation text and requirements. It does not automatically
attach profile, KYC, balance, or ledger data. Common email, transfer-key, credential,
and long numeric identifier patterns are redacted from prompt text. This is not a
complete detector for sensitive information typed into chat: disclose provider data
handling to users and discourage entering secrets. Raw prompts and credentials are
not included in application audit events.

Malformed, refused, incomplete, or unavailable replies fall back to a labeled guided
response. Outbound failures trigger a short cooldown. The two-question conversation
limit persists even when messages are deleted. AI can propose research/drafts but
cannot move money, approve KYC, or bypass confirmation and domain checks.

Ollama and its documented commented configuration remain available for explicit
activation. A managed provider is not selected by default.

Configure web search independently. The assistant queues research after collecting
enough information and after its database transaction commits. Pending submissions
are deduplicated; queued requests count toward the hourly quota. Broker failure
produces a clear conversation message. Workers recheck active account, KYC, and
conversation deletion before publishing results. Tests clear live provider/search
selections, so the test suite cannot consume configured provider credentials.

## Assistant connections and commerce agent

Users connect platforms from Assistant → Connections (`/assistant/apps/`). Each
connection is a per-user OAuth authorization-code grant with PKCE (S256) and a
one-time `state` kept in the server-side session. Access and refresh tokens are
encrypted with the same versioned AES-256-GCM keys as AI provider credentials
(`AI_CREDENTIAL_KEYS`), bound to the connection, owner, provider and field, and
are never rendered. Disconnecting revokes at the provider (best effort) and wipes
both ciphertexts. Users can narrow, but never widen, what each connection allows.

1. Sandbox stores (Volt Electronics, Bazaarline, SkyRoute, StayNest, TiffinGo) are
   fictional, served by this app, and simulate carts, orders and booking holds.
   Production keeps them off unless `CONNECTORS_SANDBOX_ENABLED=True`.
2. Google (Gmail read-only, Calendar) turns on when `GOOGLE_OAUTH_CLIENT_ID` and
   `GOOGLE_OAUTH_CLIENT_SECRET` are set. Register
   `<origin>/assistant/connections/google/callback/` as the redirect URI, and set
   `CONNECTORS_REDIRECT_BASE` when the public origin differs from the request host.
   Google calls go through the pinned outbound client to fixed Google hosts.
3. Assistant tasks (`/assistant/tasks/`) are planned from the user's words. The
   configured AI gateway model may read the request into a fixed JSON schema, but
   the step graph, the approval gates and every money amount come from code and
   the user's own text; any model failure falls back to the built-in planner.
4. Search and comparison run on their own in the Celery worker (restart the worker
   after deploying). Adding to a cart, placing an order, holding a booking or
   creating a calendar event stops for an approval of a fingerprinted snapshot that
   expires after `AGENT_APPROVAL_TTL_MINUTES`. Prices are re-read before the action
   and any change cancels it. The agent never moves USDT, ledger or Web3 funds.

## Database and access rules

Users without approved KYC can browse. Unsafe requests, financial/assistant services,
and workers enforce activity access. Profile, KYC, account deletion, recovery and
logout stay accessible. Unavailable actions are visibly disabled in the UI; server
checks remain authoritative with JavaScript disabled.

Transfers combine single-writer idempotency locks with ordered wallet locks. The
daily-limit check occurs inside the sender wallet lock. Both participants/wallets
must be active, with financial participants having verified email and approved KYC.
Database constraints enforce positive amounts, distinct parties, supported
currencies/statuses, one active policy, and unique budget revisions.

Deferred PostgreSQL triggers require balanced single-currency postings at commit
and then seal them. Posted transactions and entries cannot be edited or extended
through normal SQL. Corrections require new balanced transactions. Financial,
approval, verification, and policy history is read-only in admin; services retain
the authoritative mutation path.

`reconcile_ledger` checks posting balance, currency matching, reserve bounds and
wallet projections against entries. Legacy balances inserted outside the ledger
are reported. Never zero or overwrite them automatically: review original evidence
and post an authorized opening/correction transaction before launch.

Address screening (`apps/wallet/intelligence.py`) uses checksums from official
[TON address formats](https://docs.ton.org/foundations/addresses/formats) and
[EIP-55 checksums](https://eips.ethereum.org/EIPS/eip-55) for Polygon (`apps/wallet/networks.py`).
It rejects TON testnet flags and the USDT token contracts as destinations, and matches
equivalent TON encodings against local rules. Raw TON and all-lowercase Polygon
addresses have no checksum. A Polygon address cannot be told apart from an Ethereum or
BNB Chain address, so users must confirm the network. These checks do not establish on-chain
ownership, contract behavior, sanctions clearance, available funds, or transfer success.

## Verification and recovery

```sh
docker compose run --rm web pytest -q
docker compose run --rm web ruff check .
docker compose run --rm web bandit -q -r apps security config -x '*/migrations/*'
docker compose run --rm web pip-audit -r requirements/base.txt
docker compose run --rm web python manage.py makemigrations --check --dry-run
```

CI runs these checks on PostgreSQL. Tests include concurrent transfer limits,
unbalanced/tampered ledger writes, service-level KYC, CSRF, malformed AI responses,
address checksum errors, and production startup/deployment settings.

Maintain encrypted off-host database/media backups and point-in-time recovery.
Restore to an isolated database and run integrity checks before trusting a backup.
Retain keys separately. Record restore results, recovery objectives, and retention
decisions; a successful dump alone does not prove recovery.

## Web3 wallet

The non-custodial wallet at `/web3/` (ADR-0004) needs two production values:

- `ALCHEMY_API_KEY`: create an app at dashboard.alchemy.com and enable Ethereum,
  OP Mainnet, BNB Smart Chain, Polygon, Base, Arbitrum and (optionally) Sepolia.
  Restrict the key to your server's IP in the Alchemy dashboard.
- `REOWN_PROJECT_ID`: create a WalletConnect project at dashboard.reown.com and add your
  production domain to its allowlist.

Set `WEB3_TESTNETS_ENABLED=False` in production unless test networks are wanted.
`WEB3_WALLET_ENABLED=False` removes the page, relay and navigation entry; production
refuses to start without both values while the wallet is enabled.

`Dockerfile.production` builds the front end (`frontend/`) in a Node stage, runs its unit
tests, and copies the bundle to `static/web3/`. For local development run
`npm ci && npm run build` (or `npm run dev` to rebuild on change) inside `frontend/`.
Read-only checks against live networks: `LIVE_RPC=1 npx vitest run src/live.test.ts`.
`npm run verify:tokens` compares the reviewed token list with the live contracts.

## Fireblocks USDT custody

Custody stays off unless `FIREBLOCKS_ENABLED=True` and every setting in `.env.example`
is present. Any API host other than the sandbox also needs
`FIREBLOCKS_ALLOW_NON_SANDBOX=True`. Testnet and mainnet workspaces share API hosts,
so treat that flag as the approval to leave the sandbox.

Setup order:

1. Create the treasury vault, fund it with USDT and gas, and set its ID.
2. Find the exact USDT asset IDs with the Fireblocks List Assets API. Set
   `FIREBLOCKS_ASSET_TON` and `FIREBLOCKS_ASSET_POLYGON`, and confirm each contract
   matches `apps/wallet/networks.py`. Leave a network blank to keep it off.
3. Run `python manage.py fireblocks_check`.
4. Point a v2 webhook at `https://<host>/webhooks/fireblocks/` and set
   `FIREBLOCKS_WORKSPACE_ID`. Events from another workspace are refused.
5. Set the transaction authorization policy, AML screening, deposit confirmation
   policy, one-time address permission and Gas Station. Add a sweep from user vaults to
   the treasury vault, because withdrawals are paid from the treasury only.
6. Schedule `python manage.py reconcile_custody` every few minutes and alert on any
   withdrawal or deposit marked `REVIEW` in the admin.

Each user gets a separate vault and address per network. Webhooks only trigger a fresh
read from the Fireblocks API, and balances change only from that response. Withdrawals
reserve the amount and `CUSTODY_WITHDRAWAL_FEE_MINOR` first, and settle on `COMPLETED`.
The withdrawal ID is sent as `externalTxId`, so retries cannot create a second transfer.
Deposits round down to two decimals, and the remainder stays in custody. Conflicting
final statuses never change balances automatically; they go to manual review.
Addresses that require a memo are not supported.

## Installable web app (PWA)

The Django site is an installable Progressive Web App. Code: `apps/core/pwa.py`, `templates/pwa/`, the PWA section at the end of `static/css/app.css`, and the "Installed app" section of `static/js/app.js`. Icons in `static/images/pwa/` were generated from `static/images/finova-logo.png`.

- `/manifest.webmanifest`, `/sw.js` (root scope), `/offline/` and `/favicon.ico` are Django views. Asset URLs go through `static()`, so they carry WhiteNoise hashes in production. Run `collectstatic` before starting, as usual.
- The service worker precaches only `/offline/` (fetched without cookies) and its icon and script, and caches only versioned static files (`?v=` or a 12-character content hash). Pages, `/api/`, `/web3/rpc/`, `/media/`, `/accounts/`, `/admin/` and any `no-store` or `private` response are never stored.
- Its version is a hash of its own source plus the precached URLs. A deploy that changes either installs a waiting worker. Open pages show "A new version of Finova is ready. Reload", and the old cache is deleted when the new worker activates.
- Service workers need HTTPS (or localhost). No CSP change was needed: `worker-src` falls back to `script-src 'self'` and `manifest-src` to `default-src 'self'`.
- When the app runs installed on a phone (`display-mode: standalone`, up to 52rem wide), it shows a bottom tab bar and opens the menu as a bottom sheet.

## Outstanding launch requirements

- Configure production TLS/domain, SMTP, secrets, PostgreSQL/Redis, monitored workers,
  alerts, recovery, and retention procedures.
- Supply valid AI credentials/model and verify live inference, costs, behavior, errors,
  and provider privacy settings.
- Complete the Fireblocks custody launch steps below. Until custody is enabled, the
  on-chain screens only check addresses, and internal USDT balances have no on-chain backing.
- Review the 1:1 USD to USDT conversion before running it in production:
  `python manage.py convert_usd_to_usdt` reports the total, and `--apply` posts it.
  Reserved USD is skipped, so run it again after those reservations settle.
- Integrate contracted partner checkout before enabling purchases.
- Commission an independent security review of the Web3 wallet (vault encryption,
  relay, WalletConnect handling) before promoting it for real funds, and test
  biometric unlock on each target browser and device.
- Finish deployed HTTPS browser testing, administrator MFA/role review, independent
  security assessment, and applicable operational approvals.

## Feature-preservation audit

Preserved: authentication/recovery, private transfer keys, reviewed internal transfers,
money requests, assistant/message deletion, partner catalogs, budgets/plans, portfolio
calendar, risk history, KYC review, task holds/releases/disputes and operator audit views.

Extended: validation, service/worker access checks, throttling, database constraints,
locking and ledger seals, provider adapters, outbound privacy controls, queue failure
handling, deployment configuration, and accessible UI feedback.

Intentional hardening changes: verification-email sending requires POST/CSRF;
service-controlled financial/policy/approval history is read-only in admin; corrupted
addresses and expired approvals fail validation. No integration was removed and
unavailable custody/checkout features are not presented as successful operations.

## Local verification record

The final automated suite passed 118 tests, including PostgreSQL concurrency and
database-trigger checks. Migration drift checks reported no changes.

The production Docker image built successfully; its Gunicorn health endpoint returned
healthy with a connected database. Static collection and Django deployment checks
passed using complete synthetic verification settings. Ruff and Bandit passed, and
pip-audit reported no known vulnerabilities in the pinned runtime dependencies.
A PostgreSQL dump was restored into an isolated temporary database; posting, wallet
projection, currency and reserve integrity checks passed on both source and restore.

The embedded browser rendered the sign-in and recovery screens without console
errors, but its sign-in submission used `Origin: null` and was rejected by CSRF.
Native input gave the same result. This was not bypassed. Automated tests verify that
valid same-origin sign-in succeeds and null-origin submission fails. Authenticated
desktop/mobile browser acceptance testing still needs a standard-origin browser
against the deployed HTTPS application.
