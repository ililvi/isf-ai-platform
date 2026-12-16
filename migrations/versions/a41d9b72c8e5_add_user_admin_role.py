"""Add database-backed administrator role to users.

Revision ID: a41d9b72c8e5
Revises: c7a2e91b4d30
"""

from alembic import op
import sqlalchemy as sa

revision = "a41d9b72c8e5"
down_revision = "c7a2e91b4d30"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "is_admin",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade():
    op.drop_column("users", "is_admin")
