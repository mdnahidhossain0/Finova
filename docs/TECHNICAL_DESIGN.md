# AgentWallet Technical Design

Status: Approved for MVP  
Date: 2026-10-12

## 1. Architecture summary

AgentWallet is a Django modular monolith rendered with Django templates. PostgreSQL
stores durable state. Docker Compose runs the local web and database services.
Optional background workers are deferred until a measured workflow requires them.

```text
Browser
  -> Django views, forms, sessions, CSRF
      -> domain services
          -> authorization and AgentGuard policy
          -> PostgreSQL transactions and row locks
          -> mock catalog, AI, and payment adapters
      -> Django templates and audit views
```

The architecture has one enforcement path for sensitive actions. Views and AI
components cannot write financial state directly.

## 2. Technology stack

| Concern | Choice | Reason |
|---|---|---|
| Language | Python | Matches the approved blueprint and AI integration ecosystem |
| Web framework | Django | Provides sessions, CSRF, forms, ORM, migrations, and templates in one stack |
| Frontend | Django templates, CSS, minimal JavaScript | Keeps the MVP small and server-authoritative |
| Database | PostgreSQL | Supports constraints, transactions, row locking, and relational reporting |
| Local runtime | Docker Compose | Reproducible web and database setup |
| AI integration | Replaceable adapter with strict schemas | Keeps model output outside authority decisions |
| Payments | Mock adapter | Prevents real-money processing during research |
| Tests | Django TestCase or pytest-django | Supports unit, integration, transaction, and authorization tests |
| Optional jobs | Celery and Redis | Added only for a concrete asynchronous requirement |

## 3. Django applications

| App | Responsibility |
|---|---|
| `accounts` | Authentication integration, security settings, and session-sensitive actions |
| `profiles` | Minimum necessary private profile data and preferences |
| `wallet` | Wallet accounts, ledger transactions, entries, balance queries, and reversals |
| `transfers` | Internal transfer confirmation and posting workflow |
| `money_requests` | Request lifecycle and anti-abuse controls |
| `catalog` | Product, variant, seller, evidence, source, and freshness normalization |
| `shopping` | Search intent, filtering, ranking, and user-facing results |
| `ai_gateway` | Provider adapters, strict schemas, input minimization, and response validation |
| `proposals` | Immutable purchase snapshots, fingerprints, expiry, and approvals |
| `orders` | Simulated order lifecycle and reconciliation state |
| `payments` | Mock provider interface and payment-attempt records |
| `agentguard` | Task policies, action intents, decisions, budget reservations, and tool permissions |
| `verification` | Acceptance criteria, check results, evidence, and verdicts |
| `conditional_payments` | Holds, release, refund, expiry, and dispute workflow |
| `audit` | Redacted append-only application events and authorized queries |
| `privacy` | Consent, export, deletion workflow, and retention policy hooks |

Start with apps required by the current vertical slice. The table defines ownership,
not a requirement to generate empty modules on day one.

## 4. Shared security helpers

Shared helpers live under `security/` only when more than one domain uses them:

```text
security/
  authorization.py    Owner and operator permission helpers
  policy_engine.py    Pure deterministic policy evaluation
  idempotency.py      Request key validation and replay handling
  approval_binding.py Canonical fingerprints for approved terms
  redaction.py        Structured log and audit redaction
  outbound_filter.py  AI and adapter data minimization
```

Domain rules remain in the owning app's services. Shared helpers must not become a
second business-logic layer.

## 5. Service-layer pattern

Views validate browser input and call service functions. Services revalidate
business rules, open transactions, lock records, perform state transitions, and
write audit events.

```python
@transaction.atomic
def confirm_transfer(*, actor, transfer_id, idempotency_key):
    transfer = get_owned_transfer_for_update(actor, transfer_id)
    ensure_confirmation_allowed(transfer)
    ensure_idempotency(actor, idempotency_key)
    return post_balanced_transfer(transfer)
```

