"""
FoodieAI – Marshmallow Validation Schemas
All request/response validation happens here.
"""

from marshmallow import Schema, fields, validate, validates, ValidationError, pre_load
import re


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _strip_html(value: str) -> str:
    """Remove HTML tags to prevent XSS."""
    return re.sub(r"<[^>]+>", "", value).strip()


# ──────────────────────────────────────────────────────────────────────────────
# User Preferences Schema
# ──────────────────────────────────────────────────────────────────────────────

class PreferencesSchema(Schema):
    dietary_restrictions = fields.List(
        fields.Str(validate=validate.Length(max=50)),
        load_default=[],
    )
    allergies = fields.List(
        fields.Str(validate=validate.Length(max=50)),
        load_default=[],
    )
    cuisine_preferences = fields.List(
        fields.Str(validate=validate.Length(max=50)),
        load_default=[],
    )
    vegetarian = fields.Bool(load_default=False)
    vegan = fields.Bool(load_default=False)
    gluten_free = fields.Bool(load_default=False)
    jain = fields.Bool(load_default=False)
    budget_min = fields.Float(validate=validate.Range(min=0, max=10000), load_default=None, allow_none=True)
    budget_max = fields.Float(validate=validate.Range(min=0, max=10000), load_default=None, allow_none=True)
    calorie_min = fields.Float(validate=validate.Range(min=0, max=5000), load_default=None, allow_none=True)
    calorie_max = fields.Float(validate=validate.Range(min=0, max=5000), load_default=None, allow_none=True)
    spice_preference = fields.Int(
        validate=validate.Range(min=0, max=5), load_default=None, allow_none=True
    )
    health_goal = fields.Str(
        validate=validate.OneOf(
            ["weight_loss", "muscle_gain", "maintenance", "heart_healthy", "diabetic_friendly", "none"]
        ),
        load_default="none",
    )
    meal_type_preferences = fields.List(
        fields.Str(validate=validate.OneOf(["breakfast", "lunch", "dinner", "snack", "dessert"])),
        load_default=[],
    )


# ──────────────────────────────────────────────────────────────────────────────
# Chat Request Schema
# ──────────────────────────────────────────────────────────────────────────────

class ChatMessageSchema(Schema):
    message = fields.Str(
        required=True,
        validate=validate.Length(min=1, max=2000),
    )
    session_id = fields.Str(
        required=True,
        validate=validate.Length(min=1, max=128),
    )
    user_id = fields.Str(
        validate=validate.Length(max=128),
        load_default=None,
        allow_none=True,
    )
    preferences = fields.Nested(PreferencesSchema, load_default=None, allow_none=True)
    conversation_history = fields.List(
        fields.Dict(),
        load_default=[],
        validate=validate.Length(max=50),
    )

    @pre_load
    def sanitize_message(self, data, **kwargs):
        if "message" in data and isinstance(data["message"], str):
            data["message"] = _strip_html(data["message"])
        return data

    @validates("message")
    def validate_message_content(self, value):
        if not value or not value.strip():
            raise ValidationError("Message cannot be empty or whitespace only.")
        # Basic injection check
        suspicious = ["<script", "javascript:", "data:", "vbscript:"]
        lower = value.lower()
        for pattern in suspicious:
            if pattern in lower:
                raise ValidationError("Invalid characters in message.")


# ──────────────────────────────────────────────────────────────────────────────
# Food Query Schema (for GET /foods)
# ──────────────────────────────────────────────────────────────────────────────

class FoodQuerySchema(Schema):
    cuisine = fields.Str(validate=validate.Length(max=100), load_default=None, allow_none=True)
    category = fields.Str(
        validate=validate.OneOf(
            ["breakfast", "lunch", "dinner", "snack", "dessert", "all"]
        ),
        load_default="all",
    )
    vegetarian = fields.Bool(load_default=None, allow_none=True)
    vegan = fields.Bool(load_default=None, allow_none=True)
    gluten_free = fields.Bool(load_default=None, allow_none=True)
    max_calories = fields.Float(
        validate=validate.Range(min=0, max=5000), load_default=None, allow_none=True
    )
    max_cost = fields.Float(
        validate=validate.Range(min=0, max=10000), load_default=None, allow_none=True
    )
    spice_level = fields.Int(
        validate=validate.Range(min=0, max=5), load_default=None, allow_none=True
    )
    search = fields.Str(validate=validate.Length(max=200), load_default=None, allow_none=True)
    page = fields.Int(validate=validate.Range(min=1), load_default=1)
    per_page = fields.Int(validate=validate.Range(min=1, max=100), load_default=20)
    sort_by = fields.Str(
        validate=validate.OneOf(["popularity", "calories", "cost", "name"]),
        load_default="popularity",
    )


# ──────────────────────────────────────────────────────────────────────────────
# User Upsert Schema
# ──────────────────────────────────────────────────────────────────────────────

class UserUpsertSchema(Schema):
    id = fields.Str(required=True, validate=validate.Length(min=1, max=128))
    email = fields.Email(load_default=None, allow_none=True)
    display_name = fields.Str(validate=validate.Length(max=255), load_default=None, allow_none=True)
    photo_url = fields.Url(load_default=None, allow_none=True)
    is_guest = fields.Bool(load_default=False)
    preferences = fields.Nested(PreferencesSchema, load_default=None, allow_none=True)


# ──────────────────────────────────────────────────────────────────────────────
# Favorite Schema
# ──────────────────────────────────────────────────────────────────────────────

class FavoriteCreateSchema(Schema):
    user_id = fields.Str(required=True, validate=validate.Length(min=1, max=128))
    food_id = fields.Int(required=True, validate=validate.Range(min=1))


# ──────────────────────────────────────────────────────────────────────────────
# History Query Schema
# ──────────────────────────────────────────────────────────────────────────────

class HistoryQuerySchema(Schema):
    user_id = fields.Str(load_default=None, allow_none=True)
    session_id = fields.Str(load_default=None, allow_none=True)
    page = fields.Int(validate=validate.Range(min=1), load_default=1)
    per_page = fields.Int(validate=validate.Range(min=1, max=100), load_default=20)


# Schema singletons (reused across requests)
preferences_schema = PreferencesSchema()
chat_message_schema = ChatMessageSchema()
food_query_schema = FoodQuerySchema()
user_upsert_schema = UserUpsertSchema()
favorite_create_schema = FavoriteCreateSchema()
history_query_schema = HistoryQuerySchema()
