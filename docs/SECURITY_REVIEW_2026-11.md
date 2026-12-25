# Security review, November 2026

Scope: the Django backend (`apps/`, `security/`, `config/`), the mobile token API, the React
Native app in `mobile/`, the non-custodial Web3 wallet in `frontend/` and its relay in
`apps/web3/`. Method: code reading of every view, service and middleware on the money,
identity and access paths, then a failing regression test for each finding before the fix.
Regression tests live in `tests/test_security_review_2026_11.py`.

No critical findings. Two high findings (they chain together) and three medium findings were
fixed. Lower-severity items are listed at the end with a recommendation.

## Findings

| ID | Severity | Area | Title | Status |
| --- | --- | --- | --- | --- |
| SR-01 | High | Ledger / tasks | Web task funding and release moved money without the password step-up | Fixed |
| SR-02 | High | Ledger / tasks | Task holds bypassed the daily transfer limit | Fixed (behaviour change) |
| SR-03 | Medium | Disputes | An operator could resolve a dispute they are a party to | Fixed |
| SR-04 | Medium | KYC admin | Bulk approve/reject offered to staff with view-only access | Fixed |
| SR-05 | Low | Auth | Email verification tokens shared the password-reset salt | Fixed |
| SR-06 | Medium | Uploads | No overall request size cap, file uploads spool to disk unbounded | Fixed |
| SR-07 | Low | Hygiene | `ruff` F405 in `config/settings/local.py` | Fixed |
| SR-08 to SR-16 | Low / Info | Various | See "Open items" | Not changed |

### SR-01 (High): web task funding and release without password step-up

Impact: every other web money movement (internal transfer, withdrawal, accepting a money
request, account deletion) asks for the current password, and so does the mobile API for task
funding and release (`apps/api/views/tasks.py`). The web views `agentguard:fund` and
`agentguard:release` did not. Anyone holding a live web session (stolen session cookie,
unattended browser, script running in the page) could create a task for an account they
control, reserve the owner's whole available balance, record a PASS verification and release
it, with no password and no rate limit. The worker only has to submit a text artifact, which is
trivial when the attacker owns the worker account.

Evidence: `apps/agentguard/views.py` `fund` and `release` called `fund_task` / `release_task`
directly; `templates/agentguard/detail.html` had no password field; neither path was in the
`sensitive` rate-limit rule in `security/rate_limits.py`.

Fix: `StepUpPasswordForm` in `apps/agentguard/forms.py`; both views check the password before
calling the service; the template shows the password field on both forms; both paths now share
the `sensitive` limit (10 per 5 minutes per user) with the other password checks.

Verified: `test_web_task_release_requires_current_password`,
`test_web_task_funding_requires_current_password` (no password and a wrong password leave the
payment unfunded or unreleased; the right one works) and
`test_web_task_password_checks_are_rate_limited` (11th attempt is 429). All failed before the
fix. `tests/test_agentguard_views.py` was updated to send the password.

### SR-02 (High): task holds bypassed the daily transfer limit

Impact: internal transfers and on-chain withdrawals share a 1,000 USDT daily limit
(`DAILY_LIMITS` in `apps/wallet/services.py`). Task funding had no limit at all, so a task
moved any amount to another user per day. Together with SR-01 this turned a hijacked web session
into a full-balance drain; with the password, it still let one account move unlimited value per
day past the control the transfer form enforces.

Fix: `transfer_limit_status` now also counts task holds funded today (refunded holds excluded,
like failed withdrawals), and `fund_payment` checks the remaining limit while holding the payer
wallet lock, which serializes it with transfers and withdrawals. Superusers keep no limit, as
before.

Behaviour change to confirm: a task whose payment exceeds what is left of the day's 1,000 USDT
limit can no longer be funded, and a funded hold reduces what can be sent or withdrawn that day.
If task escrow should have its own, separate limit, that is a product decision; the code change
is one place (`fund_payment`).

Verified: `test_task_funding_counts_toward_daily_transfer_limit` (a 1,500 USDT hold is refused;
a 600 USDT hold then blocks a 500 USDT transfer) failed before the fix;
`test_refunded_task_hold_frees_the_daily_limit` confirms refunds do not count.

