# AgentWallet Documentation Plan

## Assumptions requiring approval

1. AgentWallet and AgentGuard are one Django product.
2. AgentGuard is a deterministic security layer around agent actions.
3. All MVP money is simulated or represented in an internal test ledger.
4. A conditional payment hold is not described as licensed escrow.
5. The first release runs locally through Docker Compose.
6. PostgreSQL is the only required infrastructure service besides Django.
7. Gemini, Groq, OpenAI, and configured OpenAI-compatible APIs are supported AI adapters.
8. Celery, Redis, and real payment providers remain optional infrastructure or adapters.

## Documents to produce after capability-map approval

| Document | Purpose |
|---|---|
| `REQUIREMENTS.md` | Product objectives, actors, functional requirements, non-functional requirements, scope, and acceptance criteria |
| `TECHNICAL_DESIGN.md` | Django architecture, module boundaries, data model, workflows, interfaces, security controls, and local deployment |
| `THREAT_MODEL.md` | Assets, actors, trust boundaries, abuse cases, mitigations, and residual risks |
| `DATA_MODEL.md` | Core entities, relationships, constraints, state machines, and ledger invariants |
| `TEST_STRATEGY.md` | Unit, integration, authorization, concurrency, adversarial, recovery, and acceptance testing |
| `DEVELOPMENT_ROADMAP.md` | Thin implementation phases, dependencies, exit criteria, and deferred work |
| `decisions/0001-django-modular-monolith.md` | Why the MVP uses Django templates and a modular monolith |
| `decisions/0002-simulated-conditional-payments.md` | Why real escrow and payment custody are excluded from the MVP |

## Documentation rules

- Requirements use stable IDs so tests and tasks can reference them.
- AI output is always documented as untrusted input.
- Financial state changes require deterministic checks and explicit user approval.
- Security claims must be measurable and must not imply certification.
- Deferred features remain visibly out of scope instead of receiving speculative designs.

## Approval gate

Approve or amend `CAPABILITY_MAP.md` and the assumptions above before the
detailed specifications are written. This prevents requirements from embedding
the wrong module boundaries or payment model.
