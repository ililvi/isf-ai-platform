import os
import requests
import base64
import urllib.parse
from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from openai import OpenAI
from sqlalchemy import URL, func, text
from pgvector.sqlalchemy import Vector
from google.genai import types
import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)

import anthropic
from google import genai

load_dotenv(override=True)

app = Flask(
    __name__,
    template_folder=".",
    static_folder="static"
)
app.secret_key = 'super_secret_key_for_session'

# 1. PostgreSQL + pgvector 연결 설정
database_url = os.getenv(
    "DATABASE_URL",
    f"postgresql://{os.getenv('DB_USER', 'isf_user')}:{os.getenv('DB_PASSWORD', '1234')}@{os.getenv('DB_HOST', '127.0.0.1')}:{int(os.getenv('DB_PORT', '5432'))}/{os.getenv('DB_NAME', 'isf')}"
)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

db = SQLAlchemy(app)

# 유저 테이블 모델
class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ChatThread(db.Model):
    __tablename__ = 'chat_threads'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(255), default="새 대화")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    messages = db.relationship('ChatMessage', backref='thread', lazy=True, cascade="all, delete-orphan")


class ChatMessage(db.Model):
    __tablename__ = 'chat_messages'

    id = db.Column(db.Integer, primary_key=True)
    thread_id = db.Column(db.Integer, db.ForeignKey('chat_threads.id'), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'user' 또는 'assistant'
    content = db.Column(db.Text, nullable=False)
    provider = db.Column(db.String(30), nullable=True)
    model = db.Column(db.String(100), nullable=True)
    embedding = db.Column(Vector(1536), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# 기존 계정 없이 생성된 유령 대화 데이터 일괄 삭제
with app.app_context():
    try:
        null_threads = ChatThread.query.filter(ChatThread.user_id.is_(None)).all()
        null_ids = [t.id for t in null_threads]
        if null_ids:
            ChatMessage.query.filter(ChatMessage.thread_id.in_(null_ids)).delete(synchronize_session=False)
            ChatThread.query.filter(ChatThread.id.in_(null_ids)).delete(synchronize_session=False)
            db.session.commit()
            print("--- 익명 데이터 정리 완료 ---")
    except Exception as e:
        db.session.rollback()

with app.app_context():
    db.create_all()
migrate = Migrate(app, db)


class Conversation(db.Model):
    __tablename__ = "conversations"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False, default="새 대화")
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    messages = db.relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.id"
    )


class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.Integer,
        db.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    provider = db.Column(db.String(30), nullable=True)
    model = db.Column(db.String(100), nullable=True)
    
    embedding = db.Column(Vector(1536), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())

    conversation = db.relationship("Conversation", back_populates="messages")


# API 클라이언트 초기화
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY")) if os.getenv("OPENAI_API_KEY") else None
claude_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY")) if os.getenv("ANTHROPIC_API_KEY") else None
gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY")) if os.getenv("GEMINI_API_KEY") else None


def format_datetime(value):
    return value.isoformat() if value else None

def conversation_to_dict(conversation):
    return {
        "id": conversation.id,
        "title": conversation.title,
        "created_at": format_datetime(conversation.created_at),
        "updated_at": format_datetime(conversation.updated_at)
    }

def message_to_dict(message):
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "role": message.role,
        "content": message.content,
        "provider": message.provider,
        "model": message.model,
        "created_at": format_datetime(message.created_at)
    }

def make_conversation_title(message):
    cleaned_message = " ".join(message.split())
    maximum_length = 30
    return cleaned_message if len(cleaned_message) <= maximum_length else cleaned_message[:maximum_length] + "…"

def normalize_provider(provider):
    provider = (provider or "gpt").lower()
    if "claude" in provider:
        return "claude"
    if "gemini" in provider:
        return "gemini"
    return "gpt"

def get_recent_messages(conversation_id):
    statement = (
        db.select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(20)
    )
    recent_messages = list(db.session.scalars(statement).all())
    recent_messages.reverse()
    return recent_messages

def generate_embedding(text_content):
    if not text_content:
        return None
        
    user_api_key = session.get('api_key')
    current_client = genai.Client(api_key=user_api_key) if user_api_key else gemini_client
    
    if not current_client:
        return None
        
    try:
        response = current_client.models.embed_content(
            model="gemini-embedding-001",
            contents=text_content,
            config={
                "output_dimensionality": 1536
            },
        )
        return response.embeddings[0].values
    except Exception as e:
        print(f"임베딩 생성 실패: {e}")
        return None

