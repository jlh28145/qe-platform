"""Frozen run baselines, target registry and project-consistent membership."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLE_DDL = [
    """
CREATE TABLE environment_snapshots (
    id UUID NOT NULL,
    project_id UUID NOT NULL,
    profile_id VARCHAR(80) NOT NULL,
    profile_version INTEGER NOT NULL,
    source_id VARCHAR(80) NOT NULL,
    source_commit VARCHAR(64) NOT NULL,
    definitions_path VARCHAR NOT NULL,
    profile_content BYTEA NOT NULL,
    canonical_content BYTEA NOT NULL,
    canonical_digest VARCHAR(71) NOT NULL,
    snapshot_payload JSONB NOT NULL,
    captured_subject VARCHAR NOT NULL,
    captured_issuer VARCHAR NOT NULL,
    captured_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_environment_project_id UNIQUE (project_id, id),
    CONSTRAINT ck_context_profile_version CHECK (profile_version > 0),
    CONSTRAINT ck_context_digest CHECK (canonical_digest = 'sha256:' ||
        encode(sha256(canonical_content), 'hex')),
    CONSTRAINT ck_context_bytes CHECK (convert_from(canonical_content, 'UTF8')::jsonb =
        snapshot_payload),
    CONSTRAINT ck_context_profile_bytes CHECK (convert_from(profile_content, 'UTF8')::jsonb =
        snapshot_payload->'profile'),
    CONSTRAINT ck_context_profile_digest CHECK (COALESCE(snapshot_payload->>'profile_digest' =
        'sha256:' || encode(sha256(profile_content), 'hex'), false)),
    CONSTRAINT ck_context_shape CHECK (COALESCE(snapshot_payload->>'algorithm' = 'qe-context-v1'
        AND snapshot_payload->'profile'->>'id' = profile_id AND
        (snapshot_payload->'profile'->>'version')::integer = profile_version AND
        snapshot_payload->'profile'->>'kind' = 'environment_profile' AND
        snapshot_payload->'source'->>'id' = source_id AND snapshot_payload->'source'->>'commit'
        = source_commit AND snapshot_payload->'source'->>'definitions_path' = definitions_path
        AND snapshot_payload->>'capture_source' = 'operator-entry', false)),
    CONSTRAINT ck_context_actor CHECK (length(trim(captured_subject)) > 0 AND
        length(trim(captured_issuer)) > 0),
    FOREIGN KEY(project_id) REFERENCES projects (id)
)
    """,
    """
CREATE TABLE test_targets (
    id UUID NOT NULL,
    project_id UUID NOT NULL,
    asset_id VARCHAR(80) NOT NULL,
    label VARCHAR(200) NOT NULL,
    target_type VARCHAR(80) NOT NULL,
    registered_subject VARCHAR NOT NULL,
    registered_issuer VARCHAR NOT NULL,
    registered_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_target_asset UNIQUE (project_id, asset_id),
    CONSTRAINT uq_target_project_id UNIQUE (project_id, id),
    CONSTRAINT ck_target_asset CHECK (asset_id ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$'),
    CONSTRAINT ck_target_label CHECK (length(trim(label)) > 0),
    CONSTRAINT ck_target_actor CHECK (length(trim(registered_subject)) > 0 AND
        length(trim(registered_issuer)) > 0),
    FOREIGN KEY(project_id) REFERENCES projects (id)
)
    """,
    """
CREATE TABLE target_snapshots (
    target_id UUID NOT NULL,
    id UUID NOT NULL,
    project_id UUID NOT NULL,
    profile_id VARCHAR(80) NOT NULL,
    profile_version INTEGER NOT NULL,
    source_id VARCHAR(80) NOT NULL,
    source_commit VARCHAR(64) NOT NULL,
    definitions_path VARCHAR NOT NULL,
    profile_content BYTEA NOT NULL,
    canonical_content BYTEA NOT NULL,
    canonical_digest VARCHAR(71) NOT NULL,
    snapshot_payload JSONB NOT NULL,
    captured_subject VARCHAR NOT NULL,
    captured_issuer VARCHAR NOT NULL,
    captured_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id, target_id) REFERENCES test_targets (project_id, id),
    CONSTRAINT uq_target_snapshot_identity UNIQUE (project_id, target_id, id),
    CONSTRAINT ck_target_snapshot_identity CHECK (COALESCE(snapshot_payload->'target'->>'id' =
        target_id::text, false)),
    CONSTRAINT ck_context_profile_version CHECK (profile_version > 0),
    CONSTRAINT ck_context_digest CHECK (canonical_digest = 'sha256:' ||
        encode(sha256(canonical_content), 'hex')),
    CONSTRAINT ck_context_bytes CHECK (convert_from(canonical_content, 'UTF8')::jsonb =
        snapshot_payload),
    CONSTRAINT ck_context_profile_bytes CHECK (convert_from(profile_content, 'UTF8')::jsonb =
        snapshot_payload->'profile'),
    CONSTRAINT ck_context_profile_digest CHECK (COALESCE(snapshot_payload->>'profile_digest' =
        'sha256:' || encode(sha256(profile_content), 'hex'), false)),
    CONSTRAINT ck_context_shape CHECK (COALESCE(snapshot_payload->>'algorithm' = 'qe-context-v1'
        AND snapshot_payload->'profile'->>'id' = profile_id AND
        (snapshot_payload->'profile'->>'version')::integer = profile_version AND
        snapshot_payload->'profile'->>'kind' = 'target_profile' AND
        snapshot_payload->'source'->>'id' = source_id AND snapshot_payload->'source'->>'commit'
        = source_commit AND snapshot_payload->'source'->>'definitions_path' = definitions_path
        AND snapshot_payload->>'capture_source' = 'operator-entry', false)),
    CONSTRAINT ck_context_actor CHECK (length(trim(captured_subject)) > 0 AND
        length(trim(captured_issuer)) > 0),
    FOREIGN KEY(project_id) REFERENCES projects (id)
)
    """,
    """
