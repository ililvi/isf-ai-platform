"""ISF Google OAuth routes. Register bp in app.py."""
import os

from authlib.integrations.flask_client import OAuth
from flask import Blueprint, current_app, redirect, session, url_for, request
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import User

bp = Blueprint('google_login', __name__)
oauth = OAuth()


def init_google_oauth(app):
    client_id = os.getenv('GOOGLE_CLIENT_ID')
    client_secret = os.getenv('GOOGLE_CLIENT_SECRET')
    if not client_id or not client_secret:
        app.logger.warning('Google OAuth environment variables are missing.')
        return
    oauth.init_app(app)
    oauth.register(
        name='google',
        client_id=client_id,
        client_secret=client_secret,
        server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid email profile'},
    )


@bp.get('/auth/google')
def google_start():
    client = oauth.create_client('google')

    if client is None:
        return 'Google OAuth 설정이 없습니다. .env를 확인해 주세요.', 503

    # Cloudflare 외부 접속 시 HTTPS 콜백 사용
    if request.host.endswith('.trycloudflare.com'):
        redirect_uri = (
            f"https://{request.host}/auth/google/callback"
        )
    else:
        # 기존 로컬 Google 로그인 유지
        redirect_uri = url_for(
            'google_login.google_callback',
            _external=True
        )

    return client.authorize_redirect(redirect_uri)

@bp.get('/auth/google/callback')
def google_callback():
    client = oauth.create_client('google')
    if client is None:
        return 'Google OAuth 설정이 없습니다.', 503
    try:
        token = client.authorize_access_token()  # validates OAuth state
        userinfo = token.get('userinfo') or client.userinfo(token=token)
    except Exception:
        current_app.logger.exception('Google OAuth callback failed')
        return 'Google 인증에 실패했습니다. 다시 로그인해 주세요.', 400

    google_sub = userinfo.get('sub')
    email = (userinfo.get('email') or '').strip().lower()
    verified = userinfo.get('email_verified') is True or userinfo.get('email_verified') == 'true'
    if not google_sub or not email or not verified:
        return 'Google 계정의 인증된 이메일을 확인할 수 없습니다.', 400

    user = User.query.filter_by(google_sub=google_sub).first()
    if user is None:
        # Do not silently link existing email/password accounts to a Google identity.
        existing = User.query.filter_by(email=email).first()
        if existing:
            return '이미 가입된 이메일입니다. 기존 방식으로 로그인한 후 계정 연결 기능을 이용해 주세요.', 409
        username = (userinfo.get('name') or email.split('@')[0]).strip()[:50]
        user = User(username=username or 'Google 사용자', email=email, password=None, google_sub=google_sub)
        try:
            db.session.add(user)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            current_app.logger.warning('Google OAuth account creation conflicted with existing account')
            return '계정이 이미 존재합니다. 다시 로그인해 주세요.', 409
        except Exception:
            db.session.rollback()
            current_app.logger.exception('Failed to create Google user')
            return '계정을 저장하지 못했습니다.', 500

    session.clear()
    session['user_id'] = user.id
    session['username'] = user.username
    session['email'] = user.email
    return redirect('/')
