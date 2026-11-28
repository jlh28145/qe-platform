# Contributing

Use Python 3.12+, uv and Node 22+. Keep fixtures independently authored and fictional. Do not copy
employer code, documents, cases, infrastructure identifiers or credentials. Git owns authored
case/plan/profile definitions; PostgreSQL owns immutable runtime history. Changes to canonical
algorithms, authorization or historical semantics require an ADR and compatibility tests.

Start with the [developer setup](docs/development/mvp-walkthrough.md#setup) or [isolated Docker demo](docs/development/docker-demo.md).
Run Ruff lint/format, strict mypy, TypeScript, Prettier, pytest and package build checks described in
the [verification guide](docs/release/verification.md). Database tests require a fresh disposable DB;
provider/browser tests are opt-in and must not target personal run history. Never disable integrity
constraints to make a test pass. Document migrations and refusal-to-downgrade behavior.

Keep business rules in application/domain modules, not transport handlers. Preserve delivery keys
on retries, validate project scope, render producer content as text and omit credentials/raw URL
queries from diagnostics. Include relevant negative/integrity tests, setup/API changes and clear
verification evidence in reviewable commits. Contributions are under the repository's MIT license.

AI tools assisted implementation, tests and documentation. Maintainer review and automated checks
are separate from independent human usability/security validation; neither generated code nor green
CI is an originality, correctness or security guarantee. Disclose substantive assistance and actual
validation in change descriptions. Keep synthetic fixtures separate from any workplace material.
