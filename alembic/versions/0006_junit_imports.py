"""Atomic JUnit ingestion and immutable import receipts."""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TABLE = """
CREATE TABLE import_receipts ( id UUID NOT NULL, run_id UUID NOT NULL, revision INTEGER NOT
NULL, report_bytes BYTEA NOT NULL, input_digest VARCHAR(71) NOT NULL, report_digest
VARCHAR(71) NOT NULL, receipt_payload JSONB NOT NULL, canonical_content BYTEA NOT NULL,
receipt_digest VARCHAR(71) NOT NULL, PRIMARY KEY (id), FOREIGN KEY(id, run_id, revision)
REFERENCES run_events (id, run_id, revision), CONSTRAINT ck_import_size CHECK
(octet_length(report_bytes) BETWEEN 1 AND 1000000), CONSTRAINT ck_import_report_digest CHECK
(report_digest = 'sha256:' || encode(sha256(report_bytes), 'hex')), CONSTRAINT ck_import_bytes
CHECK (convert_from(canonical_content, 'UTF8')::jsonb = receipt_payload), CONSTRAINT
ck_import_receipt_digest CHECK (receipt_digest = 'sha256:' ||
encode(sha256(canonical_content), 'hex')), CONSTRAINT ck_import_shape CHECK
(COALESCE(receipt_payload->>'algorithm' = 'qe-junit-receipt-v1' AND
receipt_payload->>'import_id' = id::text AND receipt_payload->>'run_id' = run_id::text AND
receipt_payload->>'report_digest' = report_digest AND (receipt_payload->>'revision')::integer
= revision, false)) )
"""
CHECKS = {
    "ck_event_algorithm_source": """
(source_id = 'manual' AND request_payload->>'algorithm' IN
('qe-execution-input-v1','qe-execution-input-v2')) OR (source_id = 'junit' AND
request_payload->>'algorithm' = 'qe-execution-input-v3') OR (source_id = 'junit-import' AND
request_payload->>'algorithm' = 'qe-junit-import-v1')
""",
    "ck_event_kind": """
kind IN ('attempt', 'completed', 'cancelled', 'imported')
""",
    "ck_event_payload": """
COALESCE(request_payload->>'algorithm' IN ('qe-execution-input-v1', 'qe-execution-input-v2',
'qe-execution-input-v3', 'qe-junit-import-v1') AND request_payload->>'run_id' = run_id::text
AND request_payload->>'kind' = kind AND request_payload->>'source_id' = source_id AND
request_payload->'actor'->>'subject' = actor_subject AND request_payload->'actor'->>'issuer' =
actor_issuer, false)
""",
    "ck_event_source": """
(source_id = 'manual' AND kind IN ('attempt','completed','cancelled')) OR (source_id = 'junit'
AND kind = 'attempt') OR (source_id = 'junit-import' AND kind = 'imported')
""",
}
OLD_EVIDENCE = """
CREATE OR REPLACE FUNCTION qe_check_evidence_set() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE event_id_value uuid; parent run_events%ROWTYPE; refs jsonb; expected integer;
BEGIN
    IF TG_TABLE_NAME = 'evidence_references' THEN event_id_value := NEW.attempt_id;
    ELSE event_id_value := NEW.id; END IF;
    SELECT * INTO parent FROM run_events WHERE id = event_id_value;
    refs := parent.request_payload->'request'->'evidence_references';
    IF parent.request_payload->>'algorithm' = 'qe-execution-input-v1' THEN
        IF refs IS NOT NULL THEN
            RAISE EXCEPTION 'legacy event cannot claim evidence' USING ERRCODE = '23514';
        END IF;
        expected := 0;
    ELSE
        IF parent.kind <> 'attempt' OR refs IS NULL OR jsonb_typeof(refs) <> 'array' THEN
            RAISE EXCEPTION 'invalid evidence event' USING ERRCODE = '23514';
        END IF;
        expected := jsonb_array_length(refs);
        IF expected < 1 OR expected > 20 THEN
            RAISE EXCEPTION 'invalid evidence count' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF (SELECT count(*) FROM evidence_references WHERE attempt_id = event_id_value) <> expected
       OR EXISTS (SELECT 1 FROM evidence_references e WHERE e.attempt_id = event_id_value
                  AND e.reference_payload IS DISTINCT FROM refs->e.position)
    THEN RAISE EXCEPTION 'evidence aggregate mismatch' USING ERRCODE = '23514'; END IF;
    IF EXISTS (
        SELECT 1 FROM evidence_references e
        JOIN execution_attempts a ON a.id = e.attempt_id
        JOIN run_cases c ON c.id = a.run_case_id
        JOIN plan_items p ON p.plan_version_id = c.plan_version_id AND p.case_id = c.case_id
        WHERE e.attempt_id = event_id_value AND e.reference_payload->>'step_index' IS NOT NULL
        AND ((e.reference_payload->>'step_index')::integer < 1 OR
             (e.reference_payload->>'step_index')::integer >
                 jsonb_array_length(p.case_content->'steps'))
    ) THEN RAISE EXCEPTION 'invalid frozen evidence step' USING ERRCODE = '23514'; END IF;
    RETURN NULL;
END; $$
"""
EVIDENCE = OLD_EVIDENCE.replace(
    "= 'qe-execution-input-v1'",
    "IN ('qe-execution-input-v1', 'qe-execution-input-v3', 'qe-junit-import-v1')",
)
IMPORT_GUARD = """
CREATE FUNCTION qe_check_import_set() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent run_events%ROWTYPE; entry_event run_events%ROWTYPE; receipt import_receipts%ROWTYPE;
        import_id_value uuid; payload jsonb; expected integer;
BEGIN
    IF TG_TABLE_NAME = 'import_receipts' THEN import_id_value := NEW.id;
    ELSE
        SELECT * INTO parent FROM run_events WHERE id = NEW.id;
        IF parent.kind = 'imported' THEN import_id_value := parent.id;
        ELSIF parent.source_id = 'junit' THEN
            entry_event := parent;
            import_id_value := (parent.request_payload->'request'->>'import_id')::uuid;
        ELSE RETURN NULL; END IF;
    END IF;
    SELECT * INTO parent FROM run_events WHERE id = import_id_value;
    IF NOT FOUND OR parent.kind <> 'imported' OR parent.source_id <> 'junit-import' THEN
        RAISE EXCEPTION 'automated attempt lacks import event' USING ERRCODE = '23514';
    END IF;
    SELECT * INTO receipt FROM import_receipts WHERE id = import_id_value;
    IF NOT FOUND THEN RAISE EXCEPTION 'import event lacks receipt' USING ERRCODE = '23514'; END IF;
    payload := receipt.receipt_payload;
    IF entry_event.id IS NOT NULL THEN
        IF entry_event.run_id <> receipt.run_id OR
           entry_event.actor_subject <> parent.actor_subject OR
           entry_event.actor_issuer <> parent.actor_issuer OR
           NOT EXISTS (SELECT 1 FROM jsonb_array_elements(payload->'entries') item
                       WHERE item->>'attempt_id' = entry_event.id::text)
        THEN RAISE EXCEPTION 'automated attempt is outside import receipt' USING ERRCODE = '23514';
        END IF;
        RETURN NULL;
    END IF;
    expected := (payload->>'matched_count')::integer;
    IF NOT COALESCE(
        jsonb_typeof(payload->'entries') = 'array' AND expected BETWEEN 0 AND 500 AND
        jsonb_array_length(payload->'entries') = (payload->>'entry_count')::integer AND
        (payload->>'entry_count')::integer = expected + (payload->>'unresolved_count')::integer AND
        (payload->>'unresolved_count')::integer >= 0 AND
        (payload->>'initial_revision')::integer + expected + 1 = parent.revision AND
        payload->'actor'->>'subject' = parent.actor_subject AND
        payload->'actor'->>'issuer' = parent.actor_issuer AND
        payload->>'submission_id' = parent.submission_id::text AND
        payload->>'source_id' = parent.source_id AND
        payload->>'actor_kind' = parent.request_payload->'request'->>'actor_kind' AND
        payload->>'client_id' = parent.request_payload->'request'->>'client_id' AND
        (payload->>'recorded_at')::timestamptz = parent.recorded_at AND
        parent.request_payload->'request'->>'report_digest' = receipt.report_digest AND
        parent.request_payload->'request'->>'input_digest' = receipt.input_digest AND
        parent.request_payload->'request'->'options'->>'framework' = payload->>'framework' AND
        parent.request_payload->'request'->'options'->>'artifact_id' = payload->>'artifact_id' AND
        parent.request_payload->'request'->'options'->>'expected_revision' =
            payload->>'initial_revision', false)
       OR (parent.request_payload->'request'->'options'->>'run_target_id')
           IS DISTINCT FROM (payload->>'run_target_id') THEN
        RAISE EXCEPTION 'import receipt metadata mismatch' USING ERRCODE = '23514';
    END IF;
    IF (SELECT count(*) FROM run_events e WHERE e.source_id = 'junit' AND
           e.request_payload->'request'->>'import_id' = import_id_value::text) <> expected
    THEN RAISE EXCEPTION 'import attempt count mismatch' USING ERRCODE = '23514'; END IF;
    IF EXISTS (
        SELECT 1 FROM run_events e JOIN execution_attempts a ON a.id = e.id
        WHERE e.source_id = 'junit' AND
              e.request_payload->'request'->>'import_id' = import_id_value::text AND (
          e.run_id <> receipt.run_id OR e.actor_subject <> parent.actor_subject OR
          e.actor_issuer <> parent.actor_issuer OR
          e.request_payload->'request'->>'report_digest' IS DISTINCT FROM receipt.report_digest OR
          a.run_target_id::text IS DISTINCT FROM payload->>'run_target_id' OR
          e.revision <= (payload->>'initial_revision')::integer OR e.revision >= parent.revision OR
          NOT EXISTS (SELECT 1 FROM jsonb_array_elements(payload->'entries') item
                      JOIN run_cases c ON c.id = a.run_case_id
                      WHERE item->>'attempt_id' = e.id::text AND item->>'case_id' = c.case_id AND
                            item->>'outcome' = a.outcome AND item->>'issue' IS NULL AND
                            (item->>'attempt_revision')::integer = e.revision AND
                            item->>'source_index' = e.request_payload->'request'->>'source_index')
        )
    ) OR (SELECT count(*) FROM jsonb_array_elements(payload->'entries') item
          WHERE item->>'attempt_id' IS NOT NULL AND item->>'case_id' IS NOT NULL) <> expected
       OR EXISTS (SELECT 1 FROM jsonb_array_elements(payload->'entries') item
                  WHERE (item->>'case_id' IS NULL) IS DISTINCT FROM (item->>'attempt_id' IS NULL))
    THEN RAISE EXCEPTION 'import attempt payload mismatch' USING ERRCODE = '23514'; END IF;
    RETURN NULL;
END; $$
"""


