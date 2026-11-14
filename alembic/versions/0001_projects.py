"""Foundation project identity; no M1 history tables."""

from uuid import UUID

import sqlalchemy as sa

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    projects = op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("slug ~ '^[a-z0-9][a-z0-9-]{0,79}$'", name="ck_projects_slug"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_projects_name"),
    )
    op.bulk_insert(
        projects,
        [
            {
                "id": UUID("00000000-0000-4000-8000-000000000001"),
                "slug": "lumen-demo",
                "name": "Fictional Lumen Lab",
            }
        ],
    )


def downgrade() -> None:
    op.drop_table("projects")