def search_related_past_knowledge(query_text, top_k=5):
    query_vector = generate_embedding(query_text)
    results = []

    if query_vector is not None:
        try:
            statement = db.select(Message).where(
                Message.embedding.isnot(None)
            ).order_by(
                Message.embedding.l2_distance(query_vector)
            ).limit(top_k)

            results = list(db.session.scalars(statement).all())
        except Exception as e:
            print(f"RAG 벡터 검색 오류: {e}")

    if not results:
        try:
            statement = db.select(Message).where(
                Message.role == "user"
            ).order_by(Message.id.desc()).limit(top_k)
            results = list(db.session.scalars(statement).all())
            results.reverse()
        except Exception as e:
            print(f"RAG 보조 검색 오류: {e}")

    return results


def make_context_prompt_with_rag(previous_messages, current_message, rag_messages):
    context_lines = []

    if rag_messages:
        context_lines.append("=== [시스템 참고: 과거 대화 기록 및 저장된 지식] ===")
        for rag_msg in rag_messages:
            speaker = "사용자" if rag_msg.role == "user" else f"AI({rag_msg.provider or 'ai'})"
            context_lines.append(f"- {speaker}: {rag_msg.content}")
        context_lines.append("위 과거 기록에 사용자의 이름이나 이전 언급 정보가 있다면 적극 참고하여 답변하세요.\n")

    if previous_messages:
        context_lines.append("=== [현재 대화방 진행 기록] ===")
        for previous_message in previous_messages:
            speaker = "사용자" if previous_message.role == "user" else f"AI({previous_message.provider or 'ai'})"
            context_lines.append(f"{speaker}: {previous_message.content}")
        context_lines.append("")

    context_lines.append(f"사용자: {current_message}")
    return "\n".join(context_lines)

# 🌟 1. 한국어 프롬프트를 영문 이미지 생성 프롬프트로 변환하는 함수 (가장 위에 위치해야 합니다)
def translate_prompt_to_english(prompt):
    clean_p = prompt
    triggers = ["그림 그려줘", "그림 그려", "이미지 그려줘", "이미지 그려", "이미지 만들어줘", "이미지 만들어", "그려줘", "만들어줘", "draw a", "create an image of", "generate image"]
    for t in triggers:
        clean_p = clean_p.replace(t, "").strip()
    
    if not clean_p:
        clean_p = "a beautiful high quality art"

    ko_dict = {
        "고양이": "cute cat", "강아지": "cute puppy", "개": "dog", "우주": "space cosmos",
        "바다": "ocean", "풍경": "landscape", "도시": "city", "공룡": "dinosaur",
        "로봇": "robot", "자동차": "car", "하늘": "sky", "꽃": "flower", "나무": "tree"
    }

    try:
        user_api_key = session.get('api_key')
        client = genai.Client(api_key=user_api_key) if user_api_key else gemini_client
        
        if client:
            used_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
            res = client.models.generate_content(
                model=used_model,
                contents=f"Translate this prompt into a simple English image generation prompt. Output ONLY the English translation: '{clean_p}'"
            )
            if res and res.text:
                return res.text.strip()
    except Exception as e:
        print(f"[경고] Gemini 프롬프트 번역 실패, 기본 사전 치환으로 진행: {e}")

    translated_p = clean_p
    for ko, en in ko_dict.items():
        translated_p = translated_p.replace(ko, en)

    return translated_p


# 🌟 2. 이미지 생성 요청 감지 및 URL 생성 함수
def check_and_generate_image(prompt):
    image_triggers = ["그림 그려", "이미지 그려", "이미지 만들어", "그림 만들어", "그려줘", "만들어줘", "draw a", "create an image of", "generate image"]
    
    if any(trigger in prompt.lower() for trigger in image_triggers):
        try:
            # 상단에 선언된 번역 함수 호출
            english_prompt = translate_prompt_to_english(prompt)
            print(f"[Image Prompt Converted]: {prompt} -> {english_prompt}")

            encoded_prompt = urllib.parse.quote(english_prompt)
            image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true&enhance=true"
            
            return f"요청하신 이미지를 생성했습니다!\n\n![생성된 이미지]({image_url})"
        except Exception as e:
            print(f"이미지 URL 생성 중 오류: {e}")
            return None
        
    return None


