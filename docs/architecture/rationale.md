# Architectural rationale

This summary describes documented choices and their consequences. The detailed ADRs record the
original alternatives; [review remediation](decisions/0028-independent-review-remediation.md)
updates the unsafe gate/closure defaults without rewriting stored history.

## Git definitions, database execution history

Git provides reviewable YAML cases, plans and profile schemas. A published plan materializes the
selected content at a full commit, with deterministic hashes, in PostgreSQL. Keeping only a Git
pointer would make historical interpretation depend on an available, unchanged repository. The
extra snapshot storage preserves instructions even when the source disappears. Definitions change
through a new publication; run context changes through a new run.

## A modular monolith with local transactions

FastAPI routes and a Typer CLI adapt domain/application services. PostgreSQL supplies foreign keys,
uniqueness, parent-row locking and append-only guards. A single backend keeps publication, attempts
and imports transactional without distributed compensation. It also means shared database ownership
and discipline at module boundaries remain important. SQLAlchemy uses one bounded pool per app
instance; production runtime/migration role separation remains necessary.

## Explicit delivery and immutable meaning

A delivery key identifies one submission, not one test. Identical actor/input retries return the
original receipt; deliberate retests append new attempts. Revision preconditions expose stale
writes. Atomic JUnit imports retain unresolved entries rather than guessing case identity. Latest
outcomes are projections, not edits to previous observations. This costs ledger storage and per-run
serialization but makes retry and concurrency behavior inspectable.

## Coverage-aware completion and gates

All selected cases are currently applicable to all selected targets (one null-target scope for
software-only runs). Ordinary completion requires every pair to have an outcome, including blocked
or skipped. Completion does not imply passing. New gates default to policy 2, which evaluates each
pair; one target's pass cannot hide another's failure or missing outcome. Old policy-1 receipts
retain their exact bytes and historical limitations. New multi-target v1 evaluations are refused.
A saved decision records its policy and pinned inputs; it is not automatic deployment approval.

## Delegated identity and bounded credentials

OIDC/PKCE delegates human authentication to an established provider; authorization stays on the
server. CI receives ingestion and owner-bound receipt access, not human project browsing. Snapshot
credential-key checks are a best-effort heuristic: they reduce accidental retention but cannot
recognize a secret stored under an innocent key. Database owners, provider administrators and local
Docker operators remain trusted; this MVP does not certify a production security boundary.

## Deliberate limits

The thin TypeScript DOM workspace keeps rule evaluation on the server. Evidence is typed references
and source-native clock metadata; uploads, retention/scanning and clock alignment need separate
security and product design. Avoiding those workflows keeps this release focused on reproducible
execution. Automated browser evidence supports engineering acceptance, not independent operator
usability or accessibility certification. See the [ADR collection](../adr/README.md) and
[security boundaries](../release/security-and-threats.md).
