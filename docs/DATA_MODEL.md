# AgentWallet Data Model

Status: Approved for MVP  
Date: 2026-10-12

## 1. Modeling rules

- Use UUID primary keys for externally referenced business objects.
- Use integer minor units plus ISO-style currency codes for money.
- Store timestamps in UTC and render them in the user's selected timezone.
- Use explicit status fields with validated transitions.
- Use foreign keys, unique constraints, and check constraints with service validation.
- Keep posted ledger entries and audit events append-only at the application layer.
- Use immutable versions for policies, proposals, and acceptance criteria.

`USDT` is the only active wallet asset. `USD`, `BDT`, and `CNY` remain as read-only
wallet history and as catalog and budget price currencies. Store the currency code on
every money record, and do not infer currency from a symbol. Ledger amounts use two
decimal places. The only cross-currency posting allowed is `USD_USDT_CONVERSION`: one
USD debit and one equal USDT credit for the same owner, enforced by a database trigger.

## 2. Identity

### User

Django user identity and authentication fields.

### Profile

| Field | Notes |
|---|---|
| `user_id` | One-to-one owner |
| `display_name` | Minimum public identity needed for transfers |
| `preferred_currency` | Display and default input preference only |
| `timezone` | Presentation preference |
| `verification_state` | Configured account-verification status |
| `created_at`, `updated_at` | Audit timestamps |

Private addresses and contact details should use separate records with narrow access.

## 3. Wallet and ledger

### WalletAccount

| Field | Notes |
|---|---|
| `id` | UUID |
| `owner_id` | User foreign key |
| `currency` | Explicit supported currency |
| `status` | `ACTIVE`, `FROZEN`, or `CLOSED` |
| `balance_projection_minor` | Optional cached projection, never sole source of truth |
| `created_at` | Creation time |

Unique constraint: owner plus currency under the configured account policy.

### LedgerTransaction

| Field | Notes |
|---|---|
| `id` | UUID |
| `type` | Transfer, hold, release, refund, reversal, or adjustment |
| `status` | Draft, posted, reversed, or reconciliation required |
| `idempotency_key` | Unique within actor and action scope |
| `reference_type`, `reference_id` | Owning business object |
| `correlation_id` | Cross-workflow trace identifier |
| `created_at`, `posted_at` | Lifecycle timestamps |

### LedgerEntry

| Field | Notes |
|---|---|
| `transaction_id` | Ledger transaction foreign key |
| `account_id` | Wallet or designated system account |
| `direction` | `DEBIT` or `CREDIT` |
| `amount_minor` | Positive integer |
| `currency` | Must match the transaction group |
| `created_at` | Entry time |

Ledger entries have no update or delete workflow after posting.

### Transfer

Fields include sender, recipient, amount, currency, fee, status, confirmation expiry,
ledger transaction, redacted note, and timestamps.

```text
DRAFT -> CONFIRMATION_REQUIRED -> POSTED
  |              |                 
  -> CANCELLED   -> REJECTED
                 -> RECONCILIATION_REQUIRED
```

## 4. Money requests

### MoneyRequest

Fields include requester, payer, amount, currency, note, status, expiry, linked
transfer, created time, response time, and cancellation time.

```text
PENDING -> ACCEPTED_AND_PAID
  -> DECLINED
  -> CANCELLED
  -> EXPIRED
```

Only a pending request may transition. Acceptance succeeds only with a posted transfer.

## 5. Shopping

### ShoppingRequest

Owner, raw user query, validated intent JSON, schema version, status, and timestamps.
Raw input retention must follow the privacy policy.

### CatalogSource

Configured source identity, adapter type, status, usage basis, and freshness policy.

### Seller and SellerEvidence

Seller identity is separate from evidence. Evidence records source, observation time,
evidence type, value, verification state, and reason codes.

### CatalogItem and ProductVariant

Normalized identifiers, title, attributes, price observation, currency, inventory
state, source reference, source URL where allowed, and observed time.

### Proposal and ProposalItem

The proposal stores owner, version, status, currency, item subtotal, shipping, fees,
tax, discount basis, grand total, evidence snapshot, expiry, and canonical fingerprint.
Proposal items store exact seller, product, variant, quantity, and unit terms.

```text
DRAFT -> READY_FOR_REVIEW -> APPROVED -> CONSUMED
  |              |              |
  -> EXPIRED     -> EXPIRED     -> INVALIDATED
```

### Approval

User, proposal version, canonical fingerprint, approval time, expiry, status, and
step-up evidence reference. An approval is one-time and cannot survive material change.

### Order and PaymentAttempt

Orders reference the consumed proposal. Payment attempts use the mock provider,
record amount, currency, provider reference, idempotency key, status, and reconciliation
timestamps.

