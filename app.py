import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from openai import OpenAI
from sqlalchemy import URL, func, text

import anthropic
from google import genai


load_dotenv(override=True)


app = Flask(
    __name__,
    template_folder=".",
    static_folder="static"
)


# MySQL 연결 설정
database_url = URL.create(
    drivername="mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD") or None,
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    database=os.getenv("DB_NAME", "isf"),
    query={
        "charset": "utf8mb4"
    }
)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False


db = SQLAlchemy(app)
migrate = Migrate(app, db)


# 대화 테이블
class Conversation(db.Model):
    __tablename__ = "conversations"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    title = db.Column(
        db.String(255),
        nullable=False,
        default="새 대화"
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=func.now()
    )

    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    messages = db.relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.id"
    )


# 메시지 테이블
class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    conversation_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "conversations.id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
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
        nullable=False,
        server_default=func.now()
    )

    conversation = db.relationship(
        "Conversation",
        back_populates="messages"
    )


# API 클라이언트 초기화
openai_client = (
    OpenAI(
        api_key=os.getenv("OPENAI_API_KEY")
    )
    if os.getenv("OPENAI_API_KEY")
    else None
)

claude_client = (
    anthropic.Anthropic(
        api_key=os.getenv("ANTHROPIC_API_KEY")
    )
    if os.getenv("ANTHROPIC_API_KEY")
    else None
)

gemini_client = (
    genai.Client(
        api_key=os.getenv("GEMINI_API_KEY")
    )
    if os.getenv("GEMINI_API_KEY")
    else None
)


def format_datetime(value):
    if value is None:
        return None

    return value.isoformat()


def conversation_to_dict(conversation):
    return {
        "id": conversation.id,
        "title": conversation.title,
        "created_at": format_datetime(
            conversation.created_at
        ),
        "updated_at": format_datetime(
            conversation.updated_at
        )
    }


def message_to_dict(message):
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "role": message.role,
        "content": message.content,
        "provider": message.provider,
        "model": message.model,
        "created_at": format_datetime(
            message.created_at
        )
    }


def make_conversation_title(message):
    cleaned_message = " ".join(
        message.split()
    )

    maximum_length = 30

    if len(cleaned_message) <= maximum_length:
        return cleaned_message

    return (
        cleaned_message[:maximum_length]
        + "…"
    )


def normalize_provider(provider):
    provider = (
        provider or "gpt"
    ).lower()

    if "claude" in provider:
        return "claude"

    if "gemini" in provider:
        return "gemini"

    return "gpt"


def get_recent_messages(conversation_id):
    statement = (
        db.select(Message)
        .where(
            Message.conversation_id
            == conversation_id
        )
        .order_by(
            Message.id.desc()
        )
        .limit(20)
    )

    recent_messages = list(
        db.session.scalars(
            statement
        ).all()
    )

    recent_messages.reverse()

    return recent_messages


def make_context_prompt(
    previous_messages,
    current_message
):
    if not previous_messages:
        return current_message

    context_lines = [
        "다음은 같은 대화에서 진행된 이전 대화 기록입니다.",
        "이전 문맥을 참고하여 마지막 사용자 메시지에 답변하세요.",
        ""
    ]

    for previous_message in previous_messages:
        if previous_message.role == "user":
            speaker = "사용자"
        else:
            provider = (
                previous_message.provider
                or "ai"
            )

            speaker = f"AI({provider})"

        context_lines.append(
            f"{speaker}: {previous_message.content}"
        )

    context_lines.append("")
    context_lines.append(
        f"사용자: {current_message}"
    )

    return "\n".join(context_lines)


