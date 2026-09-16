import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from openai import OpenAI
from sqlalchemy import URL, text


load_dotenv(override=True)


app = Flask(
    __name__,
    template_folder=".",
    static_folder="static"
)


# MySQL 연결 설정
database_url = URL.create(
    drivername="mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD") or None,
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    database=os.getenv("DB_NAME", "isf"),
    query={
        "charset": "utf8mb4"
    }
)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False


db = SQLAlchemy(app)
migrate = Migrate(app, db)


# OpenAI 연결 설정
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY")
)

model = os.getenv(
    "OPENAI_MODEL",
    "gpt-5-nano"
)


@app.route("/")
def index():
    return render_template("index.html")


# DB 연결 확인
@app.route("/api/db-check")
def db_check():
    try:
        db.session.execute(
            text("SELECT 1")
        )

        return jsonify({
            "connected": True,
            "database": os.getenv(
                "DB_NAME",
                "isf"
            ),
            "message": "MySQL 연결 성공"
        })

    except Exception as error:
        print(
            f"MySQL 연결 오류: {error}"
        )

        db.session.rollback()

        return jsonify({
            "connected": False,
            "message": "MySQL 연결 실패"
        }), 500


# OpenAI 질문 처리
@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(
        silent=True
    ) or {}

    message = data.get(
        "message",
        ""
    ).strip()

    if not message:
        return jsonify({
            "error": "메시지를 입력해 주세요."
        }), 400

    if not os.getenv("OPENAI_API_KEY"):
        return jsonify({
            "error": "OPENAI_API_KEY가 설정되지 않았습니다."
        }), 500

    try:
        response = client.responses.create(
            model=model,
            input=message
        )

        return jsonify({
            "model": model,
            "answer": response.output_text
        })

    except Exception as error:
        print(
            f"OpenAI API 오류: {error}"
        )

        return jsonify({
            "error": "OpenAI 응답을 불러오지 못했습니다."
        }), 500


if __name__ == "__main__":
    app.run(debug=True)