# AgentWallet Documentation

AgentWallet is a local-first Django research MVP for internal wallet activity,
AI-assisted shopping, and policy-controlled task payments. AgentGuard is the
security layer inside AgentWallet. It does not independently hold keys, approve
payments, or write ledger balances.

## Document index

| Document | Purpose | Status |
|---|---|---|
| [Local Docker deployment](LOCAL_DOCKER_DEPLOYMENT.md) | Start, access, verify, and stop the complete local stack | Current |
| [Capability map](CAPABILITY_MAP.md) | Stable module boundaries and dependency order | Approved |
| [Requirements](REQUIREMENTS.md) | Product scope, requirements, constraints, and success criteria | Approved for MVP |
| [Technical design](TECHNICAL_DESIGN.md) | Django architecture, workflows, interfaces, and operations | Approved for MVP |
| [Threat model](THREAT_MODEL.md) | Assets, trust boundaries, threats, and mitigations | Approved for MVP |
| [Data model](DATA_MODEL.md) | Entities, state machines, constraints, and invariants | Approved for MVP |
| [Test strategy](TEST_STRATEGY.md) | Required test levels and release gates | Approved for MVP |
| [Development roadmap](DEVELOPMENT_ROADMAP.md) | Delivery phases, dependencies, and exit criteria | Draft for review |
| [Documentation plan](DOCUMENTATION_PLAN.md) | Documentation scope and assumptions | Approved |
| [ADR-0001](decisions/0001-django-modular-monolith.md) | Django modular monolith decision | Accepted |
| [ADR-0002](decisions/0002-simulated-conditional-payments.md) | Simulated conditional payments decision | Accepted |
| [ADR-0003](decisions/0003-disputes-and-retention.md) | MVP dispute authority and data retention | Accepted |

## Source hierarchy

When documents conflict, use this order:

1. Approved architecture decision records
2. Approved requirements
3. Capability map
4. Technical design and supporting documents
5. Original planning material

Update affected documents together when a product or architecture decision changes.