## 6. AgentGuard

### AgentTask

Owner, title, purpose, status, deadline, active policy version, current acceptance
version, and timestamps.

```text
DRAFT -> READY -> RUNNING -> SUBMITTED -> VERIFIED -> COMPLETED
  |        |        |           |            |
  -> CANCELLED      -> FAILED   -> REJECTED  -> DISPUTED
```

Payment state is not inferred from task state. It is represented separately.

### TaskPolicyVersion

Immutable task policy fields:

- version number and content hash;
- maximum total spend and currency;
- allowed action types and tools;
- allowed recipients or recipient rules;
- per-action limits;
- activation and expiry times;
- creator and creation time; and
- status indicating active, superseded, or revoked.

### ActionIntent

Task, actor, policy version, action type, tool, recipient, amount, currency, purpose,
structured parameters, client idempotency key, status, and timestamps. Arbitrary
executable commands are not accepted as action parameters.

### PolicyDecision

Action intent, outcome (`ALLOW`, `DENY`, or `REVIEW`), reason codes, evaluated rules,
policy version, evaluator version, evidence summary, and timestamp.

### BudgetReservation

Task, action intent, amount, currency, status, expiry, and timestamps.

```text
ACTIVE -> CONSUMED
  -> RELEASED
  -> EXPIRED
```

Active and consumed reservations count against the task budget as defined by policy.

### ActionAuthorization

Action intent, policy decision, canonical intent hash, authorized amount, issued time,
expiry, status, and consumption time.

```text
ISSUED -> CONSUMED
  -> EXPIRED
  -> REVOKED
```

## 7. Verification

### AcceptanceCriteriaVersion

Immutable task criteria version with creator, version number, content hash, status,
and timestamps.

### AcceptanceCriterion

Criterion key, description, check type, configuration, required flag, evidence rules,
and human-review requirement.

### Artifact

Task, submitter, safe storage reference, file metadata, content hash, scan status,
submission time, and version. Artifact binary data should not be stored directly in
the primary relational tables unless the MVP explicitly chooses that limit.

### VerificationRun and CriterionResult

A run references the task, artifact version, criteria version, verifier type and
version, overall status, and timestamps. Each result records pass, fail, or inconclusive,
reason code, and bounded evidence reference.

## 8. Conditional payments

### ConditionalPayment

Task, payer wallet, payee wallet, amount, currency, status, funding transaction,
release or refund transaction, terms version, expiry, and timestamps.

```text
DRAFT -> FUNDED -> ACTIVE -> RELEASED
                    -> REFUNDED
                    -> EXPIRED -> REFUNDED
                    -> DISPUTED -> RELEASED or REFUNDED
```

### PaymentCondition

Conditional payment, criterion or human-approval reference, required flag, and current
evaluation result. Conditions snapshot the applicable versions instead of following
future edits.

### Dispute

Conditional payment, opener, reason code, redacted statement, status, resolution,
authorized resolver, and timestamps.

```text
OPEN -> NEGOTIATING -> RESOLVED_BY_AGREEMENT
  |          -> UNDER_REVIEW -> RELEASED or REFUNDED
  -> CANCELLED
```

The model stores the 24-hour negotiation deadline, evidence references, operator,
resolution reason code, and resolution timestamp. The MVP allows only full release or
full refund.

## 9. Retention metadata

Artifacts, dispute evidence, raw AI diagnostics, temporary uploads, logs, and backups
require an expiry time or a retention class from which expiry is calculated. Records
under an active dispute or explicit preservation hold are not deleted until the hold is
removed.

Optional profile data is deleted on account deletion. Retained ledger, payment,
policy, security, task, and verification records replace direct display identity with
a pseudonymous internal reference while preserving relational and audit integrity.

## 10. Audit and experiments

### AuditEvent

Actor reference, action, object type and ID, outcome, reason code, correlation ID,
policy version where relevant, redacted metadata, and timestamp. Application code
does not update or delete events.

### ExperimentRun and ExperimentAttempt

Run configuration includes system mode, scenario set version, seed, environment,
start time, and completion time. Each attempt records scenario, expected outcome,
actual outcome, latency, relevant decision IDs, and failure category.

## 11. Required database constraints

- Positive amount checks for entries, transfers, requests, reservations, and holds
- Supported currency checks or validated currency references
- Unique idempotency keys within their defined scope
- Unique policy and criteria version numbers per task
- Unique consumed action authorization relationship
- One final ledger transaction per transfer or payment transition
- Valid status values and service-enforced transition matrix
- No self-transfer unless explicitly supported by a documented use case
- Release and refund amounts cannot exceed the funded hold
- Proposal grand total equals server-calculated components

PostgreSQL constraints complement service logic. They do not replace authorization.

