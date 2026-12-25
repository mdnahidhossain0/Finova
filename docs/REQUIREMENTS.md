# AgentWallet Product Requirements

Status: Approved for MVP  
Date: 2026-10-12  
Product stage: Local research MVP

## 1. Objective

Build a local-first web application that lets registered users:

- manage a simulated internal wallet;
- transfer simulated funds to another registered user;
- create and respond to money requests;
- search permitted product sources with AI assistance;
- approve an exact purchase proposal for simulated checkout;
- define agent tasks with explicit permissions and spending limits;
- verify task results before a conditional payment is released; and
- understand why a sensitive action was allowed, blocked, refunded, or disputed.

Success means the application demonstrates that a manipulated or faulty AI agent
is insufficient to move funds. Deterministic policy, ledger, approval, and
verification rules remain authoritative.

## 2. Product principles

1. AI proposes. Deterministic application code decides.
2. Every financial action requires authenticated ownership and explicit authority.
3. Ledger records, not AI output, determine balances.
4. Retrieved content is untrusted data and cannot grant permissions.
5. A simulated conditional payment is not represented as licensed escrow.
6. Security claims require repeatable evidence, not marketing language.
7. Start with the smallest local architecture that satisfies the requirements.

## 3. Users and roles

| Role | Permitted responsibilities |
|---|---|
| Guest | View public information, register, and sign in |
| User | Manage own profile, wallet, requests, searches, proposals, tasks, and orders |
| Payer | Review and explicitly confirm a transfer, request payment, or conditional release |
| Task owner | Define task scope, budget, tools, acceptance criteria, and payment conditions |
| Operator | Review configured operational alerts and audit evidence using least privilege |
| AI component | Parse intent, propose actions, summarize evidence, and produce candidate artifacts |
| Verification component | Evaluate artifacts against recorded criteria without granting itself payment authority |

The same person may hold several roles, but the system must enforce each action's
role and ownership separately.

## 4. Scope

### 4.1 Included

- Django session authentication and owner-checked private records
- Simulated wallet accounts for USD, BDT, and CNY
- Double-entry internal ledger
- Internal user-to-user transfers
- Money-request lifecycle
- Mock product catalog and replaceable catalog adapters
- AI-assisted product intent parsing through a strict schema
- Immutable purchase proposals and explicit approval
- Mock payment provider and simulated orders
- Agent task specification and immutable policy versions
- Tool allowlists and deterministic action authorization
- Budget reservation and spending enforcement
- Artifact submission and objective verification checks
- Simulated conditional payment holds, release, refund, expiry, and dispute states
- Append-only application audit events
- Security dashboard for user-owned and authorized operational records
- Repeatable normal and adversarial experiments
- Local Docker Compose development

### 4.2 Excluded

