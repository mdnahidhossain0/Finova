# AgentWallet MVP Development Roadmap

Status: Draft for review  
Date: 2026-10-12

## Delivery principle

Build complete, testable user paths in dependency order. Each phase ends with a
working local demonstration and automated checks. Do not create empty modules for
future phases.

## Phase 0: Foundation

Build:

- Django project and settings split;
- PostgreSQL and Docker Compose;
- environment template and secret exclusions;
- base template, navigation, and basic health check; and
- test, formatting, and security-check commands.

Exit criteria:

- `web` and `db` start locally;
- database is not exposed to the host;
- Django checks and baseline tests pass; and
- no real secret is committed.

## Phase 1: Identity and access

Build registration, login, logout, minimum profile, session behavior, owner permission
helpers, and redacted audit events.

Exit criteria:

- private pages require authentication;
- direct object-access tests prevent cross-user access;
- CSRF and session tests pass; and
- sensitive audit events contain no prohibited data.

## Phase 2: Wallet ledger and transfers

Build USD, BDT, and CNY wallet accounts, double-entry ledger, balance queries,
transfer confirmation, posting, idempotency, and reversal support.

Exit criteria:

- entries balance by currency;
- currencies never mix in one posting;
- concurrent transfers cannot overspend; and
- repeated confirmation posts once.

## Phase 3: Money requests

Build create, view, accept, decline, cancel, expire, and basic abuse controls.

Exit criteria:

- requests never debit automatically;
- only the assigned payer can accept;
- acceptance produces exactly one transfer; and
- every state transition is tested.

## Phase 4: Catalog, AI, and proposals

Build mock catalog search, strict intent schema, Gemini, Groq, OpenAI, and
OpenAI-compatible adapters, normalized results, proposal snapshots, approval
fingerprints, and mock orders.

Exit criteria:

- every provider returns one validated internal schema;
- unapproved provider URLs are rejected;
- malformed or injected content cannot grant authority;
- material proposal changes require approval again; and
- checkout remains simulated.

## Phase 5: AgentGuard policy and verification

Build versioned tasks, policies, allowed tools and actions, structured intents, atomic
budget reservations, deterministic decisions, artifact submission, acceptance criteria,
and verification runs.

Exit criteria:

- unauthorized tools, recipients, and amounts are blocked;
- concurrent reservations cannot exceed a budget;
- required criterion failure prevents a passing verdict; and
- decision evidence is auditable.

## Phase 6: Conditional payments and disputes

Build simulated holds, release, refund, expiry, dispute freeze, 24-hour negotiation,
operator resolution, and preservation holds.

Exit criteria:

- release and refund preserve ledger invariants;
- replay cannot settle twice;
- a dispute freezes automatic settlement;
- only authorized operators resolve escalation; and
- outcomes are limited to full release or full refund.

## Phase 7: Dashboard, retention, and experiments

Build owner-scoped timelines, operator security views, retention management command,
account-deletion pseudonymization, backup and restore scripts, and matched experiment
scenarios.

Exit criteria:

- sensitive history is owner-scoped;
- retention respects disputes and preservation holds;
- a restored database passes ledger invariants; and
- no-guard, fixed-cap, and full-guard experiments report attempts plus p50 and p95 latency.

## Phase 8: MVP hardening

Run complete authorization, concurrency, adversarial, accessibility, browser, secret,
dependency, container, and recovery checks. Resolve or explicitly accept findings.

Exit criteria:

- every approved MVP success criterion has evidence;
- no unreviewed critical finding remains;
- simulated-money language is consistent; and
- production or real-payment claims are absent.

## Phase 9: Unified assistant and evidence-backed planning

Build owner-scoped conversations, schema-validated Ollama responses, deterministic fallback,
Brave source discovery, SSRF-resistant retrieval, saved budget revisions, project plans,
truthful direct-link checkout fallback, and assistant links into existing proposal and
AgentGuard workflows.

Exit criteria:

- model and retrieved content cannot authorize or execute financial actions;
- unsupported checkout never mutates the ledger or claims completion;
- estimates distinguish missing evidence from sourced ranges;
- research records source URLs and observation times; and
- existing wallet, shopping, AgentGuard, audit, and recovery tests remain green.

## Deferred beyond the MVP

- Real payment provider integration
- Licensed escrow or custody
- Currency conversion
- Partial dispute settlement and appeal tiers
- Public production deployment
- Agent marketplace and reputation
- Mobile applications

