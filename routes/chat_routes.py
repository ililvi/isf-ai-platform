from flask import Blueprint, request, jsonify, session
from extensions import db
from models import ChatThread, ChatMessage
from services.chat_helpers import make_conversation_title, normalize_provider
from services.ai_service import generate_ai_answer
from services.conversation_context import build_chat_context

bp = Blueprint("chats", __name__)

@bp.route('/api/chats', methods=['GET'])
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


@bp.route('/api/chats/<int:thread_id>', methods=['GET'])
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


@bp.route('/api/chats/<int:thread_id>', methods=['DELETE'])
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


@bp.route('/api/chat/send', methods=['POST'])
def send_chat_message():
    user_id = session['user_id']

    data = request.get_json(silent=True) or {}
    thread_id = data.get('thread_id')
    user_message = (data.get('message') or '').strip()
    provider = normalize_provider(data.get('model', 'gpt'))
    file_info = data.get('file')

    if not user_message and not file_info:
        return jsonify({'message': '메시지 또는 파일을 입력해 주세요.'}), 400

    display_prompt = user_message
    if file_info and file_info.get('name'):
        display_prompt = f"[첨부파일: {file_info['name']}]\n{user_message}"

    if not thread_id:
        title = make_conversation_title(display_prompt)
        thread = ChatThread(user_id=user_id, title=title)
        db.session.add(thread)
        db.session.flush()
    else:
        thread = ChatThread.query.filter_by(id=thread_id, user_id=user_id).first()
        if not thread:
            return jsonify({'message': '대화 내역을 찾을 수 없습니다.'}), 404

    # 임베딩 없이 현재 대화방의 최근 기록만 사용합니다.
    prompt = build_chat_context(thread.id, user_message)

    try:
        answer, used_model = generate_ai_answer(provider, prompt, file_info)
    except Exception as e:
        db.session.rollback()
        print(f"AI 호출 에러 ({provider}): {e}")
        return jsonify({'message': f'{provider.upper()} 응답 생성 중 오류가 발생했습니다.'}), 500

    user_msg_obj = ChatMessage(thread_id=thread.id, role='user', content=display_prompt)
    ai_msg_obj = ChatMessage(thread_id=thread.id, role='assistant', content=answer, provider=provider, model=used_model)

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

