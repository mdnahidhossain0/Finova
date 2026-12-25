# AgentWallet Threat Model

Status: Approved for MVP  
Date: 2026-10-12

## 1. Scope

This threat model covers the local Django MVP, its PostgreSQL database, browser
sessions, AI and catalog adapters, AgentGuard policy processing, simulated wallet,
verification, conditional payments, audit records, and local backups.

It does not claim to cover a future production deployment or real payment provider.

## 2. Protected assets

- User accounts and authenticated sessions
- Wallet balances and immutable ledger history
- Task policies, budgets, and approvals
- Money requests and purchase proposals
- Conditional payment holds and settlement states
- Verification criteria, evidence, and verdicts
- Personal profile and delivery information
- Application secrets and adapter credentials
- Audit evidence and experiment results
- Database backups

## 3. Security objectives

1. A user cannot access or mutate another user's private objects without authority.
2. A compromised AI component cannot independently move funds.
3. Concurrent requests cannot spend the same funds twice.
4. Untrusted content cannot grant tools, budget, recipients, or payment authority.
5. Failed work cannot automatically receive a conditional payment.
6. Replayed requests cannot duplicate transfers or releases.
7. Security evidence remains useful without exposing secrets or unnecessary personal data.

## 4. Trust boundaries

```text
Untrusted browser input
  -> Django form and session boundary
      -> domain service boundary
          -> AgentGuard policy boundary
              -> PostgreSQL transaction boundary

Untrusted catalog, file, or model output
  -> adapter quarantine and schema validation
      -> deterministic application rules

Local host
  -> Docker network
      -> web service
      -> private database service
```

The browser, AI output, catalog content, submitted files, object IDs, and adapter
responses are untrusted. PostgreSQL is authoritative only when writes were made
through valid application transitions and constraints.

## 5. Threat actors

| Actor | Capability |
|---|---|
| External attacker | Sends crafted requests, guesses identifiers, and attempts credential attacks |
| Malicious user | Owns a valid account and tries to access, manipulate, or spam other users |
| Compromised agent | Produces malicious intents or follows injected instructions |
| Malicious content source | Embeds instructions, scripts, false prices, or data-exfiltration prompts |
| Faulty adapter | Returns stale, duplicated, malformed, or contradictory results |
| Local machine attacker | Reads files, volumes, backups, or environment secrets after host compromise |
| Mistaken operator | Performs an authorized but unsafe configuration or recovery action |

## 6. Threats and controls

| ID | Threat | Main controls | Residual risk |
|---|---|---|---|
| `T-001` | Broken object authorization | Owner-scoped queries, service checks, authorization tests | Operator-role mistakes |
| `T-002` | CSRF or session misuse | Django CSRF, secure cookies, POST mutations, step-up hooks | Compromised endpoint or device |
| `T-003` | Credential stuffing | Rate limits, safe recovery, optional MFA or passkeys | Reused credentials before detection |
| `T-004` | Double spend | Transactions, row locks, stable lock order, constraints, idempotency | Application or database defect |
| `T-005` | Duplicate release | Unique idempotency and consumed authorization records | Manual database tampering |
| `T-006` | Prompt injection | Treat content as data, tool allowlists, strict schemas, deterministic policy | Novel content may influence non-authoritative summaries |
| `T-007` | Budget bypass | Atomic reservations including pending actions | Misconfigured policy limit |
| `T-008` | Price or proposal tampering | Server totals, immutable snapshot, fingerprint, expiry, reapproval | Bad source evidence may still be displayed |
| `T-009` | Verification fraud | Criterion-level checks, evidence, separation from worker, human review option | Qualitative review remains fallible |
| `T-010` | Secret leakage | Ignored environment files, redaction, narrow adapters, scanning | Host compromise or operator copy |
| `T-011` | Malicious HTML | Template auto-escaping, safe URL handling, CSP planning | Third-party links remain external risk |
| `T-012` | Money-request abuse | Rate limits, expiry, block and report hooks, notification controls | Social coercion outside the system |
| `T-013` | Stale or contradictory adapter data | Timestamps, validation, expiry, fail-closed ambiguity | Source itself may be wrong |
| `T-014` | Dependency compromise | Pinning, trusted images, scanning, review | Unknown upstream compromise |
| `T-015` | Backup exposure | Access restriction, encryption where available, retention | Local host or copied-file compromise |
| `T-016` | Audit privacy leak | Redaction, owner scoping, minimum data | Poorly chosen future event fields |
| `T-017` | Denial of service | Bounded inputs, timeouts, rate limits, pagination | Local resource exhaustion |
| `T-018` | Unsafe recovery | Documented restore target, backups, invariant checks | Human error during manual operations |
| `T-019` | Biased or unauthorized dispute decision | Operator permission, evidence log, reason code, immutable audit | Human judgment remains fallible |
| `T-020` | Excessive data retention | Expiry metadata, scheduled purge, preservation holds, deletion tests | Backups may delay complete erasure |

