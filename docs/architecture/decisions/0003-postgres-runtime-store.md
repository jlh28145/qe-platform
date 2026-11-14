# ADR-0003: PostgreSQL for shared runtime records

- **Status:** Accepted for architecture baseline
- **Date:** 2026-11-14

## Context

Several testers may submit execution results, CI may retry reports, and immutable snapshots need transactional creation and reliable uniqueness constraints.

## Decision

Use PostgreSQL as the only supported team deployment store for published plans, runs, attempts, contexts, and evidence metadata. Use SQLAlchemy ORM + Alembic migrations. Use relational tables for identities/foreign keys and validated JSONB for product-specific environment/target attributes. SQLite may be used for isolated fast unit tests but does **not** qualify concurrency or deployment behavior.

## Alternatives

- **SQLite as team server DB:** excellent prototype simplicity but different concurrency characteristics and operational patterns.
- **Git commits for result history:** poor fit for high-frequency results, multiple operators and transactional idempotency.
- **Document-only DB:** weakens relational integrity of plan/run/attempt links at this scale.

## Consequences

- Docker Compose needs a DB service; migration and backup/restore test are required.
- Test uniqueness and concurrent submissions against PostgreSQL in CI.
- Don't over-index JSONB or build a generalized analytics warehouse in MVP.
