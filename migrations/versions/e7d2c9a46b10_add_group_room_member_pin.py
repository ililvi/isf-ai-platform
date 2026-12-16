"""Store per-user group room pin preferences.

Revision ID: e7d2c9a46b10
Revises: c71a6d2f9e40
"""
from alembic import op
import sqlalchemy as sa


revision = "e7d2c9a46b10"
down_revision = "c71a6d2f9e40"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "group_members",
        sa.Column(
            "is_pinned",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade():
    op.drop_column("group_members", "is_pinned")