# 🌟 3. 통합 AI 응답 생성 함수
def generate_ai_answer(provider, prompt, file_info=None):
    img_result = check_and_generate_image(prompt)
    if img_result:
        return img_result, "pollinations-flux"

    if provider == "gemini":
        user_api_key = session.get('api_key')
        current_client = genai.Client(api_key=user_api_key) if user_api_key else gemini_client

        if not current_client:
            raise RuntimeError("GEMINI_API_KEY가 설정되지 않았습니다.")

        used_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        contents = []

        if file_info and file_info.get('data'):
            file_data_str = file_info['data']
            mime_type = file_info.get('mime_type', 'image/jpeg')

            if ',' in file_data_str:
                _, base64_str = file_data_str.split(',', 1)
            else:
                base64_str = file_data_str

            file_bytes = base64.b64decode(base64_str)
            contents.append(types.Part.from_bytes(data=file_bytes, mime_type=mime_type))

        prompt_text = prompt if prompt else "첨부된 파일의 내용을 분석하고 설명해 주세요."
        contents.append(prompt_text)

        try:
            response = current_client.models.generate_content(
                model=used_model,
                contents=contents
            )
            return response.text, used_model
        except Exception as e:
            print(f"Gemini API 오류 발생: {e}")
            raise e

    if provider == "claude":
        if not os.getenv("ANTHROPIC_API_KEY") or not claude_client:
            raise RuntimeError("ANTHROPIC_API_KEY가 설정되지 않았습니다.")
        used_model = os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-20241022")
        response = claude_client.messages.create(
            model=used_model,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}]
        )
        return response.content[0].text, used_model

    if not os.getenv("OPENAI_API_KEY") or not openai_client:
        raise RuntimeError("OPENAI_API_KEY가 설정되지 않았습니다.")

    used_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    response = openai_client.chat.completions.create(
        model=used_model,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content, used_model

# --- API Routes ---

@app.route("/")
def index():
    return render_template("index.html")

@app.errorhandler(413)
def request_entity_too_large(error):
    return jsonify({"error": "업로드 파일 용량이 제한(16MB)을 초과했습니다."}), 413

@app.route("/api/db-check")
def db_check():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({
            "connected": True,
            "database": os.getenv("DB_NAME", "isf"),
            "message": "PostgreSQL 연결 성공"
        })
    except Exception as error:
        print(f"PostgreSQL 연결 오류: {error}")
        db.session.rollback()
        return jsonify({"connected": False, "message": "PostgreSQL 연결 실패"}), 500

@app.route("/api/conversations", methods=["POST"])
def create_conversation():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "새 대화").strip()
    conversation = Conversation(title=title)

    try:
        db.session.add(conversation)
        db.session.commit()
        return jsonify(conversation_to_dict(conversation)), 201
    except Exception as error:
        db.session.rollback()
        print(f"대화 생성 오류: {error}")
        return jsonify({"error": "대화를 생성하지 못했습니다."}), 500

@app.route("/api/conversations", methods=["GET"])
def get_conversations():
    statement = db.select(Conversation).order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    conversations = db.session.scalars(statement).all()
    return jsonify({"conversations": [conversation_to_dict(c) for c in conversations]})

@app.route("/api/conversations/<int:conversation_id>/messages", methods=["GET"])
def get_conversation_messages(conversation_id):
    conversation = db.session.get(Conversation, conversation_id)
    if not conversation:
        return jsonify({"error": "대화를 찾을 수 없습니다."}), 404

    statement = db.select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id.asc())
    conversation_messages = db.session.scalars(statement).all()

    return jsonify({
        "conversation": conversation_to_dict(conversation),
        "messages": [message_to_dict(m) for m in conversation_messages]
    })

@app.route("/api/conversations/<int:conversation_id>", methods=["PATCH"])
def update_conversation(conversation_id):
    conversation = db.session.get(Conversation, conversation_id)
    if not conversation:
        return jsonify({"error": "대화를 찾을 수 없습니다."}), 404

    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify({"error": "대화 제목을 입력해 주세요."}), 400

    try:
        conversation.title = title
        conversation.updated_at = func.now()
        db.session.commit()
        return jsonify(conversation_to_dict(conversation))
    except Exception as error:
        db.session.rollback()
        print(f"대화 제목 수정 오류: {error}")
        return jsonify({"error": "대화 제목을 수정하지 못했습니다."}), 500

@app.route("/api/conversations/<int:conversation_id>", methods=["DELETE"])
def delete_conversation(conversation_id):
    conversation = db.session.get(Conversation, conversation_id)
    if not conversation:
        return jsonify({"error": "대화를 찾을 수 없습니다."}), 404

    try:
        db.session.delete(conversation)
        db.session.commit()
        return jsonify({"deleted": True, "conversation_id": conversation_id})
    except Exception as error:
        db.session.rollback()
        print(f"대화 삭제 오류: {error}")
        return jsonify({"error": "대화를 삭제하지 못했습니다."}), 500

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    provider = normalize_provider(data.get("provider", "gpt"))
    conversation_id = data.get("conversation_id")

    if not message:
        return jsonify({"error": "메시지를 입력해 주세요."}), 400

    try:
        conversation = None
        if conversation_id:
            try:
                conversation_id = int(conversation_id)
            except (TypeError, ValueError):
                return jsonify({"error": "잘못된 대화 번호입니다."}), 400

            conversation = db.session.get(Conversation, conversation_id)
            if not conversation:
                return jsonify({"error": "대화를 찾을 수 없습니다."}), 404
        else:
            conversation = Conversation(title="새 대화")
            db.session.add(conversation)
            db.session.flush()

        previous_messages = get_recent_messages(conversation.id)
        
        rag_messages = search_related_past_knowledge(query_text=message, top_k=5)
        prompt = make_context_prompt_with_rag(previous_messages, message, rag_messages)

        answer, used_model = generate_ai_answer(provider, prompt)

        if not answer:
            raise RuntimeError("AI 응답 내용이 비어 있습니다.")

        user_embedding = generate_embedding(message)
        assistant_embedding = generate_embedding(answer)

        user_message = Message(
            conversation_id=conversation.id,
            role="user",
            content=message,
            provider=None,
            model=None,
            embedding=user_embedding
        )

        assistant_message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            provider=provider,
            model=used_model,
            embedding=assistant_embedding
        )

        db.session.add_all([user_message, assistant_message])

        if not previous_messages and conversation.title == "새 대화":
            conversation.title = make_conversation_title(message)

        conversation.updated_at = func.now()
        db.session.commit()

        return jsonify({
            "conversation_id": conversation.id,
            "conversation_title": conversation.title,
            "provider": provider,
            "model": used_model,
            "answer": answer
        })

    except Exception as error:
        db.session.rollback()
        error_text = str(error)
        print(f"API 오류 ({provider}): {error}")

        if provider == "gemini" and ("503" in error_text or "UNAVAILABLE" in error_text):
            return jsonify({"error": "Gemini 서버가 현재 혼잡합니다. 잠시 후 다시 시도해 주세요."}), 503

        return jsonify({"error": f"{provider.upper()} 응답을 불러오지 못했습니다."}), 500

# PAGE ROUTING
@app.route('/login.html')
@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/signup.html')
@app.route('/signup')
def signup_page():
    return render_template('signup.html')

@app.route('/profile.html')
@app.route('/profile')
def profile_page():
    return render_template('profile.html')

# BACKEND API
@app.route('/api/signup', methods=['POST'])
def api_signup():
    data = request.get_json()
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')

    if not username or not email or not password:
        return jsonify({'message': '모든 항목을 입력해 주세요.'}), 400

    existing_user = User.query.filter_by(email=email).first()
    if existing_user:
        return jsonify({'message': '이미 가입된 이메일 계정입니다.'}), 400

    hashed_password = generate_password_hash(password)
    new_user = User(
        username=username,
        email=email,
        password=hashed_password
    )

    try:
        db.session.add(new_user)
        db.session.commit()
        return jsonify({'message': '회원가입이 완료되었습니다.'}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': '데이터베이스 저장 중 오류가 발생했습니다.'}), 500


@app.route('/api/check-email', methods=['GET'])
def check_email():
    email = request.args.get('email')
    if not email:
        return jsonify({'isDuplicate': False})

    user = User.query.filter_by(email=email).first()
    return jsonify({'isDuplicate': user is not None})


@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    user = User.query.filter_by(email=email).first()

    if user and check_password_hash(user.password, password):
        session['user_id'] = user.id
        session['username'] = user.username
        session['email'] = user.email
        return jsonify({'message': '로그인 성공'}), 200

    return jsonify({'message': '이메일 또는 비밀번호가 일치하지 않습니다.'}), 401


@app.route('/api/me', methods=['GET'])
def get_current_user():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'isLoggedIn': False}), 200

    return jsonify({
        'isLoggedIn': True,
        'username': session.get('username'),
        'email': session.get('email')
    }), 200


