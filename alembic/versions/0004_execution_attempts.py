"""Append-only execution attempts and run lifecycle events."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TABLE_DDL = [
    """
CREATE TABLE run_events (
    id UUID NOT NULL,
    run_id UUID NOT NULL,
    revision INTEGER NOT NULL,
    kind VARCHAR(16) NOT NULL,
    source_id VARCHAR(80) NOT NULL,
    submission_id UUID NOT NULL,
    actor_subject VARCHAR NOT NULL,
    actor_issuer VARCHAR NOT NULL,
    canonical_content BYTEA NOT NULL,
    request_payload JSONB NOT NULL,
    payload_digest VARCHAR(71) NOT NULL,
    recorded_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_run_event_revision UNIQUE (run_id, revision),
    CONSTRAINT uq_run_event_delivery UNIQUE (run_id, source_id, submission_id),
    CONSTRAINT uq_run_event_identity UNIQUE (id, run_id, revision),
    CONSTRAINT ck_event_revision CHECK (revision > 0),
    CONSTRAINT ck_event_request_shape CHECK
        (COALESCE(jsonb_typeof(request_payload->'request'->'expected_revision') = 'number',
        false)),
    CONSTRAINT ck_event_close_shape CHECK (kind = 'attempt' OR
        COALESCE(jsonb_typeof(request_payload->'request'->'reason') = 'string' AND
        length(request_payload->'request'->>'reason') <= 8000, false)),
    CONSTRAINT ck_event_attempt_shape CHECK (kind <> 'attempt' OR
        COALESCE(jsonb_typeof(request_payload->'request'->'run_case_id') = 'string' AND
        jsonb_typeof(request_payload->'request'->'outcome') = 'string' AND
        jsonb_typeof(request_payload->'request'->'observation') = 'string' AND
        jsonb_typeof(request_payload->'request'->'run_target_id') IN ('string', 'null') AND
        jsonb_typeof(request_payload->'request'->'client_recorded_at') IN ('string', 'null'),
        false)),
    CONSTRAINT ck_event_kind CHECK (kind IN ('attempt', 'completed', 'cancelled')),
    CONSTRAINT ck_event_source CHECK (source_id = 'manual'),
    CONSTRAINT ck_event_actor CHECK (length(trim(actor_subject)) > 0 AND
        length(trim(actor_issuer)) > 0),
    CONSTRAINT ck_event_digest CHECK (payload_digest = 'sha256:' ||
        encode(sha256(canonical_content), 'hex')),
    CONSTRAINT ck_event_bytes CHECK (convert_from(canonical_content, 'UTF8')::jsonb =
        request_payload),
    CONSTRAINT ck_event_payload CHECK (COALESCE(request_payload->>'algorithm' =
        'qe-execution-input-v1' AND request_payload->>'run_id' = run_id::text AND
        request_payload->>'kind' = kind AND request_payload->>'source_id' = source_id AND
        request_payload->'actor'->>'subject' = actor_subject AND
        request_payload->'actor'->>'issuer' = actor_issuer, false)),
    CONSTRAINT ck_cancel_reason CHECK (kind <> 'cancelled' OR
        COALESCE(request_payload->'request'->>'reason' ~ '[^[:space:]]', false)),
    FOREIGN KEY(run_id) REFERENCES test_runs (id)
)
    """,
    """
CREATE TABLE execution_attempts (
    id UUID NOT NULL,
    run_id UUID NOT NULL,
    revision INTEGER NOT NULL,
    run_case_id UUID NOT NULL,
    run_target_id UUID,
    outcome VARCHAR(12) NOT NULL,
    observation VARCHAR(8000) NOT NULL,
    client_recorded_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(id, run_id, revision) REFERENCES run_events (id, run_id, revision),
    FOREIGN KEY(run_id, run_case_id) REFERENCES run_cases (run_id, id),
    FOREIGN KEY(run_id, run_target_id) REFERENCES run_targets (run_id, id),
    CONSTRAINT ck_attempt_outcome CHECK (outcome IN ('passed', 'failed', 'blocked', 'skipped')),
    CONSTRAINT ck_attempt_observation_size CHECK (length(observation) <= 8000),
    CONSTRAINT ck_attempt_reason CHECK (outcome NOT IN ('failed', 'blocked') OR observation ~
        '[^[:space:]]')
)
    """,
]

INDEX_DDL = [
    """
