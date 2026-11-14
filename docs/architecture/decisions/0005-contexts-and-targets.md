# ADR-0005: Versioned environment schemas and immutable target snapshots

- **Status:** Accepted for architecture baseline
- **Date:** 2026-11-14

## Context

A web service, simulated robot, embedded controller and field vehicle need different test configuration metadata. A stable hardware asset can have different firmware versions across runs.

## Decision

`EnvironmentProfile` defines a versioned schema (common typed core + JSON Schema extensions). Each TestRun captures an immutable `EnvironmentSnapshot` for the shared context (software build, lab/field/sim, external services, etc.). `TestTarget` stores project-scoped stable asset identity. Each run captures distinct immutable `TestTargetSnapshot` records with as-tested hardware/firmware/config and links through `RunTarget`. Target-specific attempts identify the RunTarget used.

Use safe project-local labels by default: no real VIN, full serial, operator's GPS or secrets. Capture source/provenance of fields (`operator`, `CI`, `probe`) and never claim operator entries were measured automatically.

## Alternatives

- **Hardcoded vehicle table:** cannot handle browser-only or other hardware products without migrations.
- **One unvalidated JSON blob:** flexible but prevents meaningful consistency checks.
- **Only live device inventory references:** later firmware updates corrupt historical interpretation.

## Consequences

- Validating versioned JSON extensions adds code; it is justified by repeatability.
- A run with several devices is supported, but each attempt must explicitly pick a target where required.
- If a selected target's actual configuration changes mid-test, create a fresh snapshot and a new run in MVP.