@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({'message': '로그아웃 성공'}), 200


@app.route('/api/chats', methods=['GET'])
def get_user_chats():
    user_id = session.get('user_id')
    
    if not user_id:
        return jsonify({'threads': []}), 200

    threads = ChatThread.query.filter(
        ChatThread.user_id == user_id,
        ChatThread.user_id.isnot(None)
    ).order_by(ChatThread.created_at.desc()).all()

    result = [{
        'id': t.id,
        'title': t.title,
        'created_at': t.created_at.strftime('%Y-%m-%d %H:%M')
    } for t in threads]

    return jsonify({'threads': result}), 200


@app.route('/api/chats/<int:thread_id>', methods=['GET'])
def get_chat_messages(thread_id):
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'message': '로그인이 필요합니다.'}), 401

    thread = ChatThread.query.filter_by(id=thread_id, user_id=user_id).first()
    if not thread:
        return jsonify({'message': '대화 내역을 찾을 수 없습니다.'}), 404

    messages = ChatMessage.query.filter_by(thread_id=thread.id).order_by(ChatMessage.created_at.asc()).all()
    result = [{'role': m.role, 'content': m.content} for m in messages]
    return jsonify({'thread_id': thread.id, 'title': thread.title, 'messages': result}), 200


# 🌟 대화 스레드 삭제 API
@app.route('/api/chats/<int:thread_id>', methods=['DELETE'])
def delete_chat_thread(thread_id):
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'message': '로그인이 필요합니다.'}), 401

    thread = ChatThread.query.filter_by(id=thread_id, user_id=user_id).first()
    if not thread:
        return jsonify({'message': '대화 내역을 찾을 수 없습니다.'}), 404

    try:
        db.session.delete(thread)
        db.session.commit()
        return jsonify({'message': '대화가 성공적으로 삭제되었습니다.'}), 200
    except Exception as e:
        db.session.rollback()
        print(f"대화 삭제 오류: {e}")
        return jsonify({'message': '대화 삭제 중 오류가 발생했습니다.'}), 500


@app.route('/api/chat/send', methods=['POST'])
def send_chat_message():
    user_id = session.get('user_id')
    
    data = request.get_json() or {}
    thread_id = data.get('thread_id')
    user_message = (data.get('message') or '').strip()
    provider = normalize_provider(data.get('model', 'gpt'))
    file_info = data.get('file')

    if not user_message and not file_info:
        return jsonify({'message': '메시지 또는 파일을 입력해 주세요.'}), 400

    display_prompt = user_message
    if file_info and file_info.get('name'):
        display_prompt = f"[첨부파일: {file_info['name']}]\n{user_message}"

    # 1) 미로그인 사용자 처리
    if not user_id:
        try:
            answer, used_model = generate_ai_answer(provider, user_message, file_info)
        except Exception as e:
            print(f"AI 호출 에러 ({provider}): {e}")
            return jsonify({'message': f'{provider.upper()} 응답 생성 중 오류가 발생했습니다.'}), 500

        session['request_count'] = session.get('request_count', 0) + 1
        estimated_tokens = (len(user_message) + len(answer)) // 2
        session['used_tokens'] = session.get('used_tokens', 0) + estimated_tokens

        return jsonify({
            'thread_id': None,
            'title': '임시 대화',
            'reply': answer,
            'provider': provider,
            'model': used_model
        }), 200

    # 2) 로그인 사용자 처리
    if not thread_id:
        title = make_conversation_title(display_prompt)
        thread = ChatThread(user_id=user_id, title=title)
        db.session.add(thread)
        db.session.flush()
    else:
        thread = ChatThread.query.filter_by(id=thread_id, user_id=user_id).first()
        if not thread:
            thread = ChatThread(user_id=user_id, title=make_conversation_title(display_prompt))
            db.session.add(thread)
            db.session.flush()

    rag_messages = search_related_past_knowledge(query_text=user_message, top_k=5)
    previous_messages = ChatMessage.query.filter_by(thread_id=thread.id).order_by(ChatMessage.id.desc()).limit(10).all()
    previous_messages.reverse()
    
    prompt = make_context_prompt_with_rag(previous_messages, user_message, rag_messages)

    try:
        answer, used_model = generate_ai_answer(provider, prompt, file_info)
    except Exception as e:
        db.session.rollback()
        print(f"AI 호출 에러 ({provider}): {e}")
        return jsonify({'message': f'{provider.upper()} 응답 생성 중 오류가 발생했습니다.'}), 500

    user_emb = generate_embedding(user_message)
    ai_emb = generate_embedding(answer)

    user_msg_obj = ChatMessage(thread_id=thread.id, role='user', content=display_prompt, embedding=user_emb)
    ai_msg_obj = ChatMessage(thread_id=thread.id, role='assistant', content=answer, provider=provider, model=used_model, embedding=ai_emb)

    db.session.add_all([user_msg_obj, ai_msg_obj])
    db.session.commit()

    session['request_count'] = session.get('request_count', 0) + 1
    estimated_tokens = (len(prompt) + len(answer)) // 2
    session['used_tokens'] = session.get('used_tokens', 0) + estimated_tokens

    return jsonify({
        'thread_id': thread.id,
        'title': thread.title,
        'reply': answer,
        'provider': provider,
        'model': used_model
    }), 200