CREATE UNIQUE INDEX uq_run_terminal_event ON run_events (run_id) WHERE kind IN ('completed',
        'cancelled')
    """,
    """
CREATE INDEX ix_attempt_latest ON execution_attempts (run_id, run_case_id, revision)
    """,
]

SEQUENCE_GUARD = """
CREATE FUNCTION qe_guard_run_event() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE current_revision integer;
BEGIN
    PERFORM 1 FROM test_runs WHERE id = NEW.run_id FOR UPDATE;
    IF EXISTS (SELECT 1 FROM run_events WHERE run_id = NEW.run_id
               AND kind IN ('completed', 'cancelled')) THEN
        RAISE EXCEPTION 'run is closed' USING ERRCODE = '23514';
    END IF;
    SELECT COALESCE(max(revision), 0) INTO current_revision
      FROM run_events WHERE run_id = NEW.run_id;
    IF NOT COALESCE(NEW.revision = current_revision + 1 AND
        (NEW.request_payload->'request'->>'expected_revision')::integer = current_revision, false)
    THEN RAISE EXCEPTION 'run revision is stale or nonsequential' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$
"""
EVENT_GUARD = """
CREATE FUNCTION qe_check_execution_event() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    event_id_value uuid;
    parent run_events%ROWTYPE;
    child execution_attempts%ROWTYPE;
    target_count_value integer;
BEGIN
    event_id_value := NEW.id;
    SELECT * INTO parent FROM run_events WHERE id = event_id_value;
    IF parent.kind = 'attempt' THEN
        SELECT * INTO child FROM execution_attempts WHERE id = event_id_value;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'attempt event lacks payload' USING ERRCODE = '23514';
        END IF;
        SELECT target_count INTO target_count_value FROM test_runs WHERE id = parent.run_id;
        IF target_count_value > 0 AND child.run_target_id IS NULL THEN
            RAISE EXCEPTION 'attempt requires explicit run target' USING ERRCODE = '23514';
        END IF;
        IF NOT COALESCE(
            parent.request_payload->'request'->>'run_case_id' = child.run_case_id::text AND
            parent.request_payload->'request'->>'outcome' = child.outcome AND
            parent.request_payload->'request'->>'observation' = child.observation, false)
           OR (parent.request_payload->'request'->>'run_target_id')
                IS DISTINCT FROM child.run_target_id::text
           OR (parent.request_payload->'request'->>'client_recorded_at')::timestamptz
                IS DISTINCT FROM child.client_recorded_at
        THEN RAISE EXCEPTION 'attempt payload mismatch' USING ERRCODE = '23514';
        END IF;
    ELSE
        IF EXISTS (SELECT 1 FROM execution_attempts WHERE id = event_id_value) THEN
            RAISE EXCEPTION 'lifecycle event cannot have attempt payload' USING ERRCODE = '23514';
        END IF;
        IF parent.kind = 'completed' AND EXISTS (
            SELECT 1 FROM run_cases c WHERE c.run_id = parent.run_id AND NOT EXISTS (
                SELECT 1 FROM execution_attempts a
                WHERE a.run_id = c.run_id AND a.run_case_id = c.id
            )
        ) THEN RAISE EXCEPTION 'cannot complete unrecorded cases' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NULL;
END;
$$
"""


def upgrade() -> None:
    for statement in TABLE_DDL + INDEX_DDL:
        op.execute(statement)
    op.execute(SEQUENCE_GUARD)
    op.execute(EVENT_GUARD)
    op.execute(
        "CREATE TRIGGER sequential_run_event BEFORE INSERT ON run_events "
        "FOR EACH ROW EXECUTE FUNCTION qe_guard_run_event()"
    )
    for table in ("run_events", "execution_attempts"):
        op.execute(
            f"CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION qe_reject_history_change()"
        )
        op.execute(
            f"CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION qe_reject_history_change()"
        )
        op.execute(
            f"CREATE CONSTRAINT TRIGGER complete_execution_event AFTER INSERT ON {table} "
            "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW "
            "EXECUTE FUNCTION qe_check_execution_event()"
        )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM run_events)
        OR EXISTS (SELECT 1 FROM execution_attempts)
        THEN RAISE EXCEPTION 'execution history prevents downgrade; use a forward fix';
        END IF; END $$""")
    op.drop_table("execution_attempts")
    op.drop_table("run_events")
    op.execute("DROP FUNCTION qe_check_execution_event()")
    op.execute("DROP FUNCTION qe_guard_run_event()")
