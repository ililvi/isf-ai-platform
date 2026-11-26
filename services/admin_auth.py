
"""Database-backed authentication helpers for the administration area."""
from functools import wraps

from flask import jsonify, redirect, session, url_for

from extensions import db
from models import User


def get_current_admin():
    user_id = session.get("user_id")

    if not user_id:
        return None

    user = db.session.get(User, user_id)

    if not user or not user.is_admin:
        return None

    return user


def admin_api_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"message": "로그인이 필요합니다."}), 401

        if get_current_admin() is None:
            return jsonify({"message": "관리자 권한이 없습니다."}), 403

        return view(*args, **kwargs)

    return wrapped


def admin_page_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("pages.login_page"))

        admin = get_current_admin()

        if admin is None:
            return (
                "<h1>접근 권한이 없습니다.</h1>"
                "<p>관리자 권한이 있는 계정만 이용할 수 있습니다.</p>",
                403,
            )

        return view(admin, *args, **kwargs)

    return wrapped
