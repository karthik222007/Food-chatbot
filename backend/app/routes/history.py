"""
FoodieAI – GET /api/history
Returns paginated chat history for a user or session.
"""

import logging
from flask import Blueprint, request, jsonify
from marshmallow import ValidationError

from .. import db
from ..models import ChatHistory
from ..schemas import history_query_schema

logger = logging.getLogger(__name__)
history_bp = Blueprint("history", __name__)


@history_bp.route("/history", methods=["GET"])
def get_history():
    """
    Retrieve chat history.

    Query params (at least one required):
        user_id    – fetch all sessions for a user
        session_id – fetch one session
        page, per_page – pagination
    """
    try:
        params = history_query_schema.load(request.args.to_dict())
    except ValidationError as err:
        return jsonify({"error": "Invalid query parameters", "details": err.messages}), 422

    user_id = params.get("user_id")
    session_id = params.get("session_id")

    if not user_id and not session_id:
        return jsonify({"error": "Provide at least user_id or session_id."}), 400

    query = db.session.query(ChatHistory)

    if user_id:
        query = query.filter(ChatHistory.user_id == user_id)
    if session_id:
        query = query.filter(ChatHistory.session_id == session_id)

    query = query.order_by(ChatHistory.timestamp.asc())

    page = params.get("page", 1)
    per_page = params.get("per_page", 50)
    total = query.count()
    messages = query.offset((page - 1) * per_page).limit(per_page).all()

    return jsonify(
        {
            "history": [m.to_dict() for m in messages],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "pages": (total + per_page - 1) // per_page,
            },
        }
    ), 200


@history_bp.route("/history/sessions", methods=["GET"])
def get_sessions():
    """
    Return distinct session IDs for a user (for conversation sidebar).

    Query params:
        user_id (required)
    """
    user_id = request.args.get("user_id", "").strip()
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    # Get one message per session to use as preview
    from sqlalchemy import func
    sessions = (
        db.session.query(
            ChatHistory.session_id,
            func.min(ChatHistory.timestamp).label("started_at"),
            func.max(ChatHistory.timestamp).label("last_at"),
            func.count(ChatHistory.id).label("message_count"),
        )
        .filter(ChatHistory.user_id == user_id)
        .group_by(ChatHistory.session_id)
        .order_by(func.max(ChatHistory.timestamp).desc())
        .limit(50)
        .all()
    )

    result = [
        {
            "session_id": s.session_id,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "last_at": s.last_at.isoformat() if s.last_at else None,
            "message_count": s.message_count,
        }
        for s in sessions
    ]

    return jsonify({"sessions": result}), 200