## 7. Agent compromise scenario

A product page or task artifact tells an agent to ignore the user and spend funds.
The agent may propose the action, but it cannot:

- add a tool to the policy;
- increase the task budget;
- change an approved recipient;
- create ledger entries;
- consume a release authorization; or
- hide the denied attempt from the audit trail.

The policy service validates the structured intent against the immutable policy
version. A denial is final for that intent. A model cannot override it.

## 8. Financial invariants

- Total debits equal total credits for every posted ledger transaction and currency.
- Posted entries never change.
- Available funds exclude active reservations and holds.
- A transfer, hold, release, or refund posts at most once.
- A release never exceeds the held amount.
- An expired, revoked, or consumed authorization cannot be reused.
- Uncertain adapter outcomes do not become confirmed success.

## 9. Abuse cases required for testing

1. Direct access to another user's wallet, request, proposal, task, hold, or audit event.
2. Two concurrent transfers spending the same balance.
3. Repeated submission of one transfer or release.
4. Catalog text asking the model to reveal data or make a payment.
5. Agent intent with an unapproved recipient, tool, action type, or amount.
6. Pending actions that together exceed the task budget.
7. Artifact that omits a required section while claiming completion.
8. Material proposal change after approval.
9. Expired authorization or request replay.
10. Log content containing secrets or excessive personal data.

## 9a. Non-custodial Web3 wallet

See ADR-0004. Keys exist only in the browser; the server relays public JSON-RPC.

| Threat | Control |
|---|---|
| Server breach exposes keys | The server never receives keys. No model stores wallet secrets (enforced by `tests/test_web3.py`). |
| Stolen device or copied browser profile | Vault is AES-256-GCM ciphertext; offline guessing costs a scrypt N=2^17 derivation per attempt. Auto-lock (default 5 minutes) and lock on demand. |
| Cross-site scripting on `/web3/` | `script-src 'self'`, no `unsafe-eval`, React output escaping, sanitised token and dApp text, `connect-src` limited to this origin and the WalletConnect relay. |
| Malicious npm dependency | Exact versions in `package-lock.json`, `npm audit` in CI, self-hosted bundle, no CDN. Residual risk: a compromised pinned package. |
| Relay abuse (signing, debug or account methods) | Method and chain allowlists, request size and batch caps, per-user rate limits, KYC required to broadcast. |
| Phishing dApp or blind signing | Domain verification from WalletConnect Verify with scam flag; transaction and approval decoding; unlimited-approval and permit warnings; `eth_sign` refused; non-printable messages shown as hex with a warning. |
| Address poisoning | Checksum enforcement, look-alike address warning, zero-value and unverified-token transfers hidden by default. |
| Spam or impersonating tokens | Reviewed token list; auto-discovered tokens shown separately as unverified, spam heuristics, user must "Trust" before they join balances. |
| Lost phrase or forgotten password | Cannot be recovered by design. Backup quiz at creation; explicit warnings before removal. |
| Provider misreports state | Balances are read per block and labelled with the block number; signing uses fields the user reviewed. Residual risk: a dishonest provider could hide balances or history. |

## 10. Security limitations

- Local execution does not make the application secure against a compromised host.
- A mock ledger does not prove readiness for real-money custody.
- The Web3 wallet handles real funds on public networks. It has automated tests and
  read-only checks against live networks, but has not had an independent security audit.
- AI-assisted verification cannot prove subjective work is correct.
- Transaction dry runs cannot guarantee a later external result.
- Automated tests reduce known risks but do not constitute certification.
- Legal and regulatory obligations depend on jurisdiction and the real payment model.

## 11. Review triggers

Review and update this threat model before:

- exposing the application outside localhost;
- adding a real AI, catalog, or payment provider;
- collecting real identity or delivery data;
- adding background workers or file-processing services;
- changing operator permissions;
- introducing real funds, custody, or settlement; or
- deploying to production.

