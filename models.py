
from datetime import datetime
from extensions import db


# ==========================================================
# 사용자
# ==========================================================
class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)

    # 이메일 로그인 사용자: 암호화된 비밀번호 저장
    # Google 전용 사용자: NULL 허용
    password = db.Column(db.String(255), nullable=True)

    # Google 계정 고유 식별자
    google_sub = db.Column(
        db.String(255),
        unique=True,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


# ==========================================================
# 채팅방
# ==========================================================
class ChatThread(db.Model):
    __tablename__ = 'chat_threads'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False
    )

    title = db.Column(
        db.String(255),
        default="새 대화"
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    messages = db.relationship(
        'ChatMessage',
        backref='thread',
        lazy=True,
        cascade="all, delete-orphan"
    )


# ==========================================================
# 채팅 메시지
# ==========================================================
class ChatMessage(db.Model):
    __tablename__ = 'chat_messages'

    id = db.Column(db.Integer, primary_key=True)
    thread_id = db.Column(
        db.Integer,
        db.ForeignKey('chat_threads.id'),
        nullable=False
    )

    role = db.Column(
        db.String(20),
        nullable=False
    )

    content = db.Column(
        db.Text,
        nullable=False
    )

    provider = db.Column(
        db.String(30),
        nullable=True
    )

    model = db.Column(
        db.String(100),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )
