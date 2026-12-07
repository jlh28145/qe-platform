# Operator demonstration and acceptance evidence

Persona: a fictional technician testing a simulated Lumen beacon, with no Git/YAML/terminal work
in the execution flow. This is an automated persona demonstration, not a study involving an
independent non-engineering participant. A moderated external session remains future validation.

1. An author publishes a pinned plan and prepares a run with actual fictional build/unit values.
2. The technician signs in through the application and reads action/expected-result instructions.
3. Using only Tab/arrow/space/typing/Enter controls after sign-in, they select and explicitly confirm
   the frozen unit, choose Couldn't test (blocked), explain the missing fictional power adapter,
   and save.
4. A receipt and revision 1 are visible; the blocked observation remains in history. Executed stays
   zero, distinguishing recorded blocked work from a pass/fail execution.
5. Reviewers can inspect contexts, independent Run B, imports, coverage, historical gates and exports.

The keyboard scenario is in web/tests/execution.spec.mjs and uses its own freshly created run.
Existing browser scenarios additionally verify uncertain-delivery retries, retests, read-only roles,
source changes, two environments, native evidence clocks, scoped imports, mobile overflow and
historical decision/download semantics.

For the private recording, first run the actual Docker verifier to create a **fresh operator run**:

```bash
uv run python scripts/verify_docker_demo.py
cd web
node record-operator-demo.mjs
node record-demo.mjs
cd ..
```

The first recorder explicitly appends one blocked attempt to that dedicated synthetic run and
refuses to proceed when its revision is no longer 0. Rerun the verifier for another fresh operator
recording; do not delete history. The second recorder is the read-only reviewer tour. Both use
loopback-only demo endpoints, generated private demo credentials and ignored private output folders.
Recordings contain page content/masked login fields and fictional results; no trace/storage-state/
token file is exported. Review before external sharing. Final artifact manifests are referenced
in the completion report.
