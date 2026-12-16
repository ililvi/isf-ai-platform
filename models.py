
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


class GroupRoom(db.Model):
    __tablename__ = "group_rooms"
    __table_args__ = (
        db.Index("ix_group_rooms_updated_at", "updated_at"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    name = db.Column(db.String(100), nullable=False, default="그룹 대화")
    created_by = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class GroupMember(db.Model):
    __tablename__ = "group_members"
    __table_args__ = (
        db.UniqueConstraint("room_id", "user_id", name="uq_group_member_room_user"),
        db.Index("ix_group_members_user_id", "user_id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    room_id = db.Column(
        db.BigInteger, db.ForeignKey("group_rooms.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    joined_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    is_pinned = db.Column(
        db.Boolean, nullable=False, default=False, server_default=text("false")
    )


class GroupInvite(db.Model):
    __tablename__ = "group_invites"
    __table_args__ = (
        db.Index("ix_group_invites_room_id", "room_id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    room_id = db.Column(
        db.BigInteger, db.ForeignKey("group_rooms.id", ondelete="CASCADE"), nullable=False
    )
    created_by = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=True)


class GroupMessage(db.Model):
    __tablename__ = "group_messages"
    __table_args__ = (
        db.Index("ix_group_messages_room_id_id", "room_id", "id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    room_id = db.Column(
        db.BigInteger, db.ForeignKey("group_rooms.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sender_name = db.Column(db.String(50), nullable=False)
    sender_type = db.Column(db.String(10), nullable=False, default="user")
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class GroupAttachment(db.Model):
    """Private file metadata for a group message; file bytes live on disk."""
    __tablename__ = "group_attachments"
    __table_args__ = (
        db.Index("ix_group_attachments_room_id", "room_id", "id"),
        db.Index("ix_group_attachments_message_id", "message_id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    room_id = db.Column(
        db.BigInteger, db.ForeignKey("group_rooms.id", ondelete="CASCADE"), nullable=False
    )
    message_id = db.Column(
        db.BigInteger, db.ForeignKey("group_messages.id", ondelete="CASCADE"), nullable=True
    )
    uploaded_by = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    original_name = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=False, unique=True)
    file_type = db.Column(db.String(255), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class GroupMessageEmbedding(db.Model):
    """Group-scoped semantic index. It never contains uploaded binary data."""
    __tablename__ = "group_message_embeddings"
    __table_args__ = (
        db.UniqueConstraint("message_id", "chunk_no", name="uq_group_embedding_message_chunk"),
        db.Index("ix_group_embeddings_room_id", "room_id"),
        db.Index(
            "ix_group_embeddings_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    room_id = db.Column(
        db.BigInteger, db.ForeignKey("group_rooms.id", ondelete="CASCADE"), nullable=False
    )
    message_id = db.Column(
        db.BigInteger, db.ForeignKey("group_messages.id", ondelete="CASCADE"), nullable=False
    )
    chunk_no = db.Column(db.Integer, nullable=False)
    chunk_text = db.Column(db.Text, nullable=False)
    embedding = db.Column(Vector(1536), nullable=False)
    embedding_model = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class GroupAIJob(db.Model):
    __tablename__ = "group_ai_jobs"
    __table_args__ = (
        db.Index(
            "uq_group_ai_jobs_room_active",
            "room_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        db.Index("ix_group_ai_jobs_status_created", "status", "created_at"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    room_id = db.Column(
        db.BigInteger, db.ForeignKey("group_rooms.id", ondelete="CASCADE"), nullable=False
    )
    requested_by = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    provider = db.Column(db.String(20), nullable=False)
    prompt = db.Column(db.Text, nullable=False)
    history = db.Column(JSONB, nullable=False, default=list)
    status = db.Column(db.String(20), nullable=False, default="queued")
    error_message = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    finished_at = db.Column(db.DateTime(timezone=True), nullable=True)
