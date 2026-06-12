"""
FoodieAI – GET /api/foods
Browse foods with filtering, search, and pagination.
"""

import logging
from flask import Blueprint, request, jsonify
from marshmallow import ValidationError
from sqlalchemy import or_

from .. import db
from ..models import Food
from ..schemas import food_query_schema

logger = logging.getLogger(__name__)
foods_bp = Blueprint("foods", __name__)


@foods_bp.route("/foods", methods=["GET"])
def get_foods():
    """
    Fetch foods with optional filters.

    Query params:
        cuisine, category, vegetarian, vegan, gluten_free,
        max_calories, max_cost, spice_level, search,
        page, per_page, sort_by
    """
    try:
        params = food_query_schema.load(request.args.to_dict())
    except ValidationError as err:
        return jsonify({"error": "Invalid query parameters", "details": err.messages}), 422

    query = db.session.query(Food)

    # ── Filters ───────────────────────────────────────────────────────────────
    if params.get("cuisine"):
        query = query.filter(Food.cuisine.ilike(f"%{params['cuisine']}%"))

    if params.get("category") and params["category"] != "all":
        query = query.filter(Food.category == params["category"])

    if params.get("vegetarian") is not None:
        query = query.filter(Food.vegetarian == params["vegetarian"])

    if params.get("vegan") is not None:
        query = query.filter(Food.vegan == params["vegan"])

    if params.get("gluten_free") is not None:
        query = query.filter(Food.gluten_free == params["gluten_free"])

    if params.get("max_calories") is not None:
        query = query.filter(Food.calories <= params["max_calories"])

    if params.get("max_cost") is not None:
        query = query.filter(Food.average_cost <= params["max_cost"])

    if params.get("spice_level") is not None:
        query = query.filter(Food.spice_level <= params["spice_level"])

    if params.get("search"):
        term = f"%{params['search']}%"
        query = query.filter(
            or_(Food.name.ilike(term), Food.description.ilike(term), Food.cuisine.ilike(term))
        )

    # ── Sorting ───────────────────────────────────────────────────────────────
    sort_map = {
        "popularity": Food.popularity_score.desc(),
        "calories": Food.calories.asc(),
        "cost": Food.average_cost.asc(),
        "name": Food.name.asc(),
    }
    sort_col = sort_map.get(params.get("sort_by", "popularity"), Food.popularity_score.desc())
    query = query.order_by(sort_col)

    # ── Pagination ────────────────────────────────────────────────────────────
    page = params.get("page", 1)
    per_page = params.get("per_page", 20)
    total = query.count()
    foods = query.offset((page - 1) * per_page).limit(per_page).all()

    return jsonify(
        {
            "foods": [f.to_dict() for f in foods],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "pages": (total + per_page - 1) // per_page,
            },
        }
    ), 200


@foods_bp.route("/foods/<int:food_id>", methods=["GET"])
def get_food(food_id: int):
    """Fetch a single food item by ID."""
    food = db.session.get(Food, food_id)
    if not food:
        return jsonify({"error": "Food not found"}), 404
    return jsonify(food.to_dict()), 200
