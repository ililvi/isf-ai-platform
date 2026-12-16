"""Expand attachment MIME type storage for modern document formats.

Revision ID: 8f31a9c2d6e4
Revises: 4ed034fb7416
"""

from alembic import op
import sqlalchemy as sa


revision = "8f31a9c2d6e4"
down_revision = "4ed034fb7416"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "attachments",
        "file_type",
        existing_type=sa.String(length=50),
        type_=sa.String(length=255),
        existing_nullable=False,
    )


def downgrade():
    op.alter_column(
        "attachments",
        "file_type",
        existing_type=sa.String(length=255),
        type_=sa.String(length=50),
        existing_nullable=False,
    )
