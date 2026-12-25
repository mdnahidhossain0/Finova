# ADR-0003: Define MVP disputes and data retention

## Status

Accepted

## Date

2026-10-12

## Context

Conditional payments need a deterministic outcome when the task owner and worker
disagree. The research MVP also needs enough history to reproduce security results
without keeping user content indefinitely.

The application uses simulated funds. It is not licensed escrow, and it does not need
the complex arbitration hierarchy or long legal retention periods of a real financial
platform.

## Decision

Either payment party may open a dispute. Opening a dispute freezes automatic release
and refund. The parties have 24 hours to record a mutual resolution. If they do not
agree, an authorized operator reviews recorded task terms, artifacts, messages,
verification results, and audit evidence. The operator chooses full release or full
refund and records the decision and reason.

AI may summarize evidence but cannot decide the dispute. Partial settlement and a
second appeal level are excluded from the MVP.

Use this retention schedule:

| Data | Retention |
|---|---:|
| Ledger, payment transitions, policy decisions, security audit, tasks, and verification | 1 year |
| Closed dispute evidence | 180 days |
| Submitted artifacts | 90 days after task completion |
| Raw AI prompts and responses | Not stored by default, otherwise 30 days after redaction |
| Application logs and database backups | 30 days |
| Temporary uploads | 24 hours |

An active dispute or explicit preservation hold pauses deletion of required evidence.
Account deletion removes optional profile data and pseudonymizes identity references
that must remain for ledger and audit integrity.

## Alternatives considered

### AI arbitration

This would make a probabilistic model authoritative over financial state and could be
manipulated by submitted content. Rejected.

### Partial settlements

These may be useful later but add calculations, authorization paths, and user-interface
complexity that do not help prove the MVP's core control model. Deferred.

### Permanent retention of all data

This simplifies implementation but creates unnecessary privacy and storage risk.
Rejected.

### Immediate deletion after settlement

This prevents reproducible experiments, audit review, and dispute follow-up. Rejected.

## Consequences

- Disputes have one simple, auditable escalation path.
- Operator permissions and actions become security-critical and require tests.
- Retention requires expiry metadata and a scheduled cleanup command.
- Evidence under dispute needs a preservation hold.
- Legal retention periods must be reconsidered before processing real money or real financial evidence.
