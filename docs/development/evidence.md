# Existing evidence references

M1 supports metadata for existing lab/CI artifacts; it does not upload or retrieve files.
Apply the current migration head (0008) and rebuild/restart as described in execution-ui.md.
Migration 0005 introduced evidence references; 0006 adds automated ingestion.
Use stable lab IDs or HTTPS URIs with no credentials, query strings or fragments. Never paste
tokens, signed URLs, sensitive device IDs or raw evidence content into reference fields.

## Browser workflow

1. Open a run in the execution workspace and sign in as executor/admin.
2. Select a case and confirm its frozen target as usual.
3. Under Existing evidence references, click Add evidence reference.
4. Choose a kind and reference type. Enter an existing fictional lab ID, e.g. DEMO-LOG-004,
   or a stable HTTPS URI. Add a description if useful.
5. Expand Step, checksum and native clock to associate a 1-based step number or optional clock
   metadata. For a device log use domain=device_monotonic_since_boot, units=milliseconds,
   origin=fictional-boot-1, native start=000123.4500. For a video add another reference with
   domain=video_presentation_time, units=seconds, native start=0.000000. Both domain and units
   are required if any clock fields are supplied. The system does not synchronize these clocks.
6. Record the outcome/observation and save. References appear on that exact attempt in history.
   A successful retest does not remove the earlier failure's evidence.

Availability, checksum and external retention are unverified. Source-reported SHA-256 is not a
platform verification result. Use your external artifact service's access controls. References
are immutable; the UI cannot append/edit/delete them after saving. Corrected metadata requires
a deliberate new attempt pending a future amendment/redaction policy.

## API example

Add this optional field to a normal POST /api/v1/runs/{run_id}/attempts request, using the same
verified identity, expected revision, selected case/target and UUID Idempotency-Key rules:

```json
{
  "evidence_references": [
    {
      "kind": "log",
      "locator_type": "artifact_id",
      "locator": "DEMO-LOG-004",
      "step_index": 1,
      "timebase": {
        "domain": "device_monotonic_since_boot",
        "units": "milliseconds",
        "origin": "fictional-boot-1",
        "native_start": "000123.4500",
        "sync_quality": "unknown"
      }
    }
  ]
}
```

This is the evidence field only, not a complete attempt request. The public contract is in
OpenAPI and evidence/contracts.py. API-only provenance fields include source capture time,
reported offset/uncertainty, sync method, tick rate, timezone and discontinuities. Native values
are strings, never inferred UTC timestamps. Unknown fields, invalid locators, >20 references
and nonexistent frozen steps are rejected before committing any attempt or references.

Without evidence, omit the field or send []. Both preserve legacy submission fingerprints.
For uncertain writes retry the same key/body; changing evidence with that key returns 409.
Read associations through the authorized attempt history route. No arbitrary evidence lookup
or file download endpoint is provided. Migration rollback refuses when evidence history exists.
