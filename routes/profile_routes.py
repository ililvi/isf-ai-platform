
import requests
import secrets

from hmac import compare_digest
from werkzeug.security import generate_password_hash, check_password_hash
from flask import Blueprint, request, jsonify, session

from extensions import db
from models import User

bp = Blueprint("profile", __name__)


@bp.route('/api/user/me', methods=['GET'])
def get_user_profile():
    user_id = session.get('user_id')

    if not user_id:
        return jsonify({'message': '로그인이 필요합니다.'}), 401

    user = db.session.get(User, user_id)

    if not user:
        return jsonify({'message': '사용자를 찾을 수 없습니다.'}), 404

    if 'profile_csrf' not in session:
        session['profile_csrf'] = secrets.token_urlsafe(32)

    return jsonify({
        "email": user.email,
        "created_at": (
            user.created_at.strftime('%Y-%m-%d')
            if user.created_at else '-'
        ),
        "google_connected": bool(user.google_sub),
        "email_login_enabled": bool(user.password),
        "csrf_token": session['profile_csrf']
    }), 200


@bp.route('/api/user/password', methods=['POST'])
def set_account_password():
    user_id = session.get('user_id')

    if not user_id:
        return jsonify({'message': '로그인이 필요합니다.'}), 401

    user = db.session.get(User, user_id)

    if not user:
        return jsonify({'message': '사용자를 찾을 수 없습니다.'}), 404

    csrf = request.headers.get('X-CSRF-Token', '')
    expected = session.get('profile_csrf', '')

    if not expected or not compare_digest(csrf, expected):
        return jsonify({
            'message': '보안 토큰이 올바르지 않습니다. 페이지를 새로고침하세요.'
        }), 403

    data = request.get_json(silent=True) or {}

    new_password = data.get('new_password')
    confirm_password = data.get('confirm_password')
    current_password = data.get('current_password')

    if not isinstance(new_password, str) or not 8 <= len(new_password) <= 128:
        return jsonify({
            'message': '새 비밀번호는 8~128자로 입력해 주세요.'
        }), 400

    if new_password != confirm_password:
        return jsonify({
            'message': '비밀번호 확인이 일치하지 않습니다.'
        }), 400

    if user.password:
        if (
            not isinstance(current_password, str)
            or not check_password_hash(user.password, current_password)
        ):
            return jsonify({
                'message': '현재 비밀번호가 올바르지 않습니다.'
            }), 403

    elif not user.google_sub:
        return jsonify({
            'message': '계정 인증이 필요합니다.'
        }), 403

    try:
        user.password = generate_password_hash(new_password)
        db.session.commit()

    except Exception:
        db.session.rollback()
        return jsonify({
            'message': '비밀번호 저장에 실패했습니다.'
        }), 500

    session['profile_csrf'] = secrets.token_urlsafe(32)

    return jsonify({
        'message': '이메일 로그인 비밀번호가 저장되었습니다.',
        'csrf_token': session['profile_csrf']
    }), 200


@bp.route('/api/user/key', methods=['POST'])
def save_and_verify_api_key():
    try:
        data = request.get_json(silent=True) or {}
        api_key = str(data.get('apiKey', '')).strip()

        if not api_key:
            return jsonify({
                "status": "error",
                "message": "API 키를 입력해 주세요."
            }), 400

        target_url = (
            "https://generativelanguage.googleapis.com/v1beta/models"
        )

        session_req = requests.Session()
        session_req.trust_env = False

        response = session_req.get(
            target_url,
            params={'key': api_key},
            timeout=10
        )

        if response.status_code == 200:
            models_data = response.json()

            model_list = [
                model['name'].replace('models/', '')
                for model in models_data.get('models', [])
                if 'generateContent' in model.get(
                    'supportedGenerationMethods', []
                )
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

        return jsonify({
            "status": "error",
            "message": "유효하지 않은 API 키입니다. 키를 다시 확인해 주세요."
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "API 키 검증 중 서버 오류가 발생했습니다."
        }), 500


@bp.route('/api/user/key/status', methods=['GET'])
def get_key_status():
    try:
        api_key = session.get('api_key')

        if api_key:
            models = session.get('available_models', [])

            return jsonify({
                "connected": True,
                "models": models
            }), 200

        return jsonify({
            "connected": False
        }), 200

    except Exception:
        return jsonify({"connected": False}), 500


@bp.route('/api/user/usage', methods=['GET'])
def get_user_usage():
    try:
        used_tokens = session.get('used_tokens', 0)
        request_count = session.get('request_count', 0)

        return jsonify({
            "used": used_tokens,
            "request_count": request_count
        }), 200

    except Exception:
        return jsonify({
            "message": "사용량 조회 오류"
        }), 500
    