
import os

from flask import Blueprint, current_app, jsonify, request, session
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import Attachment, Conversation, Project
from services.media_storage import cleanup_generated_files, media_storage_dir

bp = Blueprint("projects", __name__)


def get_user_id():
    return session.get("user_id")


def get_project(user_id, project_id):
    return Project.query.filter_by(id=project_id, user_id=user_id).first()


def valid_name(data):
    name = data.get("name")
    if not isinstance(name, str):
        return None
    name = name.strip()
    return name if 1 <= len(name) <= 100 else None


@bp.get("/api/projects")
def get_projects():
    user_id = get_user_id()
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    projects = Project.query.filter_by(user_id=user_id).order_by(Project.id).all()

    return jsonify({
        "projects": [
            {"id": project.id, "name": project.name}
            for project in projects
        ]
    }), 200


@bp.post("/api/projects")
def create_project():
    user_id = get_user_id()
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    name = valid_name(request.get_json(silent=True) or {})
    if not name:
        return jsonify({"message": "프로젝트 이름은 1~100자여야 합니다."}), 400

    existing = Project.query.filter_by(user_id=user_id, name=name).first()
    if existing:
        return jsonify({"id": existing.id, "name": existing.name}), 200

    project = Project(user_id=user_id, name=name)
    db.session.add(project)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing = Project.query.filter_by(user_id=user_id, name=name).first()
        if existing:
            return jsonify({"id": existing.id, "name": existing.name}), 200
        return jsonify({"message": "프로젝트 생성에 실패했습니다."}), 500

    return jsonify({"id": project.id, "name": project.name}), 201


@bp.patch("/api/projects/<int:project_id>")
def rename_project(project_id):
    user_id = get_user_id()
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    project = get_project(user_id, project_id)
    if not project:
        return jsonify({"message": "프로젝트를 찾을 수 없습니다."}), 404

    name = valid_name(request.get_json(silent=True) or {})
    if not name:
        return jsonify({"message": "프로젝트 이름은 1~100자여야 합니다."}), 400

    existing = Project.query.filter_by(user_id=user_id, name=name).first()
    if existing and existing.id != project.id:
        return jsonify({"message": "같은 이름의 프로젝트가 이미 있습니다."}), 409

    project.name = name

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "같은 이름의 프로젝트가 이미 있습니다."}), 409

    return jsonify({"id": project.id, "name": project.name}), 200


@bp.delete("/api/projects/<int:project_id>")
def delete_project(project_id):
    user_id = get_user_id()
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    project = get_project(user_id, project_id)
    if not project:
        return jsonify({"message": "프로젝트를 찾을 수 없습니다."}), 404

    data = request.get_json(silent=True) or {}
    delete_chats = data.get("delete_chats", False)

    if type(delete_chats) is not bool:
        return jsonify({"message": "삭제 옵션이 올바르지 않습니다."}), 400

    conversations = Conversation.query.filter_by(
        user_id=user_id,
        project_id=project.id,
    ).all()

    paths = []

    try:
        if delete_chats:
            conversation_ids = [item.id for item in conversations]

            if conversation_ids:
                attachments = Attachment.query.filter(
                    Attachment.conversation_id.in_(conversation_ids)
                ).all()

                paths = [
                    os.path.join(media_storage_dir(), attachment.file_path)
                    for attachment in attachments
                    if attachment.file_path
                    and attachment.file_path.startswith(
                        ("generated_", "uploaded_")
                    )
                ]

            for conversation in conversations:
                db.session.delete(conversation)
        else:
            for conversation in conversations:
                conversation.project_id = None

            db.session.flush()

        db.session.delete(project)
        db.session.commit()

    except Exception:
        db.session.rollback()
        current_app.logger.exception("프로젝트 삭제 오류")
        return jsonify({"message": "프로젝트 삭제에 실패했습니다."}), 500

    if delete_chats:
        try:
            cleanup_generated_files(paths)
        except Exception:
            current_app.logger.exception("프로젝트 첨부파일 정리 오류")

    return jsonify({
        "message": "프로젝트가 삭제되었습니다.",
        "deleted_chats": len(conversations) if delete_chats else 0,
    }), 200


@bp.patch("/api/chats/<int:conversation_id>/project")
def update_chat_project(conversation_id):
    user_id = get_user_id()
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    conversation = Conversation.query.filter_by(
        id=conversation_id,
        user_id=user_id,
    ).first()

    if not conversation:
        return jsonify({"message": "대화를 찾을 수 없습니다."}), 404

    data = request.get_json(silent=True) or {}
    project_id = data.get("project_id")

    if project_id is not None:
        if type(project_id) is not int:
            return jsonify({"message": "프로젝트 ID가 올바르지 않습니다."}), 400

        if not get_project(user_id, project_id):
            return jsonify({"message": "프로젝트를 찾을 수 없습니다."}), 404

    conversation.project_id = project_id
    db.session.commit()

    return jsonify({
        "conversation_id": conversation.id,
        "project_id": conversation.project_id,
    }), 200


@bp.patch("/api/chats/<int:conversation_id>/title")
def rename_chat(conversation_id):
    user_id = get_user_id()
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    conversation = Conversation.query.filter_by(
        id=conversation_id,
        user_id=user_id,
    ).first()

    if not conversation:
        return jsonify({"message": "대화를 찾을 수 없습니다."}), 404

    name = valid_name(request.get_json(silent=True) or {})
    if not name:
        return jsonify({"message": "대화 이름은 1~100자여야 합니다."}), 400

    conversation.title = name
    db.session.commit()

    return jsonify({
        "conversation_id": conversation.id,
        "title": conversation.title,
    }), 200
