# ADR-0001: Use a Django modular monolith

## Status

Accepted

## Date

2026-10-12

## Context

The MVP needs authentication, server-rendered workflows, validation, relational data,
financial transactions, policy enforcement, and local Docker development. The source
plans proposed both a Django stack and a separate Next.js plus FastAPI stack. Supporting
both would duplicate authentication, validation, deployment, and interface contracts
before the product has proven its core security model.

## Decision

Use one Python Django application organized as domain applications. Render the browser
interface with Django templates and minimal JavaScript. Store durable data in PostgreSQL.
Run Django and PostgreSQL through Docker Compose during local development.

Add Redis, Celery, or another service only when a demonstrated workflow cannot be
handled reliably in the initial stack.

## Alternatives considered

### Next.js frontend with FastAPI backend

This provides a strong API and client separation but creates two application stacks,
duplicates validation and authentication concerns, and increases deployment work.
Rejected for the local MVP.

### Multiple services from the start

This separates runtime boundaries but adds networking, distributed failure modes, and
operational overhead before workload or team size requires them. Rejected for the MVP.

### Django REST API with a separate single-page application

This remains a possible future interface but does not help prove the ledger and policy
model. Deferred until a concrete client requirement exists.

## Consequences

- One framework owns sessions, CSRF, forms, ORM, migrations, views, and templates.
- Domain boundaries remain explicit so selected modules can be extracted later.
- Server-rendered interactions keep authoritative calculations on the backend.
- Rich client interaction may require later API work if product needs change.
- The team must prevent the monolith from becoming a set of views with mixed business logic.

