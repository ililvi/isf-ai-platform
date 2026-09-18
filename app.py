import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from openai import OpenAI
from sqlalchemy import URL, text

import anthropic
from google import genai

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


# API 클라이언트 초기화
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY")) if os.getenv("OPENAI_API_KEY") else None
claude_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY")) if os.getenv("ANTHROPIC_API_KEY") else None
gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY")) if os.getenv("GEMINI_API_KEY") else None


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


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()
    provider_raw = data.get("provider", "gpt").lower()

    if not message:
        return jsonify({"error": "메시지를 입력해 주세요."}), 400

    try:
        answer = ""
        used_provider = ""
        used_model = ""

        # A. Claude 선택 시
        if "claude" in provider_raw:
            if not os.getenv("ANTHROPIC_API_KEY") or not claude_client:
                return jsonify({"error": "ANTHROPIC_API_KEY가 설정되지 않았습니다."}), 500

            used_provider = "Claude"
            used_model = "claude-3-5-sonnet-20241022"
            response = claude_client.messages.create(
                model=used_model,
                max_tokens=1024,
                messages=[{"role": "user", "content": message}]
            )
            answer = response.content[0].text

        # B. Gemini 선택 시
        elif "gemini" in provider_raw:
            if not os.getenv("GEMINI_API_KEY") or not gemini_client:
                return jsonify({"error": "GEMINI_API_KEY가 설정되지 않았습니다."}), 500

            used_provider = "Gemini"
            used_model = "gemini-3.6-flash"  # 최신 작동 모델
            response = gemini_client.models.generate_content(
                model=used_model,
                contents=message
            )
            answer = response.text

        # C. OpenAI (GPT) 선택 시
        else:
            if not os.getenv("OPENAI_API_KEY") or not openai_client:
                return jsonify({"error": "OPENAI_API_KEY가 설정되지 않았습니다."}), 500

            used_provider = "OpenAI"
            used_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            response = openai_client.chat.completions.create(
                model=used_model,
                messages=[{"role": "user", "content": message}]
            )
            answer = response.choices[0].message.content

        return jsonify({
            "provider": used_provider,
            "model": used_model,
            "answer": answer
        })

    except Exception as error:
        print(f"API 오류 ({provider_raw}): {error}")
        return jsonify({"error": f"{provider_raw.upper()} 응답 실패: {str(error)}"}), 500


if __name__ == "__main__":
    app.run(debug=True)