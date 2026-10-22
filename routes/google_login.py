
import os
import time

from authlib.integrations.flask_client import OAuth
from flask import (
    Blueprint,
    current_app,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from extensions import db
from models import User

bp = Blueprint("google_login", __name__)
oauth = OAuth()

# Google 계정 연결 대기 시간: 10분
LINK_TIMEOUT = 600


def init_google_oauth(app):
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")

    if not client_id or not client_secret:
        app.logger.warning(
            "Google OAuth environment variables are missing."
        )
        return

    oauth.init_app(app)

    oauth.register(
        name="google",
        client_id=client_id,
        client_secret=client_secret,
        server_metadata_url=(
            "https://accounts.google.com/.well-known/openid-configuration"
        ),
        client_kwargs={
            "scope": "openid email profile"
        },
    )


def clear_pending_link():
    session.pop("pending_google_link", None)


def get_pending_link():
    pending = session.get("pending_google_link")

    if not isinstance(pending, dict):
        return None

    try:
        created_at = float(pending["created_at"])
    except (KeyError, TypeError, ValueError):
        clear_pending_link()
        return None

    if (
        created_at > time.time()
        or time.time() - created_at > LINK_TIMEOUT
    ):
        clear_pending_link()
        return None

    return pending


def login_user(user):
    session.clear()
    session["user_id"] = user.id
    session["username"] = user.username
    session["email"] = user.email


# 기존 ISF 로그인 상태에서 Google 계정 연결
@bp.get("/auth/google/link")
def google_link_start():
    user_id = session.get("user_id")

    if not user_id:
        return redirect(url_for("pages.login_page"))

    user = db.session.get(User, user_id)

    if not user:
        return redirect(url_for("pages.login_page"))

    clear_pending_link()
    session["google_link_user_id"] = user.id

    return redirect(url_for("google_login.google_start"))


# Google 로그인 시작
@bp.get("/auth/google")
def google_start():
    client = oauth.create_client("google")

    if client is None:
        return "Google OAuth 설정이 없습니다. .env를 확인해 주세요.", 503

    clear_pending_link()

    if (
        request.host.endswith(".trycloudflare.com")
        or request.host.endswith(".ts.net")
    ):
        redirect_uri = (
            f"https://{request.host}/auth/google/callback"
        )
    else:
        redirect_uri = url_for(
            "google_login.google_callback",
            _external=True,
        )

    return client.authorize_redirect(
        redirect_uri,
        prompt="select_account",
    )


# Google 인증 완료
@bp.get("/auth/google/callback")
def google_callback():
    client = oauth.create_client("google")

    if client is None:
        return "Google OAuth 설정이 없습니다.", 503

    try:
        token = client.authorize_access_token()
        userinfo = (
            token.get("userinfo")
            or client.userinfo(token=token)
        )

    except Exception:
        current_app.logger.exception(
            "Google OAuth callback failed"
        )
        return "Google 인증에 실패했습니다. 다시 로그인해 주세요.", 400

    google_sub = userinfo.get("sub")
    email = (userinfo.get("email") or "").strip().lower()

    verified = (
        userinfo.get("email_verified") is True
        or userinfo.get("email_verified") == "true"
    )

    if not google_sub or not email or not verified:
        return "Google 계정의 인증된 이메일을 확인할 수 없습니다.", 400

    # 1. 로그인된 상태에서 Google 계정 연결
    link_user_id = session.pop("google_link_user_id", None)

    if link_user_id is not None:
        if session.get("user_id") != link_user_id:
            return "계정 연결 세션이 만료되었습니다.", 403

        current_user = db.session.get(User, link_user_id)

        if not current_user:
            return "사용자를 찾을 수 없습니다.", 404

        if current_user.email.strip().lower() != email:
            return (
                "기존 계정과 Google 계정의 이메일이 "
                "일치해야 연결할 수 있습니다."
            ), 409

        linked = User.query.filter_by(
            google_sub=google_sub
        ).first()

        if linked and linked.id != current_user.id:
            return "다른 사용자에게 이미 연결된 Google 계정입니다.", 409

        if (
            current_user.google_sub
            and current_user.google_sub != google_sub
        ):
            return "이미 다른 Google 계정이 연결되어 있습니다.", 409

        try:
            current_user.google_sub = google_sub
            db.session.commit()

        except IntegrityError:
            db.session.rollback()
            return "Google 계정 연결 중 중복 오류가 발생했습니다.", 409

        except Exception:
            db.session.rollback()
            current_app.logger.exception(
                "Google account linking failed"
            )
            return "Google 계정 연결에 실패했습니다.", 500

        return redirect(url_for("pages.profile_page"))

    # 2. 이미 Google 계정이 연결된 사용자
    user = User.query.filter_by(
        google_sub=google_sub
    ).first()

    if user is not None:
        login_user(user)
        return redirect("/")

    # 3. 기존 ISF 이메일 계정 확인
    existing = User.query.filter_by(
        email=email
    ).first()

    if existing:
        if not existing.password:
            return (
                "이미 가입된 이메일입니다. "
                "기존 계정에 비밀번호가 설정되어 있지 않습니다."
            ), 409

        session["pending_google_link"] = {
            "user_id": existing.id,
            "google_sub": google_sub,
            "email": email,
            "created_at": time.time(),
        }

        return redirect(
            url_for("google_login.google_link_page")
        )

    # 4. 신규 Google 사용자 회원가입
    username = (
        userinfo.get("name")
        or email.split("@")[0]
    ).strip()[:50]

    user = User(
        username=username or "Google 사용자",
        email=email,
        password=None,
        google_sub=google_sub,
    )

    try:
        db.session.add(user)
        db.session.commit()

    except IntegrityError:
        db.session.rollback()
        return "계정이 이미 존재합니다. 다시 로그인해 주세요.", 409

    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Failed to create Google user"
        )
        return "계정을 저장하지 못했습니다.", 500

    login_user(user)
    return redirect("/")


