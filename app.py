
import os

from dotenv import load_dotenv
from flask import Flask, request, session, jsonify, send_from_directory
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix

from extensions import db, migrate

load_dotenv()


def create_app():
    app = Flask(__name__, template_folder='.', static_folder='static')

    # Tailscale Funnel is the single reverse proxy in front of this app. Trust
    # its forwarded host/proto so absolute invite URLs use the public HTTPS URL
    # instead of the local HTTP address (127.0.0.1:5000).
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=0, x_proto=1, x_host=1)

    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'development_only_change_me')
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv(
        'DATABASE_URL',
        f"postgresql://{os.getenv('DB_USER', 'isf_user')}:{os.getenv('DB_PASSWORD', '1234')}@{os.getenv('DB_HOST', '127.0.0.1')}:{os.getenv('DB_PORT', '5432')}/{os.getenv('DB_NAME', 'isf')}"
    )
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024

    db.init_app(app)
    migrate.init_app(app, db)

    from models import (
        User,
        Project,
        Conversation,
        ConversationDocument,
        ConversationEmbedding,
        Attachment,
        GroupRoom,
        GroupMember,
        GroupInvite,
        GroupMessage,
        GroupAttachment,
        GroupMessageEmbedding,
        GroupAIJob,
    )

    from routes import (
        page_routes,
        account_routes,
        chat_routes,
        profile_routes,
        project_routes,
        google_login,
        admin_routes,
        group_chat_routes,
    )

    # 기존 페이지 및 API 라우트 등록
    for module in (
        page_routes,
        account_routes,
        chat_routes,
        profile_routes,
        project_routes,
        admin_routes,
        group_chat_routes,
    ):
        app.register_blueprint(module.bp)

    # Google 로그인 등록
    google_login.init_google_oauth(app)
    app.register_blueprint(google_login.bp)

    @app.before_request
    def protect_private_apis():
        path = request.path
        protected = (
            path == '/api/chat/send'
            or path == '/api/chats'
            or path.startswith('/api/chats/')
            or path.startswith('/api/projects')
            or path.startswith('/api/user/')
            or path == '/api/groups'
            or path.startswith('/api/groups/')
        )

        if protected and not session.get('user_id'):
            return jsonify({'message': '로그인이 필요합니다.'}), 401

    @app.errorhandler(413)
    def too_large(error):
        return jsonify({
            'error': '요청 크기 제한(20MB)을 초과했습니다. 첨부파일은 파일당 10MB 이하로 올려 주세요.'
        }), 413

    @app.get('/api/db-check')
    def db_check():
        try:
            db.session.execute(text('SELECT 1'))
            return jsonify({
                'connected': True,
                'message': 'PostgreSQL 연결 성공'
            })
        except Exception:
            db.session.rollback()
            return jsonify({
                'connected': False,
                'message': 'PostgreSQL 연결 실패'
            }), 500

    @app.get('/service-worker.js')
    def service_worker():
        response = send_from_directory(
            app.static_folder,
            'service-worker.js'
        )
        response.headers['Cache-Control'] = 'no-cache'
        response.headers['Service-Worker-Allowed'] = '/'
        return response

    return app


app = create_app()


if __name__ == '__main__':
    app.run(debug=False)