@app.route('/api/user/me', methods=['GET'])
def get_user_profile():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'message': '로그인이 필요합니다.'}), 401
    
    user = User.query.get(user_id)
    if not user:
        return jsonify({'message': '사용자를 찾을 수 없습니다.'}), 404

    return jsonify({
        "email": user.email,
        "created_at": user.created_at.strftime('%Y-%m-%d')
    }), 200


@app.route('/api/user/key', methods=['POST'])
def save_and_verify_api_key():
    try:
        data = request.get_json(silent=True) or {}
        provider = data.get('provider', 'gemini')
        api_key = str(data.get('apiKey', '')).strip()

        if not api_key:
            return jsonify({"status": "error", "message": "API 키를 입력해 주세요."}), 400

        target_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}".strip()

        session_req = requests.Session()
        session_req.trust_env = False

        response = session_req.get(target_url, timeout=10)

        if response.status_code == 200:
            models_data = response.json()
            model_list = [
                m['name'].replace('models/', '') 
                for m in models_data.get('models', []) 
                if 'generateContent' in m.get('supportedGenerationMethods', [])
            ]
            
            session['api_key'] = api_key
            session['available_models'] = model_list[:5]
            
            if 'used_tokens' not in session:
                session['used_tokens'] = 0
            if 'request_count' not in session:
                session['request_count'] = 0
            
            return jsonify({
                "status": "success",
                "message": "API 키가 성공적으로 저장 및 검증되었습니다!",
                "info": {
                    "provider": "Google Gemini",
                    "valid": True,
                    "available_models": model_list[:5],
                    "total_models_count": len(model_list)
                }
            }), 200
        else:
            return jsonify({
                "status": "error",
                "message": "유효하지 않은 API 키입니다. 키를 다시 확인해 주세요."
            }), 400

    except Exception as e:
        print(f"[ERROR] /api/user/key: {e}")
        return jsonify({
            "status": "error", 
            "message": f"서버 내부 오류: {str(e)}"
        }), 500


@app.route('/api/user/key/status', methods=['GET'])
def get_key_status():
    try:
        api_key = session.get('api_key')
        if api_key:
            models = session.get('available_models', ['gemini-2.5-flash', 'gemini-2.5-pro'])
            return jsonify({
                "connected": True,
                "models": models
            }), 200
        else:
            return jsonify({
                "connected": False
            }), 200
    except Exception as e:
        return jsonify({"connected": False}), 500


@app.route('/api/user/usage', methods=['GET'])
def get_user_usage():
    try:
        used_tokens = session.get('used_tokens', 0)
        request_count = session.get('request_count', 0)

        return jsonify({
            "used": used_tokens,
            "request_count": request_count
        }), 200
    except Exception as e:
        print(f"[ERROR] /api/user/usage: {e}")
        return jsonify({"message": "사용량 조회 오류"}), 500

if __name__ == "__main__":
    app.run(debug=True)