def generate_ai_answer(
    provider,
    prompt
):
    if provider == "claude":
        if (
            not os.getenv("ANTHROPIC_API_KEY")
            or not claude_client
        ):
            raise RuntimeError(
                "ANTHROPIC_API_KEY가 설정되지 않았습니다."
            )

        used_model = os.getenv(
            "CLAUDE_MODEL",
            "claude-3-5-sonnet-20241022"
        )

        response = (
            claude_client.messages.create(
                model=used_model,
                max_tokens=1024,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )
        )

        answer = response.content[0].text

        return answer, used_model

    if provider == "gemini":
        if (
            not os.getenv("GEMINI_API_KEY")
            or not gemini_client
        ):
            raise RuntimeError(
                "GEMINI_API_KEY가 설정되지 않았습니다."
            )

        used_model = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.5-flash-lite"
        )

        response = (
            gemini_client.models.generate_content(
                model=used_model,
                contents=prompt
            )
        )

        answer = response.text

        return answer, used_model

    if (
        not os.getenv("OPENAI_API_KEY")
        or not openai_client
    ):
        raise RuntimeError(
            "OPENAI_API_KEY가 설정되지 않았습니다."
        )

    used_model = os.getenv(
        "OPENAI_MODEL",
        "gpt-4o-mini"
    )

    response = (
        openai_client.chat.completions.create(
            model=used_model,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )
    )

    answer = (
        response
        .choices[0]
        .message
        .content
    )

    return answer, used_model


@app.route("/")
def index():
    return render_template(
        "index.html"
    )


# DB 연결 확인
@app.route("/api/db-check")
def db_check():
    try:
        db.session.execute(
            text("SELECT 1")
        )

        return jsonify({
            "connected": True,
            "database": os.getenv(
                "DB_NAME",
                "isf"
            ),
            "message": "MySQL 연결 성공"
        })

    except Exception as error:
        print(
            f"MySQL 연결 오류: {error}"
        )

        db.session.rollback()

        return jsonify({
            "connected": False,
            "message": "MySQL 연결 실패"
        }), 500


# 새 대화 생성
@app.route(
    "/api/conversations",
    methods=["POST"]
)
def create_conversation():
    data = (
        request.get_json(silent=True)
        or {}
    )

    title = (
        data.get("title")
        or "새 대화"
    ).strip()

    conversation = Conversation(
        title=title
    )

    try:
        db.session.add(
            conversation
        )

        db.session.commit()

        return jsonify(
            conversation_to_dict(
                conversation
            )
        ), 201

    except Exception as error:
        db.session.rollback()

        print(
            f"대화 생성 오류: {error}"
        )

        return jsonify({
            "error": "대화를 생성하지 못했습니다."
        }), 500


# 최근 대화 목록 조회
@app.route(
    "/api/conversations",
    methods=["GET"]
)
def get_conversations():
    statement = (
        db.select(Conversation)
        .order_by(
            Conversation.updated_at.desc(),
            Conversation.id.desc()
        )
    )

    conversations = (
        db.session.scalars(
            statement
        ).all()
    )

    return jsonify({
        "conversations": [
            conversation_to_dict(
                conversation
            )
            for conversation
            in conversations
        ]
    })


# 선택한 대화와 메시지 조회
@app.route(
    "/api/conversations/<int:conversation_id>/messages",
    methods=["GET"]
)
def get_conversation_messages(
    conversation_id
):
    conversation = db.session.get(
        Conversation,
        conversation_id
    )

    if not conversation:
        return jsonify({
            "error": "대화를 찾을 수 없습니다."
        }), 404

    statement = (
        db.select(Message)
        .where(
            Message.conversation_id
            == conversation_id
        )
        .order_by(
            Message.id.asc()
        )
    )

    conversation_messages = (
        db.session.scalars(
            statement
        ).all()
    )

    return jsonify({
        "conversation":
            conversation_to_dict(
                conversation
            ),
        "messages": [
            message_to_dict(message)
            for message
            in conversation_messages
        ]
    })


