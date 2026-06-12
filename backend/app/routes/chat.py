"""
FoodieAI – POST /api/chat
The primary endpoint. Handles conversation, calls recommendation engine,
calls AI service, persists history.
"""

import logging
import uuid
from typing import Optional
from flask import Blueprint, request, jsonify, current_app, Response, stream_with_context
from marshmallow import ValidationError

from .. import db, limiter
from ..models import ChatHistory, User
from ..schemas import chat_message_schema
from ..services.recommendation_service import RecommendationService
from ..services.ai_explanation_service import AIExplanationService

logger = logging.getLogger(__name__)
chat_bp = Blueprint("chat", __name__)


# ── Helper: upsert guest user ─────────────────────────────────────────────────

def _ensure_user(user_id: Optional[str], session_id: str) -> Optional[str]:
    """Return user_id if it exists in DB, else return None (guest)."""
    if not user_id:
        return None
    user = db.session.get(User, user_id)
    if not user:
        # Create a guest/anonymous placeholder so foreign key is satisfied
        user = User(id=user_id, is_guest=True)
        db.session.add(user)
        db.session.commit()
    return user_id


# ── Helper: persist chat message ──────────────────────────────────────────────

def _save_message(user_id: Optional[str], session_id: str, role: str, content: str, meta: Optional[dict] = None) -> None:
    try:
        entry = ChatHistory(
            user_id=user_id,
            session_id=session_id,
            role=role,
            content=content,
        )
        if meta:
            entry.meta = meta
        db.session.add(entry)
        db.session.commit()
    except Exception as exc:
        logger.error("Failed to persist chat message: %s", exc)
        db.session.rollback()


# ── POST /api/chat ─────────────────────────────────────────────────────────────

@chat_bp.route("/chat", methods=["POST"])
@limiter.limit(lambda: current_app.config.get("RATELIMIT_CHAT", "30 per minute"))
def chat():
    """
    Process a user chat message.

    Request body:
        {
            "message": "I want something spicy and vegetarian",
            "session_id": "uuid-string",
            "user_id": "firebase-uid | null",
            "preferences": { ... },
            "conversation_history": [ {"role": "user", "content": "..."}, ... ]
        }

    Response:
        {
            "reply": "AI-generated response text",
            "recommendations": [ <Food dict>, ... ],
            "session_id": "...",
            "mode": "ai | fallback"
        }
    """
    raw = request.get_json(silent=True)
    if not raw:
        return jsonify({"error": "Request body must be JSON."}), 400

    # ── Validate ──────────────────────────────────────────────────────────────
    try:
        data = chat_message_schema.load(raw)
    except ValidationError as err:
        logger.warning("Chat validation error: %s", err.messages)
        return jsonify({"error": "Validation failed", "details": err.messages}), 422

    message: str = data["message"]
    session_id: str = data["session_id"]
    user_id: Optional[str] = data.get("user_id")
    preferences: dict = data.get("preferences") or {}
    conversation_history: list = data.get("conversation_history", [])

    logger.info(
        "Chat request | session=%s user=%s msg_len=%d",
        session_id,
        user_id or "guest",
        len(message),
    )

    # ── Ensure user exists (FK safety) ────────────────────────────────────────
    db_user_id = _ensure_user(user_id, session_id)

    # ── Persist user message ──────────────────────────────────────────────────
    _save_message(db_user_id, session_id, "user", message)

    try:
        # ── Recommendation Service ───────────────────────────────────────────
        rec_service = RecommendationService()
        recommendations = rec_service.get_recommendations(
            user_message=message,
            preferences=preferences,
            conversation_history=conversation_history,
            limit=5,
        )

        # ── AI Explanation Service ───────────────────────────────────────────
        explanation_service = AIExplanationService(api_key=current_app.config.get("GROQ_API_KEY", ""))
        ai_response = explanation_service.generate_explanation(
            user_message=message,
            recommendations=recommendations,
            conversation_history=conversation_history,
            preferences=preferences,
        )

        reply_text: str = ai_response.get("reply", "")
        mode: str = ai_response.get("mode", "ai")

        # ── Persist assistant reply ───────────────────────────────────────────
        _save_message(
            db_user_id,
            session_id,
            "assistant",
            reply_text,
            meta={"recommendations": [r["id"] for r in recommendations], "mode": mode},
        )

        return jsonify(
            {
                "reply": reply_text,
                "recommendations": recommendations,
                "session_id": session_id,
                "mode": mode,
            }
        ), 200

    except Exception as exc:
        logger.error("Chat endpoint error: %s", exc, exc_info=True)
        fallback_reply = (
            "I'm having trouble connecting to my AI brain right now. "
            "Let me still try to help you — could you tell me more about what you're craving?"
        )
        _save_message(db_user_id, session_id, "assistant", fallback_reply, meta={"mode": "error"})
        return jsonify(
            {
                "reply": fallback_reply,
                "recommendations": [],
                "session_id": session_id,
                "mode": "error",
            }
        ), 200  # 200 so the frontend can display the fallback gracefully
