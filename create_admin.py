"""Create or reset a database-backed ISF AI administrator account.

Usage (from the project root):
    python create_admin.py

The default username is ``admind``. The password is read interactively and
stored as a Werkzeug password hash, never as plain text.
"""

from getpass import getpass

from sqlalchemy import text
from werkzeug.security import generate_password_hash

from app import app as flask_app
from extensions import db
from models import User


def main():
    username = input("관리자 아이디 [admind]: ").strip() or "admind"
    password = getpass("관리자 비밀번호 [입력값은 화면에 표시되지 않음]: ")
    confirm = getpass("비밀번호 확인: ")

    if not username:
        print("아이디를 입력해 주세요.")
        return 1
    if not password:
        print("비밀번호를 입력해 주세요.")
        return 1
    if password != confirm:
        print("비밀번호가 서로 다릅니다.")
        return 1
    if len(password) < 4:
        print("비밀번호는 최소 4자 이상이어야 합니다.")
        return 1

    with flask_app.app_context():
        try:
            # Makes the bootstrap command usable even when the DB was created
            # from database/reset_and_create.sql rather than Flask-Migrate.
            db.session.execute(text(
                "ALTER TABLE users "
                "ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE"
            ))
            db.session.commit()

            matches = (
                User.query
                .filter(db.func.lower(User.username) == username.lower())
                .order_by(User.id.asc())
                .all()
            )
            if len(matches) > 1:
                raise RuntimeError(
                    f"'{username}' 아이디를 가진 사용자가 여러 명입니다. "
                    "기존 중복 계정의 아이디를 먼저 정리해 주세요."
                )

            if matches:
                user = matches[0]
                if not user.is_admin:
                    raise RuntimeError(
                        f"'{username}' 아이디는 이미 일반 사용자 계정이 사용 중입니다. "
                        "기존 계정을 관리자 권한으로 자동 승격하지 않도록 중단했습니다. "
                        "다른 관리자 아이디를 선택해 주세요."
                    )
            else:
                internal_email = f"{username}@isf.local"
                email_owner = User.query.filter_by(email=internal_email).first()
                if email_owner:
                    raise RuntimeError(
                        f"내부 이메일 {internal_email}이 다른 계정에서 사용 중입니다. "
                        "해당 계정을 확인해 주세요."
                    )
                user = User(
                    username=username,
                    email=internal_email,
                )

            user.password = generate_password_hash(password)
            user.is_admin = True
            db.session.add(user)
            db.session.commit()

            print("\n관리자 계정이 DB에 저장되었습니다.")
            print(f"아이디: {user.username}")
            print(f"DB 사용자 ID: {user.id}")
            print("비밀번호: 해시로 저장됨 (평문 저장 안 함)")
            print("이제 로그인 페이지에서 관리자 아이디와 비밀번호로 로그인하세요.")
            return 0
        except Exception as exc:
            db.session.rollback()
            print(f"관리자 계정 생성 실패: {exc}")
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