# 기존 계정 연결 화면
@bp.get("/auth/google/link/confirm")
def google_link_page():
    pending = get_pending_link()

    if not pending:
        return redirect(url_for("pages.login_page"))

    user = db.session.get(User, pending.get("user_id"))

    if not user:
        clear_pending_link()
        return redirect(url_for("pages.login_page"))

    return render_template(
        "google_link.html",
        email=pending["email"],
    )


# 기존 비밀번호 확인 후 Google 계정 연결
@bp.post("/auth/google/link/confirm")
def google_link_confirm():
    pending = get_pending_link()

    if not pending:
        return "계정 연결 시간이 만료되었습니다. 다시 시도해 주세요.", 403

    password = request.form.get("password", "")

    user = db.session.get(User, pending.get("user_id"))

    if not user:
        clear_pending_link()
        return "기존 계정을 찾을 수 없습니다.", 404

    if user.email.strip().lower() != pending.get("email"):
        clear_pending_link()
        return "계정 이메일이 일치하지 않습니다.", 409

    if not user.password:
        return "기존 계정에 비밀번호가 없습니다.", 409

    if not check_password_hash(user.password, password):
        return render_template(
            "google_link.html",
            email=pending["email"],
            error="비밀번호가 일치하지 않습니다.",
        ), 401

    google_sub = pending.get("google_sub")

    if not google_sub:
        clear_pending_link()
        return "Google 인증 정보가 없습니다.", 400

    linked = User.query.filter_by(
        google_sub=google_sub
    ).first()

    if linked and linked.id != user.id:
        clear_pending_link()
        return "이미 다른 계정에 연결된 Google 계정입니다.", 409

    if user.google_sub and user.google_sub != google_sub:
        clear_pending_link()
        return "이미 다른 Google 계정이 연결되어 있습니다.", 409

    try:
        user.google_sub = google_sub
        db.session.commit()

    except IntegrityError:
        db.session.rollback()
        return "Google 계정 연결 중 중복 오류가 발생했습니다.", 409

    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Google account linking failed"
        )
        return "Google 계정 연결에 실패했습니다.", 500

    login_user(user)

    return redirect("/")
