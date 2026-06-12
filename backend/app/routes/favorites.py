"""
FoodieAI – Favorites Routes
GET /api/favorites  – list user's favorites
POST /api/favorites  – add a favorite
DELETE /api/favorites/<id>  – remove a favorite
"""

import logging
from flask import Blueprint, request, jsonify
from marshmallow import ValidationError
from sqlalchemy.exc import IntegrityError

from .. import db
from ..models import Favorite, Food, User
from ..schemas import favorite_create_schema

logger = logging.getLogger(__name__)
favorites_bp = Blueprint("favorites", __name__)


def _ensure_user(user_id: str) -> User:
    """Return existing User or create a guest placeholder."""
    user = db.session.get(User, user_id)
    if not user:
        user = User(id=user_id, is_guest=True)
        db.session.add(user)
        db.session.commit()
    return user


@favorites_bp.route("/favorites", methods=["GET"])
def get_favorites():
    """
    Get all favorites for a user.

    Query params:
        user_id (required)
    """
    user_id = request.args.get("user_id", "").strip()
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    favorites = (
        db.session.query(Favorite)
        .filter(Favorite.user_id == user_id)
        .order_by(Favorite.created_at.desc())
        .all()
    )
    return jsonify({"favorites": [f.to_dict() for f in favorites]}), 200


@favorites_bp.route("/favorites", methods=["POST"])
def add_favorite():
    """
    Add a food to user's favorites.

    Request body: { "user_id": "...", "food_id": 42 }
    """
    raw = request.get_json(silent=True)
    if not raw:
        return jsonify({"error": "Request body must be JSON."}), 400

    try:
        data = favorite_create_schema.load(raw)
    except ValidationError as err:
        return jsonify({"error": "Validation failed", "details": err.messages}), 422

    user_id: str = data["user_id"]
    food_id: int = data["food_id"]

    # Verify food exists
    food = db.session.get(Food, food_id)
    if not food:
        return jsonify({"error": f"Food with id {food_id} not found."}), 404

    _ensure_user(user_id)

    try:
        favorite = Favorite(user_id=user_id, food_id=food_id)
        db.session.add(favorite)
        db.session.commit()
        logger.info("Favorite added: user=%s food=%s", user_id, food_id)
        return jsonify({"favorite": favorite.to_dict(), "message": "Added to favorites!"}), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "This food is already in your favorites."}), 409
    except Exception as exc:
        db.session.rollback()
        logger.error("Error adding favorite: %s", exc)
        return jsonify({"error": "Failed to add favorite."}), 500


@favorites_bp.route("/favorites/<int:favorite_id>", methods=["DELETE"])
def remove_favorite(favorite_id: int):
    """
    Remove a favorite by its ID.

    Query params:
        user_id (required — ownership check)
    """
    user_id = request.args.get("user_id", "").strip()
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    favorite = db.session.get(Favorite, favorite_id)
    if not favorite:
        return jsonify({"error": "Favorite not found."}), 404

    # Ownership check
    if favorite.user_id != user_id:
        return jsonify({"error": "You can only remove your own favorites."}), 403

    try:
        db.session.delete(favorite)
        db.session.commit()
        logger.info("Favorite removed: id=%s user=%s", favorite_id, user_id)
        return jsonify({"message": "Removed from favorites."}), 200
    except Exception as exc:
        db.session.rollback()
        logger.error("Error removing favorite: %s", exc)
        return jsonify({"error": "Failed to remove favorite."}), 500
