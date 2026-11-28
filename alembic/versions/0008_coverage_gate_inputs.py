"""Support immutable coverage-aware gate inputs; retain legacy receipt semantics."""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

OLD_IDENTITY = """
COALESCE(evaluation_payload->>'algorithm' = 'qe-gate-evaluation-v1' AND
evaluation_payload->>'evaluation_id' = id::text AND evaluation_payload->>'run_id' = run_id::text
AND evaluation_payload->>'outcome' = outcome AND evaluation_payload->>'input_digest' =
input_digest AND evaluation_payload->'report'->>'input_digest' = input_digest AND
evaluation_payload->'report'->'run'->>'run_id' = run_id::text AND
(evaluation_payload->'report'->'run'->>'revision')::integer = run_revision AND
(evaluation_payload->>'sequence')::integer = sequence AND evaluation_payload->>'submission_id' =
submission_id::text AND (evaluation_payload->>'evaluated_at')::timestamptz = evaluated_at,false)
"""
OLD_INPUT = """
convert_from(input_content,'UTF8')::jsonb = (evaluation_payload->'report') - 'input_digest'
"""
NEW_IDENTITY = """
COALESCE(evaluation_payload->>'algorithm' IN ('qe-gate-evaluation-v1','qe-gate-evaluation-v2')
AND evaluation_payload->>'evaluation_id' = id::text AND evaluation_payload->>'run_id' =
run_id::text AND evaluation_payload->>'outcome' = outcome AND
evaluation_payload->>'input_digest' = input_digest AND (CASE WHEN
evaluation_payload->>'algorithm' = 'qe-gate-evaluation-v1' THEN
evaluation_payload->'report'->>'input_digest' = input_digest ELSE
evaluation_payload->>'report_digest' = evaluation_payload->'report'->>'input_digest' AND
evaluation_payload->>'coverage_digest' = evaluation_payload->'coverage'->>'input_digest' AND
evaluation_payload->'coverage'->'run' = evaluation_payload->'report'->'run' END) AND
evaluation_payload->'report'->'run'->>'run_id' = run_id::text AND
(evaluation_payload->'report'->'run'->>'revision')::integer = run_revision AND
(evaluation_payload->>'sequence')::integer = sequence AND evaluation_payload->>'submission_id' =
submission_id::text AND (evaluation_payload->>'evaluated_at')::timestamptz = evaluated_at,false)
"""
NEW_INPUT = """
COALESCE(convert_from(input_content,'UTF8')::jsonb = CASE WHEN evaluation_payload->>'algorithm'
= 'qe-gate-evaluation-v1' THEN (evaluation_payload->'report') - 'input_digest' ELSE
jsonb_build_object('report', evaluation_payload->'report', 'coverage',
evaluation_payload->'coverage') END, false)
"""


def replace_constraints(identity: str, inputs: str) -> None:
    op.drop_constraint("ck_gate_identity", "gate_evaluations", type_="check")
    op.drop_constraint("ck_gate_input_bytes", "gate_evaluations", type_="check")
    op.create_check_constraint("ck_gate_identity", "gate_evaluations", identity)
    op.create_check_constraint("ck_gate_input_bytes", "gate_evaluations", inputs)


def upgrade() -> None:
    replace_constraints(NEW_IDENTITY, NEW_INPUT)


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM gate_evaluations
        WHERE evaluation_payload->>'algorithm' = 'qe-gate-evaluation-v2') THEN
        RAISE EXCEPTION 'coverage gate history prevents downgrade; use a forward fix';
        END IF; END $$""")
    replace_constraints(OLD_IDENTITY, OLD_INPUT)