# 대화 제목 수정
@app.route(
    "/api/conversations/<int:conversation_id>",
    methods=["PATCH"]
)
def update_conversation(
    conversation_id
):
    conversation = db.session.get(
        Conversation,
        conversation_id
    )

    if not conversation:
        return jsonify({
            "error": "대화를 찾을 수 없습니다."
        }), 404

    data = (
        request.get_json(silent=True)
        or {}
    )

    title = (
        data.get("title")
        or ""
    ).strip()

    if not title:
        return jsonify({
            "error": "대화 제목을 입력해 주세요."
        }), 400

    try:
        conversation.title = title
        conversation.updated_at = func.now()

        db.session.commit()

        return jsonify(
            conversation_to_dict(
                conversation
            )
        )

    except Exception as error:
        db.session.rollback()

        print(
            f"대화 제목 수정 오류: {error}"
        )

        return jsonify({
            "error": "대화 제목을 수정하지 못했습니다."
        }), 500


# 대화 삭제
@app.route(
    "/api/conversations/<int:conversation_id>",
    methods=["DELETE"]
)
def delete_conversation(
    conversation_id
):
    conversation = db.session.get(
        Conversation,
        conversation_id
    )

    if not conversation:
        return jsonify({
            "error": "대화를 찾을 수 없습니다."
        }), 404

    try:
        db.session.delete(
            conversation
        )

        db.session.commit()

        return jsonify({
            "deleted": True,
            "conversation_id": conversation_id
        })

    except Exception as error:
        db.session.rollback()

        print(
            f"대화 삭제 오류: {error}"
        )

        return jsonify({
            "error": "대화를 삭제하지 못했습니다."
        }), 500


# AI 질문 처리 및 대화 저장
@app.route(
    "/api/chat",
    methods=["POST"]
)
def chat():
    data = (
        request.get_json(silent=True)
        or {}
    )

    message = (
        data.get("message")
        or ""
    ).strip()

    provider = normalize_provider(
        data.get(
            "provider",
            "gpt"
        )
    )

    conversation_id = data.get(
        "conversation_id"
    )

    if not message:
        return jsonify({
            "error": "메시지를 입력해 주세요."
        }), 400

    try:
        conversation = None

        if conversation_id:
            try:
                conversation_id = int(
                    conversation_id
                )

            except (
                TypeError,
                ValueError
            ):
                return jsonify({
                    "error": "잘못된 대화 번호입니다."
                }), 400

            conversation = db.session.get(
                Conversation,
                conversation_id
            )

            if not conversation:
                return jsonify({
                    "error": "대화를 찾을 수 없습니다."
                }), 404

        else:
            conversation = Conversation(
                title="새 대화"
            )

            db.session.add(
                conversation
            )

            db.session.flush()

        previous_messages = (
            get_recent_messages(
                conversation.id
            )
        )

        prompt = make_context_prompt(
            previous_messages,
            message
        )

        answer, used_model = (
            generate_ai_answer(
                provider,
                prompt
            )
        )

        if not answer:
            raise RuntimeError(
                "AI 응답 내용이 비어 있습니다."
            )

        user_message = Message(
            conversation_id=conversation.id,
            role="user",
            content=message,
            provider=None,
            model=None
        )

        assistant_message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            provider=provider,
            model=used_model
        )

        db.session.add_all([
            user_message,
            assistant_message
        ])

        if (
            not previous_messages
            and conversation.title
            == "새 대화"
        ):
            conversation.title = (
                make_conversation_title(
                    message
                )
            )

        conversation.updated_at = (
            func.now()
        )

        db.session.commit()

        return jsonify({
            "conversation_id":
                conversation.id,
            "conversation_title":
                conversation.title,
            "provider": provider,
            "model": used_model,
            "answer": answer
        })

    except Exception as error:
        db.session.rollback()

        error_text = str(error)

        print(
            f"API 오류 ({provider}): {error}"
        )

        if (
            provider == "gemini"
            and (
                "503" in error_text
                or "UNAVAILABLE" in error_text
            )
        ):
            return jsonify({
                "error": (
                    "Gemini 서버가 현재 혼잡합니다. "
                    "잠시 후 다시 시도해 주세요."
                )
            }), 503

        return jsonify({
            "error": (
                f"{provider.upper()} 응답을 "
                "불러오지 못했습니다."
            )
        }), 500

if __name__ == "__main__":
    app.run(debug=True)