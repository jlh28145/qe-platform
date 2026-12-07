# Preview JUnit mapping without ingesting results

From the repository root:

```bash
uv sync --locked --python 3.12
uv run qe inspect-junit examples/junit-preview/lumen.xml examples smoke --framework pytest
```

The original synthetic report produces three entries: one mapped to TC-SOFT-01, one unmapped
future ID and one missing stable ID. The JSON output includes preview_only=true, original report
digest, mapping digest, source indexes, normalized outcomes and unresolved issue codes. No sign-in,
Keycloak or database is required. Neither report nor definitions are modified. Running it twice
creates no history because ingestion is not implemented by this command.

Command arguments are REPORT DEFINITIONS_DIRECTORY PLAN_ID and required --framework. It reads a
local working-tree plan; this is not a published-run import. Only selected automated cases with
matching framework and automation.test_id can map. Add an explicit testcase property in the
producer's JUnit report, for example:

```xml
<testcase name="a_name_that_can_change" classname="a.module.that.can.change" time="0.004200">
  <properties>
    <property name="qe.test_id" value="lumen-save-draft"/>
  </properties>
</testcase>
```

The corresponding existing authored metadata is:

```yaml
automation:
  framework: pytest
  test_id: lumen-save-draft
```

Names/paths do not supply fallback IDs. Missing IDs, duplicate report IDs, invalid/duplicate
properties, ambiguous mappings and IDs outside the selected plan stay unresolved. Every report
entry remains visible; no unmatched result silently becomes a passed case. Repeated/parameterized
results require distinct stable identity or a future explicit aggregation policy.

The preview rejects DTD/entity declarations, external resources, XInclude, malformed/oversized
reports, excessive nesting/entry counts, contradictory outcomes and invalid durations. It ignores
suite totals and excludes raw stdout/stderr/stack trace bodies. XML comments and whitespace still
affect the original-byte report digest. Failure/error normalize to failed; skipped stays skipped.
Native duration precision is preserved as a string. Source-supplied names and bounded failure
message attributes remain report data; avoid publishing outputs that contain sensitive metadata.

This is the first M2 parsing/mapping increment. Authenticated run ingestion and immutable delivery
receipts are now available through the [ingestion API](junit-ingestion.md). See ADR-0016 for the boundary and limits.
