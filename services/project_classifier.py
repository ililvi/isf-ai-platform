
import json
import os

from flask import current_app
from openai import OpenAI

from extensions import db
from models import Project


def classify_project(user_id, user_message):
    message = (user_message or "").strip()
    if not message:
        return None

    projects = Project.query.filter_by(user_id=user_id).order_by(Project.id).all()
    existing = [{"id": p.id, "name": p.name} for p in projects]

    api_key = current_app.config.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        current_app.logger.warning("프로젝트 분류 실패: API 키 없음")
        return None

    try:
        client = OpenAI(api_key=api_key, timeout=15.0)
        model = os.getenv("PROJECT_CLASSIFIER_MODEL", "gpt-4o-mini")

        response = client.chat.completions.create(
            model=model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "사용자 질문을 의미에 따라 상위 주제별 프로젝트로 분류하세요. "
                        "기존 프로젝트 중 질문과 의미상 관련된 주제가 있다면 "
                        "반드시 해당 프로젝트의 ID를 선택하세요. "
                        "예를 들어 Flask, PostgreSQL, Docker, 서버 성능, "
                        "프로그래밍, API 개발 질문은 기존 'ISF 개발'에 해당합니다. "
                        "강아지, 고양이, 사료, 반려동물 건강은 '반려동물'에 해당합니다. "
                        "영어 문법과 영어 학습은 '영어 공부'에 해당합니다. "
                        "프로젝트 이름과 질문의 단어가 정확히 일치하지 않아도 "
                        "의미상 같은 주제라면 기존 프로젝트를 사용하세요. "
                        "서로 다른 주제를 억지로 묶지 마세요. "
                        "관련된 기존 프로젝트가 없다면 새 프로젝트를 만드세요. "
                        "새 프로젝트 이름은 짧고 포괄적으로 작성하세요. "
                        "반드시 JSON 객체만 반환하세요. "
                        '기존 프로젝트: {"project_id": 숫자, "name": null}. '
                        '새 프로젝트: {"project_id": null, "name": "프로젝트 이름"}.'
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "existing_projects": existing,
                            "message": message[:3000],
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        )

        result = json.loads(response.choices[0].message.content or "{}")
        project_id = result.get("project_id")

        if type(project_id) is int:
            return next((p for p in projects if p.id == project_id), None)

        if project_id is not None:
            return None

        name = result.get("name")
        if not isinstance(name, str):
            return None

        name = name.strip()
        if not 1 <= len(name) <= 100:
            return None

        project = next((p for p in projects if p.name == name), None)
        if project:
            return project

        project = Project(user_id=user_id, name=name)
        db.session.add(project)
        db.session.flush()
        return project

    except Exception:
        current_app.logger.exception("AI 프로젝트 자동 분류 실패")
        return None