### SR-03 (Medium): dispute self-resolution

Impact: `resolve_dispute` checked only the `agentguard.resolve_dispute` permission. An operator
who is the task owner or worker could settle their own dispute (refund to themselves, or release
to themselves). The threat model lists biased dispute decisions as T-019.

Fix: `resolve_dispute` refuses an operator who is the task owner or worker.

Verified: `test_dispute_party_cannot_resolve_own_dispute[owner|worker]` failed before the fix.

### SR-04 (Medium): KYC bulk actions with view-only access

Impact: Django admin actions without `permissions` are offered to anyone who can open the
change list, which only needs the view permission. A staff member granted read-only access to
identity verifications could approve any pending KYC in bulk, which unlocks money movement for
that account.

Fix: `approve_selected` and `reject_selected` in `apps/accounts/admin.py` now declare
`permissions=["change"]`.

Verified: `test_kyc_bulk_actions_require_change_permission` (action hidden and a forged POST
leaves the record PENDING) failed before the fix;
`test_kyc_bulk_actions_still_work_with_change_permission` passes.

### SR-05 (Low): shared token salt

Impact: `EmailVerificationTokenGenerator` inherited `PasswordResetTokenGenerator.key_salt`, so
both token types were HMACs under the same key. The hash inputs differ, so no practical forgery
was found; this is defence in depth.

Fix: a dedicated `key_salt` in `apps/accounts/tokens.py`. Side effect: verification links
issued before the deploy (valid for 1 hour) stop working; users can request a new one.

Verified: `test_email_verification_tokens_use_their_own_salt`.

### SR-06 (Medium): unbounded request bodies

Impact: `DATA_UPLOAD_MAX_MEMORY_SIZE` does not cover file uploads, and gunicorn has no body
limit. Any signed-in user could stream an arbitrarily large multipart body to `/accounts/kyc/`,
`/api/v1/kyc/` or the task artifact form; Django writes it to a temporary file before the form
rejects it, which can fill the disk. The production guide asks for proxy size limits, but a
direct Railway deployment has no proxy.

Fix: `security/request_size.py` rejects a `Content-Length` above `MAX_REQUEST_BYTES` (64 MB;
the largest legitimate request, a KYC submission, is at most 54 MB of files) with 413, as JSON
on `/api/`.

Verified: `test_oversized_requests_are_rejected_before_parsing`, and live against the local
stack: a 70 MB POST to `http://127.0.0.1:8000/api/v1/kyc/` returns 413, `/health/` returns 200.

### SR-07 (Low): lint

`ruff` reported F405 for `MIDDLEWARE` from the star import in `config/settings/local.py`;
suppressed with `# noqa: F405` like the other settings modules.

## Open items (not changed)