CREATE TABLE test_runs (
    id UUID NOT NULL,
    project_id UUID NOT NULL,
    plan_version_id UUID NOT NULL,
    environment_snapshot_id UUID NOT NULL,
    submission_id UUID NOT NULL,
    input_digest VARCHAR(71) NOT NULL,
    target_count INTEGER NOT NULL,
    created_subject VARCHAR NOT NULL,
    created_issuer VARCHAR NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_run_submission UNIQUE (project_id, submission_id),
    CONSTRAINT uq_run_project UNIQUE (id, project_id),
    CONSTRAINT uq_run_plan UNIQUE (id, plan_version_id),
    CONSTRAINT uq_run_environment UNIQUE (environment_snapshot_id),
    FOREIGN KEY(project_id, plan_version_id) REFERENCES plan_versions (project_id, id),
    FOREIGN KEY(project_id, environment_snapshot_id) REFERENCES environment_snapshots
        (project_id, id),
    CONSTRAINT ck_run_target_count CHECK (target_count BETWEEN 0 AND 20),
    CONSTRAINT ck_run_input_digest CHECK (input_digest ~ '^sha256:[0-9a-f]{64}$'),
    CONSTRAINT ck_run_actor CHECK (length(trim(created_subject)) > 0 AND
        length(trim(created_issuer)) > 0)
)
    """,
    """
CREATE TABLE run_cases (
    id UUID NOT NULL,
    run_id UUID NOT NULL,
    plan_version_id UUID NOT NULL,
    case_id VARCHAR(80) NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(run_id, plan_version_id) REFERENCES test_runs (id, plan_version_id),
    FOREIGN KEY(plan_version_id, case_id) REFERENCES plan_items (plan_version_id, case_id),
    CONSTRAINT uq_run_case UNIQUE (run_id, case_id),
    CONSTRAINT uq_run_case_membership UNIQUE (run_id, id)
)
    """,
    """
CREATE TABLE run_targets (
    id UUID NOT NULL,
    run_id UUID NOT NULL,
    project_id UUID NOT NULL,
    target_id UUID NOT NULL,
    target_snapshot_id UUID NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(run_id, project_id) REFERENCES test_runs (id, project_id),
    FOREIGN KEY(project_id, target_id, target_snapshot_id) REFERENCES target_snapshots
        (project_id, target_id, id),
    CONSTRAINT uq_run_target UNIQUE (run_id, target_id),
    CONSTRAINT uq_run_target_snapshot UNIQUE (target_snapshot_id),
    CONSTRAINT uq_run_target_membership UNIQUE (run_id, id)
)
    """,
]

RUN_CHECK = """
CREATE FUNCTION qe_check_run_baseline() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    run_id_value uuid;
    run_record record;
    expected_cases integer;
    actual_cases integer;
    actual_targets integer;
BEGIN
    IF TG_TABLE_NAME = 'test_runs' THEN run_id_value := NEW.id;
    ELSE run_id_value := NEW.run_id;
    END IF;
    SELECT r.*, p.source_id, p.source_commit, p.definitions_path
      INTO run_record FROM test_runs r JOIN plan_versions p ON p.id = r.plan_version_id
      WHERE r.id = run_id_value;
    SELECT count(*) INTO expected_cases FROM plan_items
      WHERE plan_version_id = run_record.plan_version_id;
    SELECT count(*) INTO actual_cases FROM run_cases WHERE run_id = run_id_value;
    SELECT count(*) INTO actual_targets FROM run_targets WHERE run_id = run_id_value;
    IF expected_cases <> actual_cases OR run_record.target_count <> actual_targets THEN
        RAISE EXCEPTION 'run membership incomplete' USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM environment_snapshots e WHERE e.id = run_record.environment_snapshot_id
        AND e.project_id = run_record.project_id AND e.source_id = run_record.source_id
        AND e.source_commit = run_record.source_commit
        AND e.definitions_path = run_record.definitions_path
        AND e.captured_subject = run_record.created_subject
        AND e.captured_issuer = run_record.created_issuer
    )
        OR EXISTS (
        SELECT 1 FROM run_targets rt JOIN target_snapshots s ON s.id = rt.target_snapshot_id
        WHERE rt.run_id = run_id_value AND
        (s.source_id <> run_record.source_id OR s.source_commit <> run_record.source_commit
         OR s.definitions_path <> run_record.definitions_path
         OR s.captured_subject <> run_record.created_subject
         OR s.captured_issuer <> run_record.created_issuer)
    ) THEN RAISE EXCEPTION 'run context provenance mismatch' USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$
