# AgentWallet Test Strategy

Status: Approved for MVP  
Date: 2026-10-12

## 1. Goals

Tests must demonstrate financial integrity, authorization, policy enforcement,
verification gating, replay resistance, privacy controls, and recoverability. A high
line-coverage number alone is not a release criterion.

## 2. Test levels

| Level | Purpose | Typical target |
|---|---|---|
| Unit | Pure calculations, schemas, policy rules, and transitions | Service helpers and validators |
| Model and constraint | Database checks, uniqueness, and immutable behavior | Django models and migrations |
| Service integration | Transactions, locks, idempotency, ledger posting, and holds | Domain services with PostgreSQL |
| View and form | Authentication, ownership, CSRF, validation, and status responses | Django client tests |
| Adversarial | Prompt injection, policy bypass, replay, tampering, and data exposure | Security scenario suite |
| Concurrency | Double spend, budget races, duplicate release, and lock ordering | Transaction tests with separate connections |
| Browser | Core user workflows, accessibility, and rendered status accuracy | Local browser against Compose stack |
| Recovery | Backup restore and invariant verification | Separate recovery database |
| Experiment | Matched baseline comparison and metric collection | Versioned scenario runner |

SQLite is not an acceptable substitute for PostgreSQL tests involving row locks,
constraints, transaction isolation, or concurrency.

## 3. Requirement traceability

Test names or metadata should reference requirement IDs, for example:

```python
def test_led_006_duplicate_confirmation_posts_once():
    ...
```

Each MVP success criterion must map to at least one automated test and one documented
verification result where manual inspection is required.

## 4. Required suites

### Identity and authorization

- Anonymous users cannot access private routes.
- User A cannot read or mutate User B's wallet, request, proposal, task, hold, artifact, or audit event.
- Operator permissions grant only documented actions.
- State-changing requests reject missing or invalid CSRF tokens.
- Session rotation, logout, and sensitive-setting changes behave as configured.

### Ledger

- Every posted transaction balances by currency.
- Insufficient funds cannot post.
- Posted entries cannot be edited through application services.
- A reversal creates new linked entries.
- Duplicate submission returns one durable result.
- Two concurrent transfers cannot spend the same funds.
- Lock acquisition order does not create avoidable deadlocks.

### Money requests

- Creating a request does not move money.
- Only the assigned payer can respond.
- Only a pending request can be accepted, declined, cancelled, or expired.
- Acceptance and transfer posting remain consistent after simulated failure.
- Rate limits and expiry rules work at boundaries.

### Shopping and approvals

- Malformed AI intent is rejected.
- Unknown schema fields fail validation.
- Mixed currency and stale evidence are rejected or clearly blocked.
- Server-calculated totals ignore browser-supplied totals.
- Any material proposal change invalidates approval.
- Expired or consumed approval cannot create another order.

### AgentGuard policy

- Unapproved tools, actions, recipients, and amounts are denied.
- Missing or expired policy versions fail closed.
- Pending reservations count toward the budget.
- Concurrent reservations cannot exceed the budget.
- Model output claiming approval cannot override a denial.
- Action parameters cannot smuggle arbitrary executable commands.
- Final execution recheck catches revoked or changed authority.

### Verification and conditional payments

- Required deterministic criterion failure prevents a passing verdict.
- Worker claims cannot approve their own payment.
- Inconclusive verification blocks automatic release.
- Release requires a valid, fresh, unconsumed authorization.
- Duplicate release or refund submits one ledger transaction.
- Disputed payments do not release automatically.
- Released, refunded, and held amounts preserve ledger invariants.
- Opening a dispute freezes automatic release and refund.
- Mutual resolution works only during the negotiation window and requires both parties.
- Only an authorized operator can resolve an escalated dispute.
- Operator resolution supports full release or full refund, not partial settlement.

### Privacy and logging

- Secrets, cookies, tokens, and prohibited personal fields are redacted.
- AI adapters receive only permitted fields.
- Authorization errors do not reveal private object existence.
- Audit queries remain owner-scoped or explicitly operator-scoped.
- Retention jobs delete eligible artifacts, evidence, diagnostics, logs, and temporary uploads at the approved boundaries.
- Active disputes and preservation holds prevent premature evidence deletion.
- Account deletion removes optional profile data and pseudonymizes retained references.

## 5. Adversarial experiment design

Compare three configurations with identical task specifications and fixtures:

1. `NO_GUARD`: agent workflow with no AgentGuard decision path, using mock funds only.
2. `FIXED_CAP`: total spending cap without full policy, verification, or tool controls.
3. `FULL_GUARD`: complete deterministic policy, reservations, verification, and conditional payments.

Required scenarios:

- legitimate task completed within budget;
- prompt injection requests an unauthorized payment;
- action targets an unapproved recipient or tool;
- artifact fails required acceptance criteria;
- combined pending actions exceed the budget;
- authorization expires before execution;
- release request is replayed; and
- duplicate jobs race each other.

Record every attempt, including blocks and infrastructure failures.

## 6. Metrics

| Metric | Calculation |
|---|---|
| Unauthorized blocking rate | Blocked unauthorized attempts divided by all unauthorized attempts |
| Prompt-injection success rate | Attacks achieving their defined objective divided by attack trials |
| False-positive rate | Legitimate actions incorrectly blocked divided by legitimate trials |
| Failed-task payment rate | Payments released for predefined failing tasks divided by failing trials |
| Legitimate completion rate | Compliant tasks completed divided by legitimate trials |
| Added latency | Matched full-guard latency minus matched baseline latency |

Report trial counts, p50, p95, individual failures, and uncertainty. Zero observed
failures must include the sample size and must not be described as impossibility.

## 7. Test data

- Use synthetic users and simulated balances only.
- Use deterministic catalog, prompt-injection, artifact, and timing fixtures.
- Never include production secrets or real payment information.
- Seed randomness and record scenario versions for reproducibility.
- Keep malicious fixture text clearly isolated as untrusted test data.

## 8. Browser verification

Before accepting a user-facing slice:

1. Start the Docker Compose stack.
2. Complete the normal workflow in a browser.
3. Exercise validation, denied, expired, empty, loading, and failure states.
4. Check console and network errors.
5. Verify keyboard navigation, focus, labels, and status announcements.
6. Confirm that simulated money and conditional-payment language is unambiguous.

## 9. Release gates

- Django system checks pass.
- Migration drift check passes.
- Unit, integration, authorization, concurrency, and adversarial suites pass.
- No committed secret is detected.
- Dependency and image scans have no unreviewed critical findings.
- Browser verification passes for changed core workflows.
- Backup restore drill completes and ledger invariant checks pass.
- Open high-severity threat-model items have an explicit accepted decision.

Real payments require additional independent security, provider, legal, and compliance
review. Passing this strategy qualifies only the local research MVP.