| ID | Severity | Item | Recommendation |
| --- | --- | --- | --- |
| SR-08 | Low | Any staff user with `accounts.change_user` can tick `is_superuser`, groups and permissions on any account, including their own (Django's default `UserAdmin`). | Make those fields read-only for non-superusers in `AgentWalletUserAdmin`. Changes the admin workflow, so not done without a decision. |
| SR-09 | Low | `is_staff` accounts skip KYC for money movement (`require_activity_access`, `User.has_approved_kyc`). | Decide whether staff wallets should need KYC like everyone else. |
| SR-10 | Low | The home page CSP allows `https://unpkg.com` and `'unsafe-eval'` for the Spline viewer. | Self-host the viewer or pin it with Subresource Integrity. |
| SR-11 | Low | `security.csrf.LocalCsrfViewMiddleware` accepts `Origin: null` (the CSRF token is still checked). It is only installed by `config/settings/local.py`. | None for production; keep it out of production settings. |
| SR-12 | Low | With `DEBUG=True`, `/media/` is served without authentication: task artifacts under their original names and KYC ciphertext. Production serves no media. | Local only. Optionally move `KYC_MEDIA_ROOT` outside `MEDIA_ROOT` by default. |
| SR-13 | Low | Web money-request respond/cancel and `operations:resolve` use `.get()` on a URL id, so an unknown id returns 500 instead of 404. No data is exposed. | Use `get_object_or_404`. |
| SR-14 | Info | KYC media deletion 30 days after review runs only through `manage.py apply_retention`. | Confirm it is scheduled daily in production. |
| SR-15 | Info | `ensure_superuser` matches the email case-sensitively and does not run password validators. | Low risk; environment-controlled. |
| SR-16 | Info | `mobile/android/` is a gitignored prebuild of the local variant (cleartext on, `finova-local` scheme). Store builds come from `app.config.ts`, which sets `usesCleartextTraffic` only for the local variant. | Do not ship APKs built from this folder. |

## Areas reviewed without findings

- Mobile tokens (`apps/api/tokens.py`): opaque random tokens stored as SHA-256 digests, 15 minute
  access, rotating refresh with reuse detection that revokes the session, binding to the password
  hash, 10-session cap. API paths ignore session cookies, so the CSRF exemption is safe.
- Ownership scoping: every object lookup in web and API views for transfers, money requests,
  withdrawals, deposits, tasks, conversations, messages, sources, budgets, plans, proposals,
  connections and approvals filters by the signed-in user.
- Ledger: advisory-lock idempotency, sorted row locks, integer minor units, positive and upper
  bounds, USDT-only checks, balance constraints in the database, step-up above 250 USDT, signed
  10-minute API drafts bound to the user.
- Custody: webhook RS512 JWS verified against the Fireblocks JWKS plus workspace check; the
  webhook only triggers a re-read from the Fireblocks API, so replays are harmless; deposits are
  idempotent on the provider transaction id; withdrawals reserve funds and settle once; disabled
  custody returns 404 and refuses requests.
- KYC uploads: magic-byte sniffing, size bounds, AES-GCM with per-file AAD, random file names,
  0600 files, reviewer permission and audit on every view, sandboxed response CSP.
- Output and injection: autoescaping everywhere, the only `|safe` is static form help text,
  `json_script` for page config, no `innerHTML` with data, research links restricted to public
  HTTPS, `next=` checked with `url_has_allowed_host_and_scheme`, no raw SQL with input.
- Outbound calls: DNS-pinned HTTPS with public-address checks and no redirects for AI providers,
  research fetches, Fireblocks and the RPC relay; the relay allowlists read and broadcast methods
  and gates broadcast on KYC and a rate limit.
- `static/js/login.js` reads only text and email inputs outside password wrappers.
- Mobile: tokens in SecureStore with `WHEN_UNLOCKED_THIS_DEVICE_ONLY`, `allowBackup=false`,
  HTTPS enforced at build and run time, `credentials: 'omit'`, deep-link ids URL-encoded.
- Web3 wallet: keys encrypted in the browser (scrypt N=2^17, AES-GCM); nothing key-related is
  sent to the server.

## Tool results

| Check | Result |
| --- | --- |
| `pytest` (in the `web` container) | 428 passed (417 before this review, plus 11 new) |
| `ruff check .` | All checks passed (1 pre-existing F405 fixed) |
| `bandit -r apps security config -x */migrations/*` | 8 low-severity results, all false positives (string constants such as `"Bearer"` and token labels, one `try/except/continue` in best-effort token revocation) |
| `manage.py check --deploy` with `config.settings.production` and placeholder secrets | No issues |
| `pip-audit -r requirements/base.txt` | No known vulnerabilities |
| `npm audit` in `frontend/` | 0 vulnerabilities |
| `npm audit` in `mobile/` | 2 moderate advisories, `glob` (GHSA-3g3m-2fjr-6pw4) and `minimatch` (GHSA-g3hv-75wg-m249), reached through Jest and `@expo/fingerprint`. Both are build and test tooling, not part of the app bundle. The offered fix is `npm audit fix --force` (breaking), so it was not applied. |
| `mobile` Jest | 45 passed |
| `frontend` Vitest | 34 passed, 30 skipped (live network tests) |
