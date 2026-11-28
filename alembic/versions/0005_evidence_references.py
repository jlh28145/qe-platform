"""Immutable attempt-specific evidence metadata and native timebases."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TABLE = """
CREATE TABLE evidence_references ( id UUID NOT NULL, attempt_id UUID NOT NULL, position
INTEGER NOT NULL, reference_payload JSONB NOT NULL, canonical_content BYTEA NOT NULL,
payload_digest VARCHAR(71) NOT NULL, PRIMARY KEY (id), CONSTRAINT uq_evidence_position UNIQUE
(attempt_id, position), CONSTRAINT ck_evidence_position CHECK (position >= 0 AND position <
20), CONSTRAINT ck_evidence_bytes CHECK (convert_from(canonical_content, 'UTF8')::jsonb =
reference_payload), CONSTRAINT ck_evidence_digest CHECK (payload_digest = 'sha256:' ||
encode(sha256(canonical_content), 'hex')), CONSTRAINT ck_evidence_shape CHECK
(COALESCE(reference_payload->>'kind' IN ('log','video','photo','report','trace','other') AND
reference_payload->>'locator_type' IN ('artifact_id','https_uri') AND
length(reference_payload->>'locator') BETWEEN 1 AND 2000 AND
reference_payload->>'retention_status' = 'externally_managed', false)), FOREIGN
KEY(attempt_id) REFERENCES execution_attempts (id) )
"""
PAYLOAD_CHECK = """
COALESCE(request_payload->>'algorithm' IN ('qe-execution-input-v1', 'qe-execution-input-v2')
AND request_payload->>'run_id' = run_id::text AND request_payload->>'kind' = kind AND
request_payload->>'source_id' = source_id AND request_payload->'actor'->>'subject' =
actor_subject AND request_payload->'actor'->>'issuer' = actor_issuer, false)
"""
GUARD = """
CREATE FUNCTION qe_check_evidence_set() RETURNS trigger LANGUAGE plpgsql AS $$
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


def upgrade() -> None:
    op.execute(TABLE)
    op.drop_constraint("ck_event_payload", "run_events", type_="check")
    op.create_check_constraint("ck_event_payload", "run_events", PAYLOAD_CHECK)
    op.execute(GUARD)
    for table in ("run_events", "execution_attempts", "evidence_references"):
        op.execute(
            f"CREATE CONSTRAINT TRIGGER complete_evidence_set AFTER INSERT ON {table} "
            "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION qe_check_evidence_set()"
        )
    op.execute(
        "CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON evidence_references "
        "FOR EACH ROW EXECUTE FUNCTION qe_reject_history_change()"
    )
    op.execute(
        "CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON evidence_references "
        "FOR EACH STATEMENT EXECUTE FUNCTION qe_reject_history_change()"
    )


def downgrade() -> None:
    # Never erase evidence or rewrite v2 digests just to fit the older application schema.
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM run_events WHERE request_payload->>'algorithm' =
                   'qe-execution-input-v2') THEN
          RAISE EXCEPTION 'evidence history prevents downgrade; use a backup or forward fix';
        END IF;
        END $$""")
    for table in ("run_events", "execution_attempts", "evidence_references"):
        op.execute(f"DROP TRIGGER complete_evidence_set ON {table}")
    op.drop_table("evidence_references")
    op.execute("DROP FUNCTION qe_check_evidence_set()")
    op.drop_constraint("ck_event_payload", "run_events", type_="check")
    op.create_check_constraint(
        "ck_event_payload",
        "run_events",
        PAYLOAD_CHECK.replace(
            "IN ('qe-execution-input-v1', 'qe-execution-input-v2')", "= 'qe-execution-input-v1'"
        ),
    )
