from alembic import op
import sqlalchemy as sa

revision = "c7a2e91b4d30"
down_revision = "8f31a9c2d6e4"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id BIGSERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL
                REFERENCES users(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (user_id, name),
            UNIQUE (id, user_id)
        )
    """)

    op.execute("""
        ALTER TABLE conversations
        ADD COLUMN IF NOT EXISTS project_id BIGINT
    """)

    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'conversations_project_owner_fkey'
                AND conrelid = 'conversations'::regclass
            ) THEN
                ALTER TABLE conversations
                ADD CONSTRAINT conversations_project_owner_fkey
                FOREIGN KEY (project_id, user_id)
                REFERENCES projects(id, user_id);
            END IF;
        END $$;
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_conversations_project_id
        ON conversations(project_id)
    """)


def downgrade():
    op.drop_index(
        "ix_conversations_project_id",
        table_name="conversations"
    )
    op.drop_constraint(
        "conversations_project_owner_fkey",
        "conversations",
        type_="foreignkey"
    )
    op.drop_column("conversations", "project_id")
    op.drop_table("projects")
