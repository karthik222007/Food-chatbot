"""
FoodieAI – SQLAlchemy ORM Models
Tables: Food, User, Favorite, ChatHistory
"""

import json
from datetime import datetime
from . import db


# ──────────────────────────────────────────────────────────────────────────────
# Food
# ──────────────────────────────────────────────────────────────────────────────

class Food(db.Model):
    __tablename__ = "foods"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, index=True)
    cuisine = db.Column(db.String(100), nullable=False, index=True)
    category = db.Column(db.String(100), nullable=False, index=True)  # breakfast/lunch/dinner/snack/dessert
    description = db.Column(db.Text, nullable=True)

    # Dietary flags
    vegetarian = db.Column(db.Boolean, default=False, nullable=False, index=True)
    vegan = db.Column(db.Boolean, default=False, nullable=False, index=True)
    gluten_free = db.Column(db.Boolean, default=False, nullable=False)
    jain = db.Column(db.Boolean, default=False, nullable=False)

    # Nutrition (per serving)
    calories = db.Column(db.Float, nullable=True)
    protein = db.Column(db.Float, nullable=True)   # grams
    carbs = db.Column(db.Float, nullable=True)     # grams
    fat = db.Column(db.Float, nullable=True)       # grams
    fiber = db.Column(db.Float, nullable=True)     # grams
    sodium = db.Column(db.Float, nullable=True)    # mg

    # Characteristics
    spice_level = db.Column(db.Integer, default=0, nullable=False)  # 0=none … 5=extreme
    preparation_time = db.Column(db.Integer, nullable=True)  # minutes
    average_cost = db.Column(db.Float, nullable=True)        # INR per serving
    serving_size = db.Column(db.String(50), nullable=True)   # e.g. "1 bowl (250g)"

    # JSON columns stored as text
    _ingredients = db.Column("ingredients", db.Text, nullable=True)
    _allergens = db.Column("allergens", db.Text, nullable=True)
    _tags = db.Column("tags", db.Text, nullable=True)

    # Scoring
    popularity_score = db.Column(db.Float, default=0.5, nullable=False)  # 0.0–1.0

    # Media
    image_url = db.Column(db.String(500), nullable=True)

    # Relationships
    favorites = db.relationship("Favorite", backref="food", lazy=True)

    # ── JSON property helpers ─────────────────────────────────────────────────

    @property
    def ingredients(self) -> list:
        return json.loads(self._ingredients) if self._ingredients else []

    @ingredients.setter
    def ingredients(self, value: list) -> None:
        self._ingredients = json.dumps(value or [])

    @property
    def allergens(self) -> list:
        return json.loads(self._allergens) if self._allergens else []

    @allergens.setter
    def allergens(self, value: list) -> None:
        self._allergens = json.dumps(value or [])

    @property
    def tags(self) -> list:
        return json.loads(self._tags) if self._tags else []

    @tags.setter
    def tags(self, value: list) -> None:
        self._tags = json.dumps(value or [])

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "cuisine": self.cuisine,
            "category": self.category,
            "description": self.description,
            "vegetarian": self.vegetarian,
            "vegan": self.vegan,
            "gluten_free": self.gluten_free,
            "jain": self.jain,
            "calories": self.calories,
            "protein": self.protein,
            "carbs": self.carbs,
            "fat": self.fat,
            "fiber": self.fiber,
            "sodium": self.sodium,
            "spice_level": self.spice_level,
            "preparation_time": self.preparation_time,
            "average_cost": self.average_cost,
            "serving_size": self.serving_size,
            "ingredients": self.ingredients,
            "allergens": self.allergens,
            "tags": self.tags,
            "popularity_score": self.popularity_score,
            "image_url": self.image_url,
        }

    def __repr__(self) -> str:
        return f"<Food {self.id}: {self.name}>"


# ──────────────────────────────────────────────────────────────────────────────
# User
# ──────────────────────────────────────────────────────────────────────────────

class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.String(128), primary_key=True)   # Firebase UID
    email = db.Column(db.String(255), unique=True, nullable=True)
    display_name = db.Column(db.String(255), nullable=True)
    photo_url = db.Column(db.String(500), nullable=True)
    is_guest = db.Column(db.Boolean, default=False, nullable=False)

    # Stored as JSON text
    _preferences = db.Column("preferences", db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    favorites = db.relationship(
        "Favorite", backref="user", lazy=True, cascade="all, delete-orphan"
    )
    chat_history = db.relationship(
        "ChatHistory", backref="user", lazy=True, cascade="all, delete-orphan"
    )

    @property
    def preferences(self) -> dict:
        return json.loads(self._preferences) if self._preferences else {}

    @preferences.setter
    def preferences(self, value: dict) -> None:
        self._preferences = json.dumps(value or {})

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "display_name": self.display_name,
            "photo_url": self.photo_url,
            "is_guest": self.is_guest,
            "preferences": self.preferences,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<User {self.id}: {self.email or 'guest'}>"


# ──────────────────────────────────────────────────────────────────────────────
# Favorite
# ──────────────────────────────────────────────────────────────────────────────

class Favorite(db.Model):
    __tablename__ = "favorites"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.String(128), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    food_id = db.Column(
        db.Integer, db.ForeignKey("foods.id", ondelete="CASCADE"), nullable=False
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint("user_id", "food_id", name="uq_user_food_favorite"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "food_id": self.food_id,
            "food": self.food.to_dict() if self.food else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<Favorite user={self.user_id} food={self.food_id}>"


# ──────────────────────────────────────────────────────────────────────────────
# ChatHistory
# ──────────────────────────────────────────────────────────────────────────────

class ChatHistory(db.Model):
    __tablename__ = "chat_history"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.String(128), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    session_id = db.Column(db.String(128), nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False)     # 'user' | 'assistant' | 'system'
    content = db.Column(db.Text, nullable=False)

    # Stores recommendations, filters applied, etc.
    _meta = db.Column("meta", db.Text, nullable=True)

    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    @property
    def meta(self) -> dict:
        return json.loads(self._meta) if self._meta else {}

    @meta.setter
    def meta(self, value: dict) -> None:
        self._meta = json.dumps(value or {})

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "session_id": self.session_id,
            "role": self.role,
            "content": self.content,
            "meta": self.meta,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }

    def __repr__(self) -> str:
        return f"<ChatHistory session={self.session_id} role={self.role}>"
