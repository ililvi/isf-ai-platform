import requests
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

    return jsonify({
        "email": user.email,
        "created_at": user.created_at.strftime('%Y-%m-%d')
    }), 200


@bp.route('/api/user/key', methods=['POST'])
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
        else:
            return jsonify({
                "connected": False
            }), 200
    except Exception as e:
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
    except Exception as e:
        print(f"[ERROR] /api/user/usage: {e}")
        return jsonify({"message": "사용량 조회 오류"}), 500

