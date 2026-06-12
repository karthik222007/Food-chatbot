"""
FoodieAI – Intent Parser (Phase 2)
Extracts structured filters (dish name, cuisine, diet, budget, meal type, health goals)
from natural language queries.
"""

import logging
import re
from typing import List, Dict, Tuple

logger = logging.getLogger(__name__)

# Keyword maps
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

# Stop words to filter out when extracting specific dish names
STOP_WORDS = {
    "i", "want", "some", "something", "any", "please", "food", "dish", "dishes", "meal", "meals", "eat", "crave", "craving",
    "with", "under", "below", "less", "than", "budget", "of", "and", "or", "in", "for", "to", "a", "an", "the", "about",
    "find", "recommend", "suggest", "me", "show", "give", "get", "hungry", "like", "order", "dinner", "lunch", "breakfast",
    "snack", "dessert", "veg", "vegetarian", "vegan", "gluten-free", "jain", "spicy", "hot", "mild", "non-spicy"
}


class IntentParser:
    """Parses natural language user messages into structured search filters."""

    def parse_query(self, message: str, history: List[Dict]) -> Dict:
        """
        Parses user query and merges it with context.
        """
        msg = message.lower()
        intent = {}

        # Combine recent history for context
        recent_context = " ".join(
            m.get("content", "") for m in history[-6:] if isinstance(m, dict)
        ).lower()
        full_text = f"{recent_context} {msg}"

        # 1. Cuisines
        for kw, cuisine in CUISINE_KEYWORDS.items():
            if kw in full_text:
                intent["cuisine"] = cuisine
                break

        # 2. Meal type
        for kw, meal in MEAL_KEYWORDS.items():
            if kw in full_text:
                intent["meal_type"] = meal
                break

        # 3. Dietary flags
        if "vegan" in full_text:
            intent["vegan"] = True
            intent["vegetarian"] = True
        elif any(kw in full_text for kw in ["vegetarian", "veg ", " veg"]):
            intent["vegetarian"] = True
        
        if any(kw in full_text for kw in ["non-veg", "non veg", "chicken", "meat", "fish", "mutton", "beef", "seafood"]):
            intent["non_vegetarian"] = True

        # 4. Spice levels
        for kw, (min_s, max_s) in SPICE_KEYWORDS.items():
            if kw in full_text:
                intent["spice_min"] = min_s
                intent["spice_max"] = max_s
                break

        # 5. Budget limits
        for pattern in BUDGET_PATTERNS:
            match = re.search(pattern, full_text)
            if match:
                intent["budget_max"] = float(match.group(1))
                break

        # 6. Health goals
        for kw, goal in HEALTH_KEYWORDS.items():
            if kw in full_text:
                intent["health_goal"] = goal
                break

        # 7. Ingredient mapping
        for pattern in INGREDIENT_PATTERNS:
            match = re.search(pattern, full_text)
            if match:
                raw = match.group(1)
                items = [i.strip() for i in re.split(r"[,\s]+and\s+|,", raw) if i.strip()]
                if items:
                    intent["available_ingredients"] = items
                break

        # 8. Specific Dish/Search Query Extraction
        # Clean query by removing matches from keywords and stop words
        words = message.split()
        dish_tokens = []
        for w in words:
            w_clean = w.strip("?,.!-()\"'").lower()
            if not w_clean or w_clean in STOP_WORDS:
                continue
            # Skip budget numbers and currency symbols
            if re.search(r"\d", w_clean) or any(c in w_clean for c in ["₹", "rs", "$", "rupee"]):
                continue
            # Also ignore matched cuisine name
            if intent.get("cuisine") and w_clean in intent["cuisine"].lower():
                continue
            if any(w_clean in kw for kw in CUISINE_KEYWORDS):
                continue
            if any(w_clean in kw for kw in HEALTH_KEYWORDS):
                continue
            dish_tokens.append(w)
            
        if dish_tokens:
            intent["dish"] = " ".join(dish_tokens)

        # Retain original query text
        intent["_query"] = message

        return intent
