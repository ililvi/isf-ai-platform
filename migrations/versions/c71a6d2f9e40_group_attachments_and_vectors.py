"""Add private group attachments and room-scoped vector search.

Revision ID: c71a6d2f9e40
Revises: b91f0d7c3a62
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


revision = "c71a6d2f9e40"
down_revision = "b91f0d7c3a62"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "group_attachments",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("room_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=True),
        sa.Column("uploaded_by", sa.Integer(), nullable=True),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("file_type", sa.String(length=255), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["room_id"], ["group_rooms.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["message_id"], ["group_messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_path"),
    )
    op.create_index("ix_group_attachments_room_id", "group_attachments", ["room_id", "id"])
    op.create_index("ix_group_attachments_message_id", "group_attachments", ["message_id"])

    op.create_table(
        "group_message_embeddings",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("room_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("chunk_no", sa.Integer(), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1536), nullable=False),
        sa.Column("embedding_model", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["room_id"], ["group_rooms.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["message_id"], ["group_messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id", "chunk_no", name="uq_group_embedding_message_chunk"),
    )
    op.create_index("ix_group_embeddings_room_id", "group_message_embeddings", ["room_id"])
    op.create_index(
        "ix_group_embeddings_hnsw",
        "group_message_embeddings",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade():
    op.drop_index("ix_group_embeddings_hnsw", table_name="group_message_embeddings")
    op.drop_index("ix_group_embeddings_room_id", table_name="group_message_embeddings")
    op.drop_table("group_message_embeddings")
    op.drop_index("ix_group_attachments_message_id", table_name="group_attachments")
    op.drop_index("ix_group_attachments_room_id", table_name="group_attachments")
    op.drop_table("group_attachments")
