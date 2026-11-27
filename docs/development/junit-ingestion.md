# Import a JUnit report into a frozen run

Apply migration 0006, rebuild web assets and restart the API. This extends the read-only preview;
actual ingestion requires verified credentials and a selected existing run. For local identity use
identity.md. CI uses client qe-ci with attempts:ingest scope and project ci_ingest membership.
Human authors/admins may import; manual executor/viewer identities cannot. CI still cannot create
runs/targets, publish plans, submit manual attempts or close runs.

## Request contract

POST /api/v1/runs/{run_id}/imports/junit with:

- Authorization: Bearer token from the configured provider (do not put it in URLs or reports).
- Idempotency-Key: one UUID retained for every retry of this delivery.
- Content-Type: application/xml (original bytes, not JSON or multipart).
- Query framework: exact framework from the frozen case's automation metadata.
- Query artifact_id: safe stable external artifact ID, e.g. SYNTHETIC-CI-REPORT-1.
- Query expected_revision: run revision read before this new submission.
- Query run_target_id: the frozen run-target UUID used; required on runs with targets.

Only testcase qe.test_id properties map, using the selected run's published cases. Names, paths,
preview JSON and current Git files cannot supply fallback mappings. Empty/unmatched reports create
an honest receipt with zero attempts. Errors/failures map to failed; skipped remains skipped.
Unresolved entries appear in the receipt. Reports above 1 MB or 500 mapped attempts reject before
writing. The parser's 5,000-entry/resource bounds still apply. All accepted rows commit atomically.

Use an HTTP client that reads tokens from a protected environment/credential store rather than
placing them in command arguments. Example client code, assuming these environment values are
already set securely (the example never prints the token):

```python
import os
from pathlib import Path
import httpx

response = httpx.post(
    "http://127.0.0.1:8001/api/v1/runs/" + os.environ["QE_IMPORT_RUN_ID"] + "/imports/junit",
    headers={
        "Authorization": "Bearer " + os.environ["QE_CI_ACCESS_TOKEN"],
        "Idempotency-Key": os.environ["QE_IMPORT_KEY"],
        "Content-Type": "application/xml",
    },
    params={
        "framework": "pytest",
        "artifact_id": "SYNTHETIC-CI-REPORT-1",
        "expected_revision": os.environ["QE_IMPORT_REVISION"],
        "run_target_id": os.environ["QE_IMPORT_TARGET_ID"],
    },
    content=Path("examples/junit-preview/lumen.xml").read_bytes(),
    timeout=30,
)
response.raise_for_status()
receipt = response.json()
print(receipt["import_id"], receipt["matched_count"], receipt["unresolved_count"])
```

For software-only context omit the run_target_id parameter entirely. Never generate run/case/target
IDs yourself: select an existing run/target. Create new runs through the project workspace as an
author; keep CI credentials scoped to ingestion. The preview example matches one automated case
and retains two unresolved entries. The remaining manual case stays not_run.

## Retry, inspect and operate

201 means a newly committed import, 200 an original receipt replay. Keep the exact key, XML bytes
and options after a timeout or uncertain response. Changing bytes/metadata/caller with the same
key gives IDEMPOTENCY_CONFLICT. A new key with an old revision gives STALE_RUN; refresh and review
before deliberately creating a new submission. An exact authorized retry can succeed after run
closure; new imports cannot. Revisions advance once per mapped attempt plus once for the receipt.

GET /api/v1/runs/{run_id}/imports returns summaries with after_revision/limit pagination (1..100).
GET /api/v1/runs/{run_id}/imports/{import_id} returns the immutable full receipt. Both require
project access. In the workspace, refresh the run, review Automated imports and click Inspect
import to see unresolved entries and provenance. Individual attempt receipts carry import_receipt_id.
Do not interpret matched count as passed count; release gates are not implemented here.

Raw original XML is kept privately in PostgreSQL, bounded to 1 MB, with its SHA-256. It is not
returned by these endpoints. Normalized entry messages/names are producer data, rendered as text;
exclude sensitive logs from reports and protect DB backups. General evidence uploads, artifact
retrieval, report deletion/redaction and clock synchronization are not implemented. Migration
rollback refuses when import history exists; prefer forward fixes and tested backups.

## Verification

Real-provider tests use qe-ci client credentials and also verify manual-entry denial. Disposable
PostgreSQL tests cover concurrency, stale/closed imports, partial rollback, raw insertion/mutation
and receipt/report tampering. Chromium tests inspect a real CI receipt as a read-only reviewer.
No tests write to your existing demo run. CI includes these tests in the identity job.
