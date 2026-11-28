"""Immutable, self-contained Git plan publication and retry receipts."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLE_DDL = [
    """
CREATE TABLE plan_versions (
    id UUID NOT NULL,
    project_id UUID NOT NULL,
    plan_id VARCHAR(80) NOT NULL,
    version_number INTEGER NOT NULL,
    published_label VARCHAR(120) NOT NULL,
    source_id VARCHAR(80) NOT NULL,
    definitions_path VARCHAR NOT NULL,
    source_commit VARCHAR(64) NOT NULL,
    algorithm VARCHAR(40) NOT NULL,
    input_digest VARCHAR(71) NOT NULL,
    canonical_digest VARCHAR(71) NOT NULL,
    canonical_content BYTEA NOT NULL,
    snapshot_payload JSONB NOT NULL,
    publisher_subject VARCHAR NOT NULL,
    publisher_issuer VARCHAR NOT NULL,
    published_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_plan_version_number UNIQUE (project_id, plan_id, version_number),
    CONSTRAINT uq_plan_publication_input UNIQUE (project_id, plan_id, input_digest),
    CONSTRAINT uq_plan_project_id UNIQUE (project_id, id),
    CONSTRAINT ck_plan_frozen_label CHECK (published_label = plan_id || ' v' ||
        version_number::text),
    CONSTRAINT ck_plan_positive_version CHECK (version_number > 0),
    CONSTRAINT ck_plan_commit CHECK (source_commit ~ '^([0-9a-f]{40}|[0-9a-f]{64})$'),
    CONSTRAINT ck_plan_algorithm CHECK (algorithm = 'qe-snapshot-v1'),
    CONSTRAINT ck_plan_input_digest CHECK (input_digest ~ '^sha256:[0-9a-f]{64}$'),
    CONSTRAINT ck_plan_content_digest CHECK (canonical_digest = 'sha256:' ||
        encode(sha256(canonical_content), 'hex')),
    CONSTRAINT ck_plan_payload_bytes CHECK (convert_from(canonical_content, 'UTF8')::jsonb =
        snapshot_payload),
    CONSTRAINT ck_plan_snapshot_shape CHECK (COALESCE(snapshot_payload->>'algorithm' = algorithm
        AND snapshot_payload->'plan'->>'id' = plan_id AND
        jsonb_array_length(snapshot_payload->'items') > 0, false)),
    CONSTRAINT ck_plan_publisher CHECK (length(trim(publisher_subject)) > 0 AND
        length(trim(publisher_issuer)) > 0),
    FOREIGN KEY(project_id) REFERENCES projects (id)
)
    """,
    """
CREATE TABLE plan_items (
    plan_version_id UUID NOT NULL,
    case_id VARCHAR(80) NOT NULL,
    revision_digest VARCHAR(71) NOT NULL,
    case_content JSONB NOT NULL,
    case_canonical_content BYTEA NOT NULL,
    PRIMARY KEY (plan_version_id, case_id),
    CONSTRAINT ck_plan_item_case_id CHECK (COALESCE(case_content->>'id' = case_id, false)),
    CONSTRAINT ck_item_content_digest CHECK (revision_digest = 'sha256:' ||
        encode(sha256(case_canonical_content), 'hex')),
    CONSTRAINT ck_item_payload_bytes CHECK (convert_from(case_canonical_content, 'UTF8')::jsonb
        = case_content),
    CONSTRAINT ck_plan_item_digest CHECK (revision_digest ~ '^sha256:[0-9a-f]{64}$'),
    FOREIGN KEY(plan_version_id) REFERENCES plan_versions (id)
)
    """,
    """
CREATE TABLE publication_receipts (
    project_id UUID NOT NULL,
    submission_id UUID NOT NULL,
    plan_version_id UUID NOT NULL,
    input_digest VARCHAR(71) NOT NULL,
    requester_subject VARCHAR NOT NULL,
    requester_issuer VARCHAR NOT NULL,
    recorded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (project_id, submission_id),
    FOREIGN KEY(project_id, plan_version_id) REFERENCES plan_versions (project_id, id),
    CONSTRAINT ck_receipt_digest CHECK (input_digest ~ '^sha256:[0-9a-f]{64}$')
)
    """,
]


IMMUTABILITY = """
CREATE FUNCTION qe_reject_history_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'published history is immutable' USING ERRCODE = '23514';
END;
$$
"""
AGGREGATE_CHECK = """
CREATE FUNCTION qe_check_plan_materialization() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    version_id uuid;
    expected jsonb;
    expected_ids jsonb;
    actual jsonb;
    actual_ids jsonb;
BEGIN
    IF TG_TABLE_NAME = 'plan_versions' THEN version_id := NEW.id;
    ELSE version_id := NEW.plan_version_id;
    END IF;
    SELECT snapshot_payload->'items', snapshot_payload->'plan'->'case_ids'
      INTO expected, expected_ids FROM plan_versions WHERE id = version_id;
    SELECT jsonb_agg(jsonb_build_object('case', case_content, 'revision_digest', revision_digest)
                     ORDER BY case_id COLLATE "C"),
           jsonb_agg(case_id ORDER BY case_id COLLATE "C")
      INTO actual, actual_ids FROM plan_items WHERE plan_version_id = version_id;
    IF expected IS NULL OR actual IS DISTINCT FROM expected
       OR actual_ids IS DISTINCT FROM expected_ids
    THEN RAISE EXCEPTION 'published plan materialization mismatch' USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$
"""
RECEIPT_CHECK = """
CREATE FUNCTION qe_check_publication_receipt() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM plan_versions WHERE id = NEW.plan_version_id
                   AND project_id = NEW.project_id AND input_digest = NEW.input_digest)
    THEN RAISE EXCEPTION 'publication receipt input mismatch' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$
"""


def upgrade() -> None:
    for statement in TABLE_DDL:
        op.execute(statement)
    op.execute(IMMUTABILITY)
    op.execute(AGGREGATE_CHECK)
    op.execute(RECEIPT_CHECK)
    for table in ("plan_versions", "plan_items", "publication_receipts"):
        op.execute(
            f"CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION qe_reject_history_change()"
        )
        op.execute(
            f"CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION qe_reject_history_change()"
        )
    for table in ("plan_versions", "plan_items"):
        op.execute(
            f"CREATE CONSTRAINT TRIGGER complete_plan AFTER INSERT ON {table} "
            "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW "
            "EXECUTE FUNCTION qe_check_plan_materialization()"
        )
    op.execute(
        "CREATE TRIGGER consistent_receipt BEFORE INSERT ON publication_receipts "
        "FOR EACH ROW EXECUTE FUNCTION qe_check_publication_receipt()"
    )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM plan_versions)
        OR EXISTS (SELECT 1 FROM plan_items)
        OR EXISTS (SELECT 1 FROM publication_receipts)
        THEN RAISE EXCEPTION 'publication history prevents downgrade; use a forward fix';
        END IF; END $$""")
    op.drop_table("publication_receipts")
    op.drop_table("plan_items")
    op.drop_table("plan_versions")
    op.execute("DROP FUNCTION qe_check_publication_receipt()")
    op.execute("DROP FUNCTION qe_check_plan_materialization()")
    op.execute("DROP FUNCTION qe_reject_history_change()")
