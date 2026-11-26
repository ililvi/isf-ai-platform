from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func
from extensions import db
from models import User

bp = Blueprint("auth", __name__)

@bp.route('/api/signup', methods=['POST'])
def api_signup():
    data = request.get_json(silent=True) or {}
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


@bp.route('/api/check-email', methods=['GET'])
def check_email():
    email = request.args.get('email')
    if not email:
        return jsonify({'isDuplicate': False})

    user = User.query.filter_by(email=email).first()
    return jsonify({'isDuplicate': user is not None})


@bp.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json(silent=True) or {}
    login_id = (data.get('login_id') or data.get('email') or '').strip()
    password = data.get('password')

    # 일반 사용자는 기존처럼 이메일로 로그인합니다(대소문자 차이 허용).
    user = (
        User.query.filter(func.lower(User.email) == login_id.lower()).first()
        if login_id else None
    )

    # 아이디 로그인은 DB에서 관리자 권한이 확인된 계정에만 허용합니다.
    if user is None and login_id:
        user = (
            User.query
            .filter(
                func.lower(User.username) == login_id.lower(),
                User.is_admin.is_(True),
            )
            .first()
        )

    if user and user.password and password and check_password_hash(user.password, password):
        # 이전 계정 세션 정보가 남지 않도록 새 로그인 시 세션을 초기화합니다.
        session.clear()
        session['user_id'] = user.id
        session['username'] = user.username
        session['email'] = user.email
        return jsonify({
            'message': '로그인 성공',
            'isAdmin': bool(user.is_admin),
        }), 200

    return jsonify({'message': '아이디(또는 이메일) 또는 비밀번호가 일치하지 않습니다.'}), 401


@bp.route('/api/me', methods=['GET'])
def get_current_user():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'isLoggedIn': False}), 200

    user = db.session.get(User, user_id)
    return jsonify({
        'isLoggedIn': bool(user),
        'id': user.id if user else None,
        'username': user.username if user else session.get('username'),
        'email': user.email if user else session.get('email'),
        'isAdmin': bool(user and user.is_admin),
    }), 200


@bp.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({'message': '로그아웃 성공'}), 200

