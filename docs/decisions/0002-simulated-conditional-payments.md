# ADR-0002: Use simulated conditional payments for the MVP

## Status

Accepted

## Date

2026-10-12

## Context

The product needs to demonstrate that payment depends on policy, verification, and
explicit authorization. Calling this feature real escrow would imply custody,
licensing, safeguarding, legal agreements, dispute obligations, and payment-provider
controls that the local research MVP does not possess.

The AgentGuard source plan proposed blockchain escrow and restricted signing. The
approved AgentWallet architecture explicitly excludes cryptocurrency custody and
real-money settlement from the first release.

## Decision

Implement conditional payments as simulated internal ledger holds. The system records
funding, active, release, refund, expiry, and dispute states. It applies the same
transaction, idempotency, verification, and audit rigor expected of a future provider
integration, but it does not move real money.

User-facing language must say `simulated`, `demo`, or `conditional payment hold`. It
must not claim that AgentWallet provides licensed escrow.

## Alternatives considered

### Blockchain smart contract escrow

This introduces private-key management, contract security, gas, chain state, and
regulatory questions unrelated to proving the local policy model. Rejected for the MVP.

### Immediate payment-provider integration

This could support real settlement but would require a selected provider, country,
legal model, security review, and operational readiness. Deferred.

### No payment state at all

This would simplify the prototype but would fail to test whether verification and
authorization correctly gate release and refund outcomes. Rejected.

## Consequences

- The MVP can test holds, release, refund, dispute, replay, and concurrency safely.
- Demonstrations use synthetic users and simulated balances.
- User interfaces and documentation need clear non-escrow language.
- A future real provider must use a new adapter and separate legal and security review.
- Existing simulated records must never be represented as claims on real funds.

