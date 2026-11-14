# ADR-0008: M0 foundation contracts and bounded spikes

Status: Accepted for M0, 2026-11-14.

The attached starter package contained the full architecture review pack. Its documents are
preserved under docs/; the handoff is the primary implementation guide. The workspace had no
QE repository, so implementation lives in a dedicated qe-platform directory. No unrelated
repository was changed. These documents supplied technical guidance, not authority for
external deployment, pushes or workplace integrations.

## Foundation database

Only projects exists: UUID identity, unique project slug constrained by PostgreSQL regex,
nonblank name, timezone-aware server timestamp. Migration 0001 seeds Fictional Lumen Lab with
a fixed UUID. No M1 history tables exist yet: immutability must be implemented with database
constraints/privileges and integration tests when those tables arrive, not merely ORM promises.
SQLAlchemy metadata and Alembic are checked for drift in the PostgreSQL test.

## Authentication spike

Choose the handoff's health-only option. No seeded identity, header-trusted identity, token
issuer or OIDC middleware is shipped. Unknown mutation URLs return 404 and GET-only routes
reject POST with 405; no write can succeed anonymously. The pure authorization policy is a
spike tested with synthetic principals, not an authentication implementation. Roles are
capabilities: executor may execute but not publish; author may publish but does not implicitly
execute; admin may do both. CI may only ingest with attempts:ingest on its own project, even
if its principal contains human roles. Viewer cannot write.

This narrows the backlog's request for role tests on a real write API: M0 has no such API.
API tests prove writes are absent, policy tests prove the intended permission matrix. Before
M1 writes, select a reproducible OIDC provider (local Keycloak is a candidate, not a decision),
verify issuer/audience/signatures/expiry, map project membership server-side, and test 401/403
through the actual API. Browser session/CSRF design and scoped machine credential lifecycle
remain required. Never accept Principal from request JSON or trust the spike as token validation.

## YAML contracts

The discovery examples were provisional. M0 explicitly versions kinds, uses test_type and
labels, and selects exact case_ids. Tag selection, case lifecycle and gate policy grammar are
deferred; no silent selection guesswork. Inline JSON Schema profiles avoid network resolution.
Only original Lumen examples are used. Git remains authoritative; CLI validation writes no DB.

## Canonical snapshot qe-snapshot-v1

Pure helper consumes a validated Plan and exactly its selected Cases. UTF-8 JSON, no BOM,
no trailing newline, sorted object keys, compact separators, ensure_ascii=False, finite JSON
numbers only. Strings normalize CRLF/CR to LF and Unicode NFC; other whitespace is preserved.
Normalized object-key collisions are rejected. Plan case_ids and selected items sort by ASCII
stable ID; labels are a sorted set; steps and other arrays preserve order. Optional/default
fields are included via Pydantic model_dump(mode=json). Schema changes require a new algorithm
version if bytes would change. Each item includes full case content and sha256 revision_digest;
the outer object includes algorithm, full plan metadata and items. Digest is sha256: plus
lowercase hex of canonical bytes. Returned bytes and digest are immutable Python values.

The content digest excludes Git commit, actor, clock and future allocated plan version.
A future publisher must independently verify a full Git commit OID and persist it with full
canonical bytes, selected case contents/revision digests, algorithm version, project/plan ID,
publication input fingerprint, version number/label, publisher and timestamp. It must allocate
versions transactionally, enforce idempotency and write-once records. Same contents at another
commit may share a content digest but retain distinct provenance. No publication is implemented.

## Delivery

Locked Python dependencies, CI checks and container build establish continuous integration.
Automated deployment is deliberately deferred until hosting and authentication are specified.
The repository is prepared locally without a remote, pushes or deployment. License selection
is pending owner choice; no employer material was consulted.