def upgrade() -> None:
    op.execute(TABLE)
    for name, statement in CHECKS.items():
        if name != "ck_event_algorithm_source":
            op.drop_constraint(name, "run_events", type_="check")
        op.create_check_constraint(name, "run_events", statement)
    op.execute(EVIDENCE)
    op.execute(IMPORT_GUARD)
    for table in ("run_events", "execution_attempts", "import_receipts"):
        op.execute(
            f"CREATE CONSTRAINT TRIGGER complete_import_set AFTER INSERT ON {table} "
            "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION qe_check_import_set()"
        )
    op.execute(
        "CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON import_receipts "
        "FOR EACH ROW EXECUTE FUNCTION qe_reject_history_change()"
    )
    op.execute(
        "CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON import_receipts "
        "FOR EACH STATEMENT EXECUTE FUNCTION qe_reject_history_change()"
    )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM run_events WHERE source_id <> 'manual')
        THEN RAISE EXCEPTION 'import history prevents downgrade; use a backup or forward fix';
        END IF; END $$""")
    for table in ("run_events", "execution_attempts", "import_receipts"):
        op.execute(f"DROP TRIGGER complete_import_set ON {table}")
    op.drop_table("import_receipts")
    op.execute("DROP FUNCTION qe_check_import_set()")
    op.execute(OLD_EVIDENCE)
    for name in CHECKS:
        op.drop_constraint(name, "run_events", type_="check")
    op.create_check_constraint(
        "ck_event_kind", "run_events", "kind IN ('attempt','completed','cancelled')"
    )
    op.create_check_constraint("ck_event_source", "run_events", "source_id = 'manual'")
    op.create_check_constraint(
        "ck_event_payload",
        "run_events",
        " ".join(CHECKS["ck_event_payload"].split()).replace(
            ", 'qe-execution-input-v3', 'qe-junit-import-v1'", ""
        ),
    )