"""
CONTEXT_CHECK = """
CREATE FUNCTION qe_check_context_attachment() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME = 'environment_snapshots' THEN
        IF NOT EXISTS (SELECT 1 FROM test_runs WHERE environment_snapshot_id = NEW.id) THEN
            RAISE EXCEPTION 'environment snapshot is unattached' USING ERRCODE = '23514';
        END IF;
    ELSE
        IF NOT EXISTS (SELECT 1 FROM run_targets WHERE target_snapshot_id = NEW.id) THEN
            RAISE EXCEPTION 'target snapshot is unattached' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NULL;
END;
$$
"""
TARGET_CHECK = """
CREATE FUNCTION qe_protect_target_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (to_jsonb(NEW) - 'label') IS DISTINCT FROM (to_jsonb(OLD) - 'label') THEN
        RAISE EXCEPTION 'target identity is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$
"""


PROFILE_CHECK = """
CREATE FUNCTION qe_protect_profile_version() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE frozen bytea;
BEGIN
    PERFORM 1 FROM projects WHERE id = NEW.project_id FOR UPDATE;
    IF TG_TABLE_NAME = 'environment_snapshots' THEN
        SELECT profile_content INTO frozen FROM environment_snapshots
         WHERE project_id = NEW.project_id AND profile_id = NEW.profile_id
         AND profile_version = NEW.profile_version LIMIT 1;
    ELSE
        SELECT profile_content INTO frozen FROM target_snapshots
         WHERE project_id = NEW.project_id AND profile_id = NEW.profile_id
         AND profile_version = NEW.profile_version LIMIT 1;
    END IF;
    IF frozen IS NOT NULL AND frozen IS DISTINCT FROM NEW.profile_content THEN
        RAISE EXCEPTION 'captured profile version is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$
"""


def upgrade() -> None:
    for statement in TABLE_DDL:
        op.execute(statement)
    op.execute(RUN_CHECK)
    op.execute(CONTEXT_CHECK)
    op.execute(TARGET_CHECK)
    op.execute(PROFILE_CHECK)
    for table in (
        "environment_snapshots",
        "target_snapshots",
        "test_runs",
        "run_cases",
        "run_targets",
    ):
        op.execute(
            f"CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION qe_reject_history_change()"
        )
        op.execute(
            f"CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION qe_reject_history_change()"
        )
    for table in ("test_runs", "run_cases", "run_targets"):
        op.execute(
            f"CREATE CONSTRAINT TRIGGER complete_run AFTER INSERT ON {table} "
            "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW "
            "EXECUTE FUNCTION qe_check_run_baseline()"
        )
    for table in ("environment_snapshots", "target_snapshots"):
        op.execute(
            f"CREATE TRIGGER stable_profile_version BEFORE INSERT ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION qe_protect_profile_version()"
        )
        op.create_index(
            f"ix_{table}_profile", table, ["project_id", "profile_id", "profile_version"]
        )
        op.execute(
            f"CREATE CONSTRAINT TRIGGER attached_context AFTER INSERT ON {table} "
            "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW "
            "EXECUTE FUNCTION qe_check_context_attachment()"
        )
    op.execute(
        "CREATE TRIGGER stable_target_identity BEFORE UPDATE ON test_targets "
        "FOR EACH ROW EXECUTE FUNCTION qe_protect_target_identity()"
    )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM test_runs)
        OR EXISTS (SELECT 1 FROM run_cases)
        OR EXISTS (SELECT 1 FROM run_targets)
        OR EXISTS (SELECT 1 FROM environment_snapshots)
        OR EXISTS (SELECT 1 FROM target_snapshots)
        OR EXISTS (SELECT 1 FROM test_targets)
        THEN RAISE EXCEPTION 'run/context history prevents downgrade; use a forward fix';
        END IF; END $$""")
    for table in (
        "run_cases",
        "run_targets",
        "test_runs",
        "target_snapshots",
        "environment_snapshots",
        "test_targets",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION qe_protect_target_identity()")
    op.execute("DROP FUNCTION qe_protect_profile_version()")
    op.execute("DROP FUNCTION qe_check_context_attachment()")
    op.execute("DROP FUNCTION qe_check_run_baseline()")
