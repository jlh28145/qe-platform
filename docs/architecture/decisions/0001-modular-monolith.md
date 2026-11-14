# ADR-0001: Modular monolith with API, CLI and thin executor UI

- **Status:** Accepted for architecture baseline; re-evaluate after prototype
- **Date:** 2026-11-14
- **Context:** One small QE team, solo portfolio maintainership, multiple domain concepts, and strong portability requirements.

## Decision

Implement one Python/FastAPI backend organized by domain modules (`catalog`, `plans`, `execution`, `contexts`, `ingestion`, `evidence`, `gates`, `identity`). Build a Typer CLI over application use cases and a small responsive browser application over versioned REST endpoints. Avoid networked service-to-service calls internally.

## Alternatives

- **Microservices:** deploy/trace/secure multiple services and compensate for distributed transactions; unjustified here.
- **Single flat CRUD package:** fastest week one but makes domain invariants and evolution harder to review.

## Consequences

- One deployable backend and database simplify local setup and end-to-end tests.
- Strict module boundaries must be maintained in code review; shared database doesn't excuse arbitrary cross-module writes.
- Use FastAPI routers per domain; ensure domain logic is independent of HTTP routes.
- Reconsider splitting modules only if security, load, or independent deployment requirements actually demand it.
