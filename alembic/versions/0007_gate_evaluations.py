"""Immutable versioned gate policies and historical evaluations."""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None
TABLES = [
    """
CREATE TABLE gate_policies ( policy_id VARCHAR(80) NOT NULL, version INTEGER NOT NULL,
policy_digest VARCHAR(71) NOT NULL, canonical_content BYTEA NOT NULL, policy_payload JSONB NOT
NULL, PRIMARY KEY (policy_id, version), CONSTRAINT uq_gate_policy_content UNIQUE (policy_id,
version, policy_digest), CONSTRAINT ck_gate_policy_version CHECK (version > 0), CONSTRAINT
ck_gate_policy_digest CHECK (policy_digest = 'sha256:' ||
encode(sha256(canonical_content),'hex')), CONSTRAINT ck_gate_policy_bytes CHECK
(convert_from(canonical_content,'UTF8')::jsonb = policy_payload), CONSTRAINT
ck_gate_policy_identity CHECK (COALESCE(policy_payload->>'policy_id' = policy_id AND
(policy_payload->>'version')::integer = version,false)) )
""",
    """
CREATE TABLE gate_evaluations ( id UUID NOT NULL, run_id UUID NOT NULL, sequence INTEGER NOT
NULL, run_revision INTEGER NOT NULL, submission_id UUID NOT NULL, request_digest VARCHAR(71)
NOT NULL, policy_id VARCHAR(80) NOT NULL, policy_version INTEGER NOT NULL, policy_digest
VARCHAR(71) NOT NULL, input_digest VARCHAR(71) NOT NULL, input_content BYTEA NOT NULL, outcome
VARCHAR(20) NOT NULL, evaluated_at TIMESTAMP WITH TIME ZONE NOT NULL, evaluation_payload JSONB
NOT NULL, canonical_content BYTEA NOT NULL, receipt_digest VARCHAR(71) NOT NULL, PRIMARY KEY
(id), FOREIGN KEY(policy_id, policy_version, policy_digest) REFERENCES gate_policies
(policy_id, version, policy_digest), CONSTRAINT uq_gate_delivery UNIQUE (run_id,
submission_id), CONSTRAINT uq_gate_sequence UNIQUE (run_id, sequence), CONSTRAINT
ck_gate_revision CHECK (sequence > 0 AND run_revision >= 0), CONSTRAINT ck_gate_outcome CHECK
(outcome IN ('pass','fail','needs_review')), CONSTRAINT ck_gate_input_digest CHECK
(input_digest = 'sha256:' || encode(sha256(input_content),'hex')), CONSTRAINT
ck_gate_input_bytes CHECK (convert_from(input_content,'UTF8')::jsonb =
(evaluation_payload->'report') - 'input_digest'), CONSTRAINT ck_gate_bytes CHECK
(convert_from(canonical_content,'UTF8')::jsonb = evaluation_payload), CONSTRAINT
ck_gate_digest CHECK (receipt_digest = 'sha256:' || encode(sha256(canonical_content),'hex')),
CONSTRAINT ck_gate_identity CHECK (COALESCE(evaluation_payload->>'algorithm' =
'qe-gate-evaluation-v1' AND evaluation_payload->>'evaluation_id' = id::text AND
evaluation_payload->>'run_id' = run_id::text AND evaluation_payload->>'outcome' = outcome AND
evaluation_payload->>'input_digest' = input_digest AND
evaluation_payload->'report'->>'input_digest' = input_digest AND
evaluation_payload->'report'->'run'->>'run_id' = run_id::text AND
(evaluation_payload->'report'->'run'->>'revision')::integer = run_revision AND
(evaluation_payload->>'sequence')::integer = sequence AND evaluation_payload->>'submission_id'
= submission_id::text AND (evaluation_payload->>'evaluated_at')::timestamptz =
evaluated_at,false)), FOREIGN KEY(run_id) REFERENCES test_runs (id) )
""",
]
GUARD = """
CREATE FUNCTION qe_check_gate_evaluation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE current_revision integer; current_sequence integer; policy gate_policies%ROWTYPE;
BEGIN
    PERFORM 1 FROM test_runs WHERE id = NEW.run_id FOR UPDATE;
    SELECT COALESCE(max(revision),0) INTO current_revision
        FROM run_events WHERE run_id = NEW.run_id;
    SELECT COALESCE(max(sequence),0) INTO current_sequence
        FROM gate_evaluations WHERE run_id = NEW.run_id;
    IF NEW.run_revision <> current_revision OR NEW.sequence <> current_sequence + 1 THEN
        RAISE EXCEPTION 'stale or nonsequential gate evaluation' USING ERRCODE = '23514';
    END IF;
    SELECT * INTO policy FROM gate_policies WHERE policy_id = NEW.policy_id
        AND version = NEW.policy_version;
    IF NOT FOUND OR policy.policy_digest IS DISTINCT FROM NEW.policy_digest OR
       policy.policy_payload IS DISTINCT FROM NEW.evaluation_payload->'policy' OR
       NEW.evaluation_payload->>'policy_digest' IS DISTINCT FROM policy.policy_digest OR
       (NEW.evaluation_payload->>'run_revision')::integer IS DISTINCT FROM NEW.run_revision
    THEN RAISE EXCEPTION 'gate policy snapshot mismatch' USING ERRCODE = '23514'; END IF;
    RETURN NEW;
END; $$
"""


def upgrade() -> None:
    for statement in TABLES:
        op.execute(statement)
    op.execute(GUARD)
    op.execute(
        "CREATE TRIGGER gate_snapshot_guard BEFORE INSERT ON gate_evaluations "
        "FOR EACH ROW EXECUTE FUNCTION qe_check_gate_evaluation()"
    )
    for table in ("gate_policies", "gate_evaluations"):
        op.execute(
            f"CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION qe_reject_history_change()"
        )
        op.execute(
            f"CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION qe_reject_history_change()"
        )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM gate_evaluations) THEN
        RAISE EXCEPTION 'gate history prevents downgrade; use a backup or forward fix';
        END IF; END $$""")
    op.drop_table("gate_evaluations")
    op.drop_table("gate_policies")
    op.execute("DROP FUNCTION qe_check_gate_evaluation()")
