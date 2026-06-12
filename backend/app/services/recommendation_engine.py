"""
FoodieAI – Recommendation Engine (3-Phase System)

Phase 1: SafetyFilter  – hard exclusions (allergies, restrictions, budget)
Phase 2: Intelligent Ranking – weighted scoring
Phase 3: AI Explanation – handled by ai_service.py (receives ranked results)
"""

import logging
import re
from typing import Optional, List, Dict, Tuple

from .. import db
from ..models import Food
from .safety_filter import SafetyFilter

logger = logging.getLogger(__name__)

# ── Intent keyword maps ───────────────────────────────────────────────────────
SPICE_KEYWORDS = {
    "spicy": (3, 5),
    "hot": (3, 5),
    "fiery": (4, 5),
    "mild": (0, 2),
    "not spicy": (0, 1),
    "non-spicy": (0, 1),
}

CUISINE_KEYWORDS = {
    "indian": "Indian",
    "andhra": "Andhra",
    "south indian": "South Indian",
    "chinese": "Chinese",
    "italian": "Italian",
    "mexican": "Mexican",
    "thai": "Thai",
    "mediterranean": "Mediterranean",
    "continental": "Continental",
    "american": "American",
}

MEAL_KEYWORDS = {
    "breakfast": "breakfast",
    "lunch": "lunch",
    "dinner": "dinner",
    "snack": "snack",
    "dessert": "dessert",
    "sweet": "dessert",
}

DIET_KEYWORDS = {
    "vegan": "vegan",
    "vegetarian": "vegetarian",
    "veg": "vegetarian",
    "non-veg": "non_vegetarian",
    "non veg": "non_vegetarian",
    "chicken": "non_vegetarian",
    "meat": "non_vegetarian",
    "egg": "contains_egg",
}

HEALTH_KEYWORDS = {
    "weight loss": "weight_loss",
    "lose weight": "weight_loss",
    "low calorie": "weight_loss",
    "high protein": "muscle_gain",
    "muscle": "muscle_gain",
    "protein": "muscle_gain",
    "healthy": "maintenance",
    "diabetic": "diabetic_friendly",
    "heart": "heart_healthy",
}

BUDGET_PATTERNS = [
    r"under\s*[₹rs\.]*\s*(\d+)",
    r"below\s*[₹rs\.]*\s*(\d+)",
    r"less than\s*[₹rs\.]*\s*(\d+)",
    r"[₹rs\.]*\s*(\d+)\s*(?:rupees?|rs)",
    r"budget\s*(?:of|is)?\s*[₹rs\.]*\s*(\d+)",
    r"(\d+)\s*(?:rupees?|rs)",
]

INGREDIENT_PATTERNS = [
    r"(?:i have|using|with|only)\s+([\w\s,]+?)(?:\s+and\s+[\w\s]+)?(?:\.|$)",
    r"(?:ingredients?(?:\s+(?:like|are|include))?)\s*[:\-]?\s*([\w\s,]+)",
]