Templates display server-calculated values. They never calculate authoritative
balances, totals, risk decisions, or permissions.

## 6. Sensitive action pipeline

Every AgentGuard-controlled action follows this sequence:

```text
User-approved task and policy version
  -> agent proposes structured action
  -> schema validation
  -> ownership and task-state check
  -> tool and action allowlist check
  -> recipient and amount check
  -> atomic budget reservation
  -> deterministic risk rules
  -> optional dry-run adapter check
  -> short-lived authorization record
  -> final recheck
  -> domain service executes side effect
  -> result and audit event recorded
```

An action denied at any step is not converted into an executable operation.
Dry-run or simulation results are evidence only and never replace the final recheck.

## 7. Wallet transaction design

Transfer posting occurs in one PostgreSQL transaction:

1. Lock sender and recipient wallet accounts in stable ID order.
2. Lock or create the idempotency record.
3. Recheck ownership, account status, currency, limits, and available funds.
4. Create one ledger transaction.
5. Create equal debit and credit entries.
6. Update any balance projection using database-safe arithmetic.
7. Mark the transfer posted.
8. Append a redacted audit event.
9. Commit.

Database constraints and service assertions both enforce balanced, positive,
single-currency postings.

## 8. Conditional payment design

A hold reserves simulated funds without describing the feature as legal escrow.

```text
DRAFT -> FUNDED -> ACTIVE -> RELEASED
                    |        
                    -> REFUNDED
                    -> EXPIRED -> REFUNDED
                    -> DISPUTED -> RELEASED or REFUNDED
```

Release requires:

- ownership and task-state authorization;
- a current policy version;
- all required deterministic checks passing;
- any configured human approval;
- a valid, unconsumed, short-lived authorization;
- held amount equal to the release amount; and
- an unused idempotency key.

The release service creates ledger entries and changes the hold state atomically.

### 8.1 Dispute workflow

Either payment party may open a dispute before final settlement. The transition to
`DISPUTED` freezes automatic release and refund. Both parties may submit evidence and
record a mutual resolution for 24 hours. If no agreement is recorded, an authorized
operator reviews the task specification, artifact, messages, verification results, and
audit trail.

The operator selects full release or full refund and records a reason code. Partial
settlement and AI arbitration are excluded from the MVP. AI may summarize evidence,
but the operator remains responsible for the final decision.

## 9. Verification design

Acceptance criteria are versioned with the task. Each criterion declares its check
type, required evidence, and whether a human decision is mandatory.

Supported MVP check types:

- exact file type;
- required section or field presence;
- maximum size and allowed count;
- required source references;
- budget compliance;
- explicit owner approval; and
- assisted qualitative review with recorded evidence.

The final verdict is computed from criterion results. A model cannot set a passing
verdict when a required deterministic criterion failed.

## 10. AI gateway

The AI gateway exposes narrow application functions, not general system access.

```text
parse_product_intent(input) -> validated intent
rank_products(validated candidates, preferences) -> ranked IDs and reasons
summarize_evidence(validated evidence) -> source-linked summary
review_artifact(criteria, redacted artifact) -> advisory findings
```

All outputs are schema-validated. Unknown fields are rejected. Inputs are minimized,
bounded, and stripped of secrets. Provider name, model, schema version, and outcome
are recorded without logging sensitive prompts.

### 10.1 Provider adapters

The initial adapter registry supports:

- Google Gemini;
- Groq;
- OpenAI; and
- OpenAI-compatible APIs with an operator-configured base URL.

All adapters implement the same narrow interface and return provider-neutral validated
data. The application selects the provider and model from server configuration, not
from untrusted browser or agent input. OpenAI-compatible base URLs use an explicit
allowlist to prevent server-side request forgery and accidental credential disclosure.

Provider configuration includes API key reference, model name, base URL where needed,
timeout, token limit, and enabled state. No provider receives wallet history, payment
secrets, or unrelated profile data.

