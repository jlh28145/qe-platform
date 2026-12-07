"""Require complete case/target coverage for new completion events, without rewriting history."""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION qe_require_pair_completion() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.kind = 'completed' AND EXISTS (
                SELECT 1 FROM run_cases c
                LEFT JOIN run_targets t ON t.run_id = c.run_id
                WHERE c.run_id = NEW.run_id AND NOT EXISTS (
                    SELECT 1 FROM execution_attempts a
                    WHERE a.run_id = c.run_id AND a.run_case_id = c.id
                    AND a.run_target_id IS NOT DISTINCT FROM t.id
                )
            ) THEN
                RAISE EXCEPTION 'cannot complete unrecorded case/target pairs'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NULL;
        END; $$
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER complete_case_target_pairs AFTER INSERT ON run_events
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
        EXECUTE FUNCTION qe_require_pair_completion()
    """)


def downgrade() -> None:
    # Removing this enforcement loses no records, but must not reopen a weaker
    # completion contract after a deployment has accepted pair-complete closures.
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM run_events WHERE kind = 'completed')
        THEN RAISE EXCEPTION 'completion history prevents downgrade; use a forward fix';
        END IF; END $$""")
    op.execute("DROP TRIGGER complete_case_target_pairs ON run_events")
    op.execute("DROP FUNCTION qe_require_pair_completion()")