class RecommendationEngine:
    """
    Orchestrates the 3-phase food recommendation pipeline.
    """

    def __init__(self):
        pass

    def get_recommendations(
        self,
        user_message: str,
        preferences: Optional[Dict] = None,
        conversation_history: Optional[List] = None,
        limit: int = 5,
    ) -> List[Dict]:
        """
        Main entry point. Returns a list of ranked food dicts.

        Args:
            user_message:         Latest user message.
            preferences:          Stored user preferences (dietary, budget, etc.).
            conversation_history: Prior messages in this session.
            limit:                Max recommendations to return.

        Returns:
            List of food dicts (already serialised via .to_dict()).
        """
        preferences = preferences or {}
        conversation_history = conversation_history or []

        # Check if query is conversational
        from .recipe_api_service import CONVERSATIONAL_PHRASES
        q_clean = user_message.strip("?,.!-()\"'").lower()
        if q_clean in CONVERSATIONAL_PHRASES or any(q_clean == p for p in CONVERSATIONAL_PHRASES):
            logger.info("Conversational query in get_recommendations. Skipping search.")
            return []

        # ── Parse intent from message ──────────────────────────────────────────
        intent = self._parse_intent(user_message, conversation_history)
        logger.info("Intent parsed: %s", intent)

        # Merge intent with stored preferences (intent overrides stored where explicit)
        merged_prefs = self._merge_preferences(preferences, intent)

        # ── Fetch all foods ────────────────────────────────────────────────────
        all_foods = []
        try:
            from flask import current_app
            from .recipe_api_service import RecipeAPIService
            
            spoonacular_key = current_app.config.get("SPOONACULAR_API_KEY", "")
            api_service = RecipeAPIService(spoonacular_key)
            all_foods = api_service.search_recipes(
                query=user_message,
                preferences=merged_prefs,
                limit=limit * 3
            )
        except Exception as exc:
            logger.error("Failed to query external recipe APIs: %s", exc)

        # Fallback to local database if API returned no results
        if not all_foods:
            logger.info("Falling back to local SQLite database.")
            all_foods = self._fetch_all_foods()

        if not all_foods:
            logger.warning("No foods available from APIs or database!")
            return []

        # ── Phase 1: Safety Filter ─────────────────────────────────────────────
        safe_foods = SafetyFilter(merged_prefs).filter(all_foods)
        if not safe_foods:
            logger.info("No foods passed safety filter for prefs: %s", merged_prefs)
            return []

        # ── Phase 2: Rank ──────────────────────────────────────────────────────
        ranked = self._rank(safe_foods, merged_prefs, intent, conversation_history)

        # Return top N
        return ranked[:limit]

    # ── Intent Parsing ─────────────────────────────────────────────────────────

    def _parse_intent(self, message: str, history: List) -> Dict:
        """Extract structured intent from natural language."""
        msg = message.lower()
        intent: dict = {}

        # Combine recent history for context
        recent_context = " ".join(
            m.get("content", "") for m in history[-6:] if isinstance(m, dict)
        ).lower()
        full_text = f"{recent_context} {msg}"

        # Cuisine
        for kw, cuisine in CUISINE_KEYWORDS.items():
            if kw in full_text:
                intent["cuisine"] = cuisine
                break

        # Meal type
        for kw, meal in MEAL_KEYWORDS.items():
            if kw in full_text:
                intent["meal_type"] = meal
                break

        # Dietary
        if "vegan" in full_text:
            intent["vegan"] = True
            intent["vegetarian"] = True
        elif any(kw in full_text for kw in ["vegetarian", "veg ", " veg"]):
            intent["vegetarian"] = True
        if "non-veg" in full_text or "non veg" in full_text or "chicken" in full_text or "meat" in full_text:
            intent["non_vegetarian"] = True

        # Spice
        for kw, (min_s, max_s) in SPICE_KEYWORDS.items():
            if kw in full_text:
                intent["spice_min"] = min_s
                intent["spice_max"] = max_s
                break

        # Budget
        for pattern in BUDGET_PATTERNS:
            match = re.search(pattern, full_text)
            if match:
                intent["budget_max"] = float(match.group(1))
                break

        # Health goals
        for kw, goal in HEALTH_KEYWORDS.items():
            if kw in full_text:
                intent["health_goal"] = goal
                break

        # Ingredients
        for pattern in INGREDIENT_PATTERNS:
            match = re.search(pattern, full_text)
            if match:
                raw = match.group(1)
                items = [i.strip() for i in re.split(r"[,\s]+and\s+|,", raw) if i.strip()]
                if items:
                    intent["available_ingredients"] = items
                break

        intent["_query"] = message
        return intent

    def _merge_preferences(self, stored: Dict, intent: Dict) -> Dict:
        """Merge stored prefs with session intent. Intent wins on conflicts."""
        merged = dict(stored)

        if intent.get("vegan"):
            merged["vegan"] = True
            merged["vegetarian"] = True
        if intent.get("vegetarian") and not merged.get("vegan"):
            merged["vegetarian"] = True
        if intent.get("non_vegetarian"):
            merged["vegetarian"] = False
            merged["vegan"] = False
            merged["non_vegetarian"] = True

        if intent.get("budget_max") is not None:
            merged["budget_max"] = intent["budget_max"]

        if intent.get("health_goal"):
            merged["health_goal"] = intent["health_goal"]

        if intent.get("cuisine"):
            # Add to cuisine preferences
            existing = merged.get("cuisine_preferences", [])
            if intent["cuisine"] not in existing:
                existing = [intent["cuisine"]]
            merged["cuisine_preferences"] = existing

        if intent.get("meal_type"):
            merged["meal_type_preferences"] = [intent["meal_type"]]

        if intent.get("spice_max") is not None:
            merged["spice_preference"] = intent["spice_max"]

        merged["_intent"] = intent  # carry intent forward for ranking
        return merged

    # ── Database Fetch ─────────────────────────────────────────────────────────

    def _fetch_all_foods(self) -> List[Dict]:
        """Fetch all foods from DB and serialise."""
        try:
            foods = db.session.query(Food).all()
            return [f.to_dict() for f in foods]
        except Exception as exc:
            logger.error("Error fetching foods: %s", exc)
            return []

    # ── Phase 2: Ranking ───────────────────────────────────────────────────────

    def _rank(
        self,
        foods: List[Dict],
        prefs: Dict,
        intent: Dict,
        conversation_history: Optional[List] = None,
    ) -> List[Dict]:
        """
        Score each food on multiple dimensions. Higher score = better match.
        Formal weighted ranking model out of 100 points.
        """
        health_goal = prefs.get("health_goal", "none")
        spice_pref = prefs.get("spice_preference")
        budget_max = prefs.get("budget_max")
        query = intent.get("_query", "").lower()

        # Extract stop words and query tokens
        stop_words = {
            "i", "want", "some", "something", "any", "please", "food", "dish", "dishes", "meal", "meals", "eat", "crave", "craving",
            "with", "under", "below", "less", "than", "budget", "of", "and", "or", "in", "for", "to", "a", "an", "the", "about",
            "find", "recommend", "suggest", "me", "show", "give", "get", "hungry", "like", "order"
        }
        tokens = []
        for word in query.split():
            clean = word.strip("?,.!-()\"'").lower()
            if clean and clean not in stop_words and len(clean) > 1:
                tokens.append(clean)

        # ── Setup History Parsing ─────────────────────────────────────────────
        conversation_history = conversation_history or []
        assistant_messages = [
            m for m in conversation_history
            if isinstance(m, dict) and m.get("role") == "assistant"
        ]
        last_4_assistant = assistant_messages[-4:]

        scored = []
        for food in foods:
            food_name = food.get("name", "").lower().strip()

            # ── 1. Query Match (Max 40 points) ────────────────────────────────
            query_match_score = 0.0
            clean_query = query.strip()

            if clean_query and clean_query == food_name:
                query_match_score = 40.0
            elif clean_query and (clean_query in food_name or food_name in clean_query):
                query_match_score = max(query_match_score, 25.0)
            else:
                token_score = 0.0
                food_ingredients = [i.lower() for i in food.get("ingredients", [])]
                food_tags = [t.lower() for t in food.get("tags", [])]
                food_cuisine = food.get("cuisine", "").lower()
                food_category = food.get("category", "").lower()
                food_desc = food.get("description", "").lower()

                for token in tokens:
                    # Food Name Match
                    if token == food_name or f" {token} " in f" {food_name} ":
                        token_score += 40.0
                    elif token in food_name:
                        token_score += 25.0

                    # Ingredients Match
                    for ing in food_ingredients:
                        if token in ing:
                            token_score += 15.0
                            break  # limit once per token

                    # Tags Match
                    tag_match = False
                    for tag in food_tags:
                        if token in tag:
                            token_score += 10.0
                            tag_match = True
                            break

                    # Cuisine/Category/Description Match
                    if not tag_match:
                        if token in food_cuisine or token in food_category or token in food_desc:
                            token_score += 10.0

                query_match_score = max(query_match_score, token_score)

            query_match_score = min(query_match_score, 40.0)

            # ── 2. User Preferences (Max 25 points) ───────────────────────────
            pref_score = 0.0

            # Cuisine Preference (+10 points)
            cuisine_match = False
            food_cuisine = food.get("cuisine", "").lower()
            if intent.get("cuisine") and intent["cuisine"].lower() in food_cuisine:
                cuisine_match = True
            for pref_cuisine in prefs.get("cuisine_preferences", []):
                if pref_cuisine.lower() in food_cuisine:
                    cuisine_match = True
                    break
            if cuisine_match:
                pref_score += 10.0

            # Spice Preference (+5 points exact, +2 points below)
            if spice_pref is not None:
                spice_level = food.get("spice_level", 0)
                if spice_level == spice_pref:
                    pref_score += 5.0
                elif spice_level < spice_pref:
                    pref_score += 2.0

            # Budget Proximity (+10 points within 80%, +5 points within 100%)
            cost = food.get("average_cost")
            if budget_max and cost:
                ratio = cost / budget_max
                if ratio <= 0.8:
                    pref_score += 10.0
                elif ratio <= 1.0:
                    pref_score += 5.0

            pref_score = min(pref_score, 25.0)

            # ── 3. Popularity (Max 15 points) ────────────────────────────────
            pop_val = food.get("popularity_score", 0.5)
            if pop_val is None:
                pop_val = 0.5
            pop_val = min(max(pop_val, 0.0), 1.0)
            popularity_score = pop_val * 15.0

            # ── 4. Nutrition Alignment (Max 10 points) ───────────────────────
            nutrition_score = 0.0
            calories = food.get("calories", 0) or 0
            protein = food.get("protein", 0) or 0
            carbs = food.get("carbs", 0) or 0
            fat = food.get("fat", 0) or 0
            fiber = food.get("fiber", 0) or 0

            if health_goal == "weight_loss":
                if calories < 350:
                    nutrition_score += 10.0
                elif calories < 500:
                    nutrition_score += 6.0
                nutrition_score += fiber * 2.0
            elif health_goal == "muscle_gain":
                if protein > 20:
                    nutrition_score += 10.0
                elif protein > 15:
                    nutrition_score += 6.0
            elif health_goal == "diabetic_friendly":
                if carbs < 20:
                    nutrition_score += 10.0
                elif carbs < 40:
                    nutrition_score += 6.0
                nutrition_score += fiber * 2.0
            elif health_goal == "heart_healthy":
                if fat < 6:
                    nutrition_score += 10.0
                elif fat < 12:
                    nutrition_score += 6.0
                nutrition_score += fiber * 2.0
            else:
                nutrition_score = 5.0

            nutrition_score = min(max(nutrition_score, 0.0), 10.0)

            # ── 5. History / Context (Max 10 points) ──────────────────────────
            history_score = 10.0
            recommended_recently = False
            for msg in last_4_assistant:
                content = msg.get("content", "").lower()
                if food_name in content:
                    recommended_recently = True
                    break

            if recommended_recently:
                history_score -= 5.0

            # ── Total Score Calculation ───────────────────────────────────────
            total_score = (
                query_match_score
                + pref_score
                + popularity_score
                + nutrition_score
                + history_score
            )
            
            # Log scoring components for debugging
            logger.debug(
                "Dish: %s | Total: %.2f | QMatch: %.2f, Pref: %.2f, Pop: %.2f, Nutri: %.2f, Hist: %.2f",
                food.get("name"),
                total_score,
                query_match_score,
                pref_score,
                popularity_score,
                nutrition_score,
                history_score
            )

            scored.append((total_score, food))

        # Sort descending by score, resolve ties with popularity
        scored.sort(key=lambda x: (x[0], x[1].get("popularity_score", 0.5)), reverse=True)
        return [food for _, food in scored]