## 11. View and route surface

The MVP uses named Django routes and server-rendered forms.

| Route | Methods | Core protection |
|---|---|---|
| `/accounts/register/` | GET, POST | CSRF, validation, abuse controls |
| `/accounts/login/` | GET, POST | Rate limits and secure sessions |
| `/wallet/` | GET | Own wallet and ledger only |
| `/transfers/new/` | GET, POST | Validation and confirmation creation |
| `/transfers/<id>/confirm/` | POST | Ownership, funds recheck, idempotency |
| `/money-requests/new/` | GET, POST | Identity validation and abuse controls |
| `/money-requests/<id>/respond/` | POST | Assigned payer only |
| `/shopping/search/` | GET, POST | Schema validation and bounded adapter calls |
| `/proposals/<id>/` | GET | Owner only |
| `/proposals/<id>/approve/` | POST | Fingerprint, expiry, and one-time transition |
| `/tasks/new/` | GET, POST | Task and policy validation |
| `/tasks/<id>/` | GET | Owner or explicit operator permission |
| `/tasks/<id>/actions/` | POST | Structured action and policy checks |
| `/tasks/<id>/verify/` | POST | Verifier permission and criterion checks |
| `/holds/<id>/release/` | POST | Fresh authorization and atomic posting |
| `/holds/<id>/dispute/` | POST | Authorized actor and eligible state |
| `/audit/` | GET | Owner-scoped or operator-scoped query |

Object IDs are not authorization. Every view and service checks the actor.

## 12. Local deployment

The minimum Compose stack is:

```text
web  -> Django development server bound to 127.0.0.1
db   -> PostgreSQL on the private Compose network with no host port
```

Optional services are introduced only when required:

- `worker` for long-running jobs;
- `redis` for a job queue or short-lived cache; and
- a local model service for explicitly selected offline inference.

The development bind mount and Django development server are not production choices.

## 13. Configuration and secrets

`.env.example` contains placeholders only. Real `.env` files are ignored. Required
settings include Django secret key, debug flag, allowed hosts, PostgreSQL credentials,
AI provider settings, payment mode, and supported currencies (`USD`, `BDT`, and `CNY`).

Defaults must select mock or disabled external integrations. Logs must redact keys,
cookies, tokens, authorization values, and unnecessary personal data.

### 13.1 Retention jobs

A scheduled management command applies the MVP retention policy:

- one year for ledger, payment transition, policy, audit, task, and verification records;
- 180 days for evidence from closed disputes;
- 90 days after task completion for artifacts, unless a dispute is active;
- no raw AI storage by default, otherwise 30 days after redaction;
- 30 days for application logs and database backups; and
- 24 hours for temporary uploads.

Account deletion removes optional profile data and replaces retained identity links
with an internal pseudonymous reference where integrity requires continued retention.

## 14. Error and recovery behavior

- Validation failures return actionable field errors without changing state.
- Authorization failures reveal no private object details.
- Adapter timeouts enter pending or reconciliation states where outcome is uncertain.
- Database errors roll back coupled changes.
- Repeated requests return the previously recorded result when safe.
- Operators receive correlation IDs, reason codes, and redacted evidence.
- Users never see a success state before durable confirmation.

## 15. Observability

Structured logs and audit events include timestamp, correlation ID, actor reference,
action, object reference, result, and reason code. Metrics for the research MVP include:

- allowed and blocked action counts;
- unauthorized blocking rate;
- prompt-injection success rate;
- false-positive rate;
- failed-task payment rate;
- legitimate task completion rate; and
- policy evaluation p50 and p95 latency.

Metrics must retain failed and rejected attempts, not only successful runs.

## 16. Deferred technical decisions

- Authentication factor or passkey provider
- Default AI provider and model for each AI-assisted workflow
- Catalog adapter and licensing terms
- Background queue threshold
- Production hosting and secret manager
- Real payment provider and legal operating model

These decisions do not block the local mock-data MVP.

