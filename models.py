
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import JSONB

from extensions import db


def utc_now():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    google_sub = db.Column(db.String(255), unique=True, nullable=True)
    # Administrator access is stored in the database; new users default to ordinary accounts.
    is_admin = db.Column(db.Boolean, nullable=False, default=False, server_default=text("false"))

    conversations = db.relationship(
        "Conversation",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    projects = db.relationship(
        "Project",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Project(db.Model):
    __tablename__ = "projects"
    __table_args__ = (
        db.UniqueConstraint("user_id", "name"),
        db.UniqueConstraint("id", "user_id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name = db.Column(db.String(100), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    user = db.relationship("User", back_populates="projects")
    conversations = db.relationship(
        "Conversation",
        back_populates="project",
        foreign_keys="Conversation.project_id",
    )


class Conversation(db.Model):
    __tablename__ = "conversations"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["project_id", "user_id"],
            ["projects.id", "projects.user_id"],
            name="conversations_project_owner_fkey",
        ),
        db.Index(
            "ix_conversations_user_updated",
            "user_id",
            "updated_at",
        ),
        db.Index("ix_conversations_project_id", "project_id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id = db.Column(db.BigInteger, nullable=True)
    title = db.Column(db.String(255), nullable=False, default="새 대화")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    user = db.relationship(
        "User",
        back_populates="conversations",
        foreign_keys=[user_id],
    )
    project = db.relationship(
        "Project",
        back_populates="conversations",
        foreign_keys=[project_id],
    )
    document = db.relationship(
        "ConversationDocument",
        back_populates="conversation",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    embeddings = db.relationship(
        "ConversationEmbedding",
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    attachments = db.relationship(
        "Attachment",
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ConversationDocument(db.Model):
    __tablename__ = "conversation_documents"

    conversation_id = db.Column(
        db.BigInteger,
        db.ForeignKey("conversations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    content = db.Column(JSONB, nullable=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    conversation = db.relationship("Conversation", back_populates="document")


class ConversationEmbedding(db.Model):
    __tablename__ = "conversation_embeddings"
    __table_args__ = (
        db.UniqueConstraint(
            "conversation_id",
            "chunk_no",
            "source_version",
            name="uq_conversation_embedding_chunk_version",
        ),
        db.Index(
            "ix_conversation_embeddings_conversation",
            "conversation_id",
        ),
        db.Index(
            "ix_conversation_embeddings_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    conversation_id = db.Column(
        db.BigInteger,
        db.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_no = db.Column(db.Integer, nullable=False)
    source_version = db.Column(db.Integer, nullable=False)
    chunk_text = db.Column(db.Text, nullable=False)
    embedding = db.Column(Vector(1536), nullable=False)
    embedding_model = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    conversation = db.relationship("Conversation", back_populates="embeddings")


class Attachment(db.Model):
    __tablename__ = "attachments"
    __table_args__ = (
        db.Index("ix_attachments_conversation_id", "conversation_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.BigInteger,
        db.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    message_id = db.Column(db.String(100), nullable=True)
    original_name = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    file_type = db.Column(db.String(255), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    conversation = db.relationship("Conversation", back_populates="attachments")