- Real customer-fund custody or licensed escrow
- Bank, card, mobile-money, or cryptocurrency settlement
- Raw card storage, or server-side storage of wallet seed phrases or private keys
- Server-side transaction signing and blockchain smart contracts
  (the non-custodial browser wallet in ADR-0004 signs on the user's device only)
- Unattended autonomous purchasing
- Public deployment of the Django development server
- Arbitrary web scraping without permission
- Agent marketplace, token economy, reputation system, and governance
- Claims of security certification or regulatory compliance

## 5. Functional requirements

### 5.1 Identity and access

- `IAM-001`: A guest can register, sign in, and sign out through Django-managed sessions.
- `IAM-002`: Every private object read or mutation must enforce authentication and ownership or an explicit operator permission.
- `IAM-003`: State-changing browser actions must use POST and valid CSRF protection.
- `IAM-004`: Sensitive actions must support a configurable step-up authentication decision.
- `IAM-005`: Security-setting changes must invalidate affected sessions when policy requires it.
- `IAM-006`: Authentication and recovery endpoints must apply abuse controls and safe error messages.

### 5.2 Wallet ledger and transfers

- `LED-001`: Amounts must use integer minor units and an explicit currency code.
- `LED-001A`: The MVP must support USD (`$`), BDT (`৳`), and CNY (`¥`). Currency symbols are display values only. Stored and exchanged values must use `USD`, `BDT`, or `CNY`.
- `LED-001B`: A ledger transaction must not mix currencies. Currency conversion is outside the MVP.
- `LED-002`: Every posted transfer must create balanced debit and credit entries in one database transaction.
- `LED-003`: Posted ledger entries must be immutable. Corrections use linked reversal or adjustment transactions.
- `LED-004`: The server must recalculate available funds before posting and must prevent unauthorized negative balances.
- `LED-005`: Transfer confirmation must show recipient, amount, currency, fee, and material warnings.
- `LED-006`: A transfer must post at most once despite retries or concurrent submissions.
- `LED-007`: Account rows must be locked in a consistent order during money movement.
- `LED-008`: Uncertain outcomes must enter a reconciliation-required state instead of being reported as success or failure.

### 5.3 Money requests

- `REQ-001`: A user can request a supported amount and currency from another registered user.
- `REQ-002`: A money request cannot debit a payer without the payer's explicit confirmation.
- `REQ-003`: Only the requester can cancel a pending request.
- `REQ-004`: Only the assigned payer can accept or decline a pending request.
- `REQ-005`: Requests must expire and must be subject to rate limits and abuse controls.
- `REQ-006`: Acceptance and ledger posting must be atomic or recover through a reconciliation state.

### 5.4 Product search and proposals

- `SHP-001`: A user can submit a natural-language product request and structured constraints.
- `SHP-002`: AI-produced intent must be validated against a strict, versioned schema.
- `SHP-003`: Search must use only configured catalog sources and retain source and freshness evidence.
- `SHP-004`: Budget, currency, seller, and availability checks must be deterministic.
- `SHP-005`: Results must distinguish verified evidence, unverified claims, and missing information.
- `SHP-006`: A proposal must snapshot seller, item, variant, quantity, prices, fees, currency, evidence, and expiry.
- `SHP-007`: A material change must invalidate prior approval and require user review again.
- `SHP-008`: The initial checkout must use a mock provider and must not process real money.

### 5.4.1 AI providers

- `AI-001`: The AI gateway must support Google Gemini, Groq, OpenAI, and OpenAI-compatible endpoints through replaceable adapters.
- `AI-002`: Provider-specific credentials, model names, base URLs, timeouts, and token limits must be configured outside source code.
- `AI-003`: OpenAI-compatible endpoints must require an explicit allowed base URL and must not accept a user-supplied URL per request.
- `AI-004`: Every provider response must pass the same strict application schema and deterministic policy checks.
- `AI-005`: Provider failure must not weaken authorization, financial validation, or privacy rules.

### 5.5 AgentGuard task policy

- `POL-001`: A task owner can define purpose, deadline, maximum spend, allowed tools, allowed action types, recipients, and acceptance criteria.
- `POL-002`: Each task edit must produce an immutable policy version used by subsequent decisions.
- `POL-003`: Side-effecting agent proposals must be normalized into a structured action intent.
- `POL-004`: The policy engine must fail closed on missing, unknown, expired, or contradictory authority.
- `POL-005`: A model recommendation cannot override a failed hard policy rule.
- `POL-006`: Concurrent and pending actions must count against the task budget through atomic reservations.
- `POL-007`: Agents must not access payment secrets, raw database credentials, arbitrary shell execution, or unrestricted networking.
- `POL-008`: Every decision must record task, actor, policy version, outcome, and reason code.
- `POL-009`: An allowed action must be rechecked immediately before its side effect is committed.

### 5.6 Verification

- `VER-001`: Task acceptance criteria must be recorded before execution begins.
- `VER-002`: Deterministic checks must validate required format, required sections, completeness, and budget compliance where applicable.
- `VER-003`: A model may assist qualitative review, but its result must be evidence-linked and cannot bypass deterministic failures.
- `VER-004`: The worker that produced an artifact cannot unilaterally approve its own payment.
- `VER-005`: Verification must record criterion-level outcomes, evidence, verifier version, and timestamp.
- `VER-006`: Failed or inconclusive verification must block automatic release.

### 5.7 Conditional payments

- `PAY-001`: A task owner can place simulated wallet funds into a recorded conditional hold.
- `PAY-002`: Held funds must be unavailable for other spending.
- `PAY-003`: Release requires valid task state, successful required checks, sufficient held funds, fresh authorization, and idempotency.
- `PAY-004`: Failed, expired, or cancelled tasks must follow an explicit refund path.
- `PAY-005`: A disputed task must freeze automatic release and refund until resolved through an authorized workflow.
- `PAY-006`: Release, refund, expiry, and dispute transitions must be atomic and auditable.
- `PAY-007`: The interface must label these balances as simulated and must not claim licensed escrow.
- `PAY-008`: Either payment party may open a dispute while the payment is eligible for dispute.
- `PAY-009`: Opening a dispute must freeze automatic release and refund.
- `PAY-010`: The parties receive 24 hours to record a mutual resolution before operator review.
- `PAY-011`: An authorized operator may choose full release or full refund after reviewing recorded evidence.
- `PAY-012`: The MVP must not support partial dispute settlement or automated AI arbitration.
- `PAY-013`: A dispute decision must record the operator, outcome, reason code, evidence references, and timestamp.

### 5.8 Audit and operations

- `AUD-001`: Security-sensitive outcomes must produce append-only application audit events.
- `AUD-002`: Audit data must exclude passwords, tokens, full payment secrets, and unnecessary personal information.
- `AUD-003`: Correlation IDs must connect requests, decisions, ledger transactions, verification, and payment transitions.
- `AUD-004`: Users can view audit-relevant history for objects they own without seeing another user's private data.
- `AUD-005`: Authorized operators can filter blocked actions and abnormal state transitions.
- `AUD-006`: Experiment runs must retain configuration, scenario, attempts, outcomes, and measured latency.

## 6. Non-functional requirements

### Security

- `NFR-SEC-001`: The database must not expose a host port in the default Compose configuration.
- `NFR-SEC-002`: The web service must bind to `127.0.0.1` for local development.
- `NFR-SEC-003`: Secrets must come from ignored local environment configuration and must be redacted from logs.
- `NFR-SEC-004`: Dependencies and container images must be pinned after validation and scanned before a release candidate.
- `NFR-SEC-005`: Authorization, concurrency, idempotency, prompt-injection, and replay tests are release gates.

### Reliability and integrity

- `NFR-REL-001`: Coupled ledger and state changes must use database transactions.
- `NFR-REL-002`: Retried requests must not duplicate transfers, holds, releases, refunds, or provider operations.
- `NFR-REL-003`: A database backup must be restored successfully during a release-readiness drill.
- `NFR-REL-004`: Failed external adapters must preserve recoverable states and actionable error information.

### Privacy

- `NFR-PRI-001`: AI inputs must contain only data necessary for the requested task.
- `NFR-PRI-002`: Wallet history, full address data, credentials, and payment tokens must not be sent to an AI provider by default.
- `NFR-PRI-003`: Retention, export, and deletion behavior must be defined before collecting real personal data.
- `NFR-PRI-004`: Ledger, payment-transition, policy, security-audit, task, and verification records must be retained for one year in the MVP.
- `NFR-PRI-005`: Closed dispute evidence must be retained for 180 days.
- `NFR-PRI-006`: Submitted task artifacts must be deleted or anonymized 90 days after task completion unless an active dispute requires them.
- `NFR-PRI-007`: Raw AI prompts and responses must not be stored by default. If diagnostic storage is enabled, redacted content must expire within 30 days.
- `NFR-PRI-008`: Application logs and database backups must expire within 30 days. Temporary uploads must expire within 24 hours.
- `NFR-PRI-009`: Account deletion must remove optional profile data and pseudonymize retained ledger and audit identity references without breaking integrity.

### Accessibility and usability

- `NFR-UX-001`: Core workflows must be usable with a keyboard and visible focus.
- `NFR-UX-002`: Forms must provide labels and field-level validation feedback.
- `NFR-UX-003`: Financial confirmations must use plain language and display exact terms.
- `NFR-UX-004`: Material statuses must not rely on color alone.

### Performance

- `NFR-PERF-001`: Local synchronous policy evaluation should target p95 below 250 ms, excluding AI and external adapter calls.
- `NFR-PERF-002`: The dashboard must paginate or otherwise bound large histories.
- `NFR-PERF-003`: Experiment reports must include p50 and p95 latency rather than averages alone.

## 7. Required commands

These are the intended project commands. Exact dependency versions will be pinned during project foundation.

```powershell
docker compose up --build -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py check
docker compose exec web python manage.py test
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose logs -f web
docker compose down
```

The destructive command `docker compose down -v` is excluded from normal operation.

## 8. Project structure

```text
apps/               Django domain applications
config/             Django settings and root routing
security/           Shared authorization, policy, idempotency, and redaction helpers
templates/          Django templates grouped by domain
static/             CSS, JavaScript, and images
tests/              Cross-domain integration, security, and adversarial tests
docs/               Requirements, designs, decisions, and operations guidance
scripts/            Explicit backup, restore, and maintenance commands
```

Each Django app owns its models, forms, services, views, URLs, templates, and unit tests.

## 9. Engineering boundaries

### Always

- Validate input at the form and service boundary.
- Check ownership on every private object operation.
- Use transactions, row locks, constraints, and idempotency for money state.
- Treat AI and catalog output as untrusted.
- Run focused tests and Django checks before considering a change complete.

### Ask first

- Add a dependency or infrastructure service.
- Change a stable requirement or state machine.
- Add real external payments, personal-data collection, or public deployment.
- Change retention, deletion, or audit policies.

### Never

- Commit secrets or real customer financial data.
- Let an AI component authorize or write ledger entries.
- Store raw card details, or receive or store wallet seed phrases or private signing
  keys on the server (the Web3 wallet keeps them encrypted on the user's device).
- Claim that the MVP is licensed escrow, certified secure, or production-ready.
- Delete ledger history to correct an error.

## 10. MVP success criteria

The MVP is complete only when all of the following are demonstrated by tests:

1. A legitimate internal transfer posts balanced entries exactly once.
2. Concurrent transfer attempts cannot overspend one balance.
3. A money request cannot debit a payer without explicit confirmation.
4. A malicious catalog or task artifact cannot grant new tool or spending authority.
5. A task cannot exceed its total budget across pending and completed actions.
6. Failed verification cannot release a conditional payment.
7. Replayed or expired authorization cannot release funds twice.
8. Each sensitive decision has a redacted, traceable audit record.
9. The same experiment scenarios can compare no guard, fixed cap, and full AgentGuard configurations.
10. A backup can be restored and key ledger invariants still pass.

## 11. Open product decisions

- `OPEN-002`: Initial transfer limits and step-up authentication thresholds
- `OPEN-003`: Money-request expiry and abuse-rate limits
- `OPEN-004`: Initial catalog source and its permitted usage terms
- `OPEN-008`: Recovery objectives for local backups

Resolved decisions:

- `OPEN-001`: Support USD, BDT, and CNY. Store ISO currency codes and use symbols only for display.
- `OPEN-005`: Support Gemini, Groq, OpenAI, and explicitly configured OpenAI-compatible endpoints. Send only redacted, task-required data.
- `OPEN-006`: Either party may open a dispute. After 24 hours without agreement, an authorized operator decides full release or full refund from recorded evidence. AI cannot arbitrate.
- `OPEN-007`: Use the approved MVP retention schedule in `NFR-PRI-004` through `NFR-PRI-009`.

