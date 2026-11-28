# Implemented system and sequence diagrams

Baseline component/domain diagrams remain in [architecture overview](../architecture/overview.md)
and [domain model](../architecture/domain-model.md). These diagrams describe implemented flows.

```mermaid
flowchart LR
  Git[Reviewed Git YAML] --> Publisher[Allowlisted pinned publisher]
  CLI[Authenticated Typer CLI] --> API[FastAPI modular monolith]
  UI[Responsive execution workspace] --> API
  CI[Scoped CI identity and JUnit] --> API
  API --> Publisher
  Publisher --> DB[(PostgreSQL immutable snapshots and ledgers)]
  API --> DB
  IdP[OIDC provider / local Keycloak] --> API
  Artifacts[External lab artifacts] -. references only, no retrieval .-> API
```

## Publication and reusable plans

```mermaid
sequenceDiagram
  actor Author
  participant Git
  participant API
  participant DB
  Author->>Git: Commit cases, profiles, ID/label plan selectors
  Author->>API: Publish full commit + submission UUID (verified author)
  API->>Git: Read allowlisted pinned tree, validate/resolve selection
  API->>DB: Lock project, allocate version, store canonical contents/digests
  DB-->>API: Immutable plan and receipt
  API-->>Author: Version label and source identity
  Author->>API: Retry identical submission
  API-->>Author: Original version, no duplicate
```

## Frozen environments, targets and attempts

```mermaid
sequenceDiagram
  actor Author
  actor Operator
  participant API
  participant DB
  Author->>API: Create Run A with plan v1, actual build/target values
  API->>DB: Validate pinned profiles, store independent context snapshots
  Author->>API: Create Run B with same plan, different build/firmware
  API->>DB: Store separate run/context/selected-case rows
  Operator->>API: Confirm frozen unit, outcome + key + expected revision
  API->>DB: Authorize, lock run, append attributable attempt/event
  API-->>Operator: Original receipt and new revision
  Operator->>API: Retest using a new delivery key
  API->>DB: Append new attempt, retain earlier result
```

## Atomic automation and immutable decisions

```mermaid
sequenceDiagram
  participant CI
  participant API
  participant DB
  actor Reviewer
  CI->>API: Scoped token + JUnit bytes + stable IDs + delivery key
  API->>API: Parse safely, resolve only published stable mappings
  API->>DB: Append mapped attempts and unresolved import receipt atomically
  Reviewer->>API: Evaluate explicit policy version at expected revision
  API->>DB: Lock run, capture report and optional per-target coverage
  API->>DB: Append immutable policy/input/decision receipt
  Reviewer->>API: Export original stored decision after later retests
  API-->>Reviewer: Original JSON/Markdown, no reevaluation
```

## Evidence references and native clocks (implemented lifecycle)

```mermaid
sequenceDiagram
  actor Operator
  participant API
  participant DB
  participant External as External artifact owner
  Operator->>API: Attempt + typed artifact ID/HTTPS reference + optional native timebase
  API->>API: Validate locator, units/domain, bounds and schema
  API->>DB: Append reference with exact attempt/target correlation
  API-->>Operator: Receipt, externally managed retention and unknown alignment
  Note over API,External: API never fetches artifact, upload/scanning/deletion/alignment are deferred
  actor Reader
  Reader->>API: Authorized historical report
  API-->>Reader: Original metadata/timebase, no inferred UTC or synchronization
```
