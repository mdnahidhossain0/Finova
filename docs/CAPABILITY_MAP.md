# AgentWallet Capability Map

## Product boundary

AgentWallet is a local-first Django research MVP for internal wallet transfers,
money requests, AI-assisted product discovery, and guarded task payments.
AgentGuard is a security module inside AgentWallet, not a separate technology
stack or autonomous payment authority.

The MVP uses simulated balances and conditional payment holds. It does not
provide licensed escrow, custody, deposits, withdrawals, or real payment rails.

## Capabilities

| Module ID | Responsibility | Depends on |
|---|---|---|
| `identity-access` | Registration, login, sessions, profiles, ownership checks, and step-up authentication hooks | - |
| `wallet-ledger` | Wallet accounts, immutable double-entry ledger, balances, transfers, and reversals | `identity-access` |
| `money-requests` | Create, accept, decline, cancel, expire, and rate-limit requests | `identity-access`, `wallet-ledger` |
| `catalog-search` | Product sources, normalized listings, natural-language intent parsing, and deterministic filtering | `identity-access` |
| `purchase-proposals` | Immutable product proposals, totals, expiry, approval fingerprints, and simulated orders | `catalog-search`, `wallet-ledger` |
| `agentguard-policy` | Task authorization envelopes, tool permissions, spending limits, action normalization, and deterministic allow/block decisions | `identity-access` |
| `agentguard-verification` | Acceptance criteria, artifact checks, verification evidence, and review outcomes | `agentguard-policy` |
| `conditional-payments` | Simulated holds, release, refund, expiry, and dispute states controlled by policy and verification | `wallet-ledger`, `agentguard-policy`, `agentguard-verification` |
| `audit-operations` | Append-only audit events, security dashboard, redacted logs, backups, and experiment reporting | All modules |

## Dependency order

1. `identity-access`
2. `wallet-ledger` and `agentguard-policy`
3. `money-requests` and `catalog-search`
4. `agentguard-verification` and `purchase-proposals`
5. `conditional-payments`
6. `audit-operations`

## Technology constraints

- Python and Django application backend
- Django templates with minimal JavaScript and CSS
- PostgreSQL as the durable data store
- Docker Compose for local development
- Django Forms and service-layer validation
- Django TestCase or pytest-django for automated tests
- Optional Celery and Redis only when a measured workflow requires background work
- Mock catalog and payment adapters by default

## Explicit exclusions for the MVP

- Next.js, FastAPI, LangGraph, Solidity, Web3, and blockchain settlement
- Real escrow, customer-fund custody, bank rails, or mobile-money rails
- Autonomous payment approval or ledger writes by an AI model
- Arbitrary agent shell access, unrestricted networking, or access to secrets
- Agent marketplace, token economy, reputation system, and cross-chain support

