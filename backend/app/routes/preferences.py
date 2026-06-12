"""
FoodieAI – POST /api/preferences  &  User upsert
Stores and retrieves user dietary preferences.
"""

import logging
from flask import Blueprint, request, jsonify
from marshmallow import ValidationError

from .. import db
from ..models import User
from ..schemas import preferences_schema, user_upsert_schema

logger = logging.getLogger(__name__)
preferences_bp = Blueprint("preferences", __name__)


@preferences_bp.route("/preferences", methods=["POST"])
def save_preferences():
    """
    Save or update a user's dietary preferences.

    Request body:
        {
            "user_id": "firebase-uid",
            "preferences": { ... }
        }
    """
    raw = request.get_json(silent=True)
    if not raw:
        return jsonify({"error": "Request body must be JSON."}), 400

    user_id = raw.get("user_id", "").strip()
    if not user_id:
        return jsonify({"error": "user_id is required."}), 400

    prefs_raw = raw.get("preferences", {})
    try:
        prefs = preferences_schema.load(prefs_raw)
    except ValidationError as err:
        return jsonify({"error": "Validation failed", "details": err.messages}), 422

    try:
        user = db.session.get(User, user_id)
        if not user:
            user = User(id=user_id, is_guest=True)
            db.session.add(user)

        user.preferences = prefs
        db.session.commit()
        logger.info("Preferences saved for user=%s", user_id)
        return jsonify({"message": "Preferences saved.", "preferences": user.preferences}), 200
    except Exception as exc:
        db.session.rollback()
        logger.error("Error saving preferences: %s", exc)
        return jsonify({"error": "Failed to save preferences."}), 500


@preferences_bp.route("/preferences/<string:user_id>", methods=["GET"])
def get_preferences(user_id: str):
    """Get stored preferences for a user."""
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"preferences": {}}), 200
    return jsonify({"preferences": user.preferences}), 200


@preferences_bp.route("/users", methods=["POST"])
def upsert_user():
    """
    Create or update a user record (called after Firebase login).

    Request body matches UserUpsertSchema.
    """
    raw = request.get_json(silent=True)
    if not raw:
        return jsonify({"error": "Request body must be JSON."}), 400

    try:
        data = user_upsert_schema.load(raw)
    except ValidationError as err:
        return jsonify({"error": "Validation failed", "details": err.messages}), 422

    user_id: str = data["id"]

    try:
        user = db.session.get(User, user_id)
        if not user:
            user = User(id=user_id)
            db.session.add(user)

        user.email = data.get("email")
        user.display_name = data.get("display_name")
        user.photo_url = data.get("photo_url")
        user.is_guest = data.get("is_guest", False)

        if data.get("preferences"):
            user.preferences = data["preferences"]

        db.session.commit()
        logger.info("User upserted: %s", user_id)
        return jsonify({"user": user.to_dict()}), 200
    except Exception as exc:
        db.session.rollback()
        logger.error("Error upserting user: %s", exc)
        return jsonify({"error": "Failed to save user."}), 500
