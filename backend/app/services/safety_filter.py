"""
FoodieAI – Safety Filter (Phase 1 of Recommendation Engine)

STRICTLY filters foods based on:
  • Allergies
  • Dietary restrictions (vegan, vegetarian, gluten-free, jain)
  • Budget limits
  • Calorie targets
  • Spice level
  • Meal type / category
  • Cuisine preference

No exceptions – safety always comes first.
"""

import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Known allergen synonym map ────────────────────────────────────────────────
ALLERGEN_SYNONYMS: dict[str, list[str]] = {
    "dairy": ["milk", "cheese", "butter", "cream", "ghee", "paneer", "curd", "yogurt", "lactose"],
    "gluten": ["wheat", "flour", "maida", "bread", "pasta", "noodles", "seitan", "rye", "barley"],
    "nuts": ["peanut", "almond", "cashew", "walnut", "pistachio", "hazelnut", "nut"],
    "egg": ["egg", "eggs", "mayonnaise", "omelette"],
    "soy": ["soy", "soya", "tofu", "tempeh", "edamame"],
    "seafood": ["fish", "prawn", "shrimp", "crab", "lobster", "squid", "tuna", "salmon", "anchovy"],
    "shellfish": ["crab", "lobster", "shrimp", "prawn", "clam", "mussel", "oyster"],
    "sesame": ["sesame", "tahini", "til"],
    "mustard": ["mustard", "rai"],
    "sulphites": ["sulphite", "sulfite", "wine", "vinegar"],
}

# ── Dietary restriction rules ─────────────────────────────────────────────────
def _fails_vegan(food: dict) -> bool:
    return not food.get("vegan", False)

def _fails_vegetarian(food: dict) -> bool:
    return not food.get("vegetarian", False)

def _fails_gluten_free(food: dict) -> bool:
    return not food.get("gluten_free", False)

def _fails_jain(food: dict) -> bool:
    return not food.get("jain", False)


class SafetyFilter:
    """
    Phase 1 of the recommendation pipeline.
    Accepts a list of food dicts and a preferences dict.
    Returns only foods that are SAFE for the user.
    """

    def __init__(self, preferences: Optional[Dict] = None):
        self.preferences = preferences or {}

    def filter(self, foods: List[Dict]) -> List[Dict]:
        """Apply all safety filters. Returns filtered list."""
        if not foods:
            return []

        original_count = len(foods)
        result = foods

        result = self._apply_dietary_restrictions(result)
        result = self._apply_allergy_filter(result)
        result = self._apply_budget_filter(result)
        result = self._apply_calorie_filter(result)
        result = self._apply_spice_filter(result)
        result = self._apply_category_filter(result)
        result = self._apply_cuisine_filter(result)

        logger.info(
            "SafetyFilter: %d/%d foods passed all filters",
            len(result),
            original_count,
        )
        return result

    # ── Dietary Restrictions ──────────────────────────────────────────────────

    def _apply_dietary_restrictions(self, foods: List[Dict]) -> List[Dict]:
        prefs = self.preferences
        result = []
        for food in foods:
            if prefs.get("vegan") and _fails_vegan(food):
                continue
            if prefs.get("vegetarian") and not prefs.get("vegan") and _fails_vegetarian(food):
                continue
            if prefs.get("non_vegetarian") and food.get("vegetarian", False):
                continue
            if prefs.get("gluten_free") and _fails_gluten_free(food):
                continue
            if prefs.get("jain") and _fails_jain(food):
                continue
            result.append(food)
        return result

    # ── Allergy Filter ────────────────────────────────────────────────────────

    def _apply_allergy_filter(self, foods: List[Dict]) -> List[Dict]:
        user_allergies: list[str] = [
            a.lower() for a in self.preferences.get("allergies", [])
        ]
        restrictions: list[str] = [
            r.lower() for r in self.preferences.get("dietary_restrictions", [])
        ]
        all_restrictions = set(user_allergies + restrictions)

        if not all_restrictions:
            return foods

        # Expand to synonyms
        expanded: set[str] = set()
        for allergen in all_restrictions:
            expanded.add(allergen)
            for canonical, synonyms in ALLERGEN_SYNONYMS.items():
                if allergen in canonical or any(allergen in s for s in synonyms):
                    expanded.update(synonyms)
                    expanded.add(canonical)

        result = []
        for food in foods:
            food_allergens = [a.lower() for a in food.get("allergens", [])]
            food_ingredients = [i.lower() for i in food.get("ingredients", [])]
            combined = set(food_allergens + food_ingredients)

            if any(
                any(exp in item or item in exp for item in combined)
                for exp in expanded
            ):
                continue  # UNSAFE – skip this food
            result.append(food)

        return result

    # ── Budget Filter ─────────────────────────────────────────────────────────

    def _apply_budget_filter(self, foods: List[Dict]) -> List[Dict]:
        budget_max = self.preferences.get("budget_max")
        budget_min = self.preferences.get("budget_min")

        if budget_max is None and budget_min is None:
            return foods

        result = []
        for food in foods:
            cost = food.get("average_cost")
            if cost is None:
                result.append(food)  # unknown cost → include (benefit of doubt)
                continue
            if budget_max is not None and cost > budget_max:
                continue
            if budget_min is not None and cost < budget_min:
                continue
            result.append(food)
        return result

    # ── Calorie Filter ────────────────────────────────────────────────────────

    def _apply_calorie_filter(self, foods: List[Dict]) -> List[Dict]:
        cal_max = self.preferences.get("calorie_max")
        cal_min = self.preferences.get("calorie_min")

        if cal_max is None and cal_min is None:
            return foods

        result = []
        for food in foods:
            cals = food.get("calories")
            if cals is None:
                result.append(food)
                continue
            if cal_max is not None and cals > cal_max:
                continue
            if cal_min is not None and cals < cal_min:
                continue
            result.append(food)
        return result

    # ── Spice Level Filter ────────────────────────────────────────────────────

    def _apply_spice_filter(self, foods: List[Dict]) -> List[Dict]:
        max_spice = self.preferences.get("spice_preference")
        if max_spice is None:
            return foods
        return [f for f in foods if f.get("spice_level", 0) <= max_spice]

    # ── Category Filter ───────────────────────────────────────────────────────

    def _apply_category_filter(self, foods: List[Dict]) -> List[Dict]:
        meal_prefs: list[str] = [
            m.lower() for m in self.preferences.get("meal_type_preferences", [])
        ]
        if not meal_prefs:
            return foods
        return [f for f in foods if f.get("category", "").lower() in meal_prefs]

    # ── Cuisine Filter ────────────────────────────────────────────────────────

    def _apply_cuisine_filter(self, foods: List[Dict]) -> List[Dict]:
        cuisine_prefs: list[str] = [
            c.lower() for c in self.preferences.get("cuisine_preferences", [])
        ]
        if not cuisine_prefs:
            return foods
        return [
            f for f in foods
            if any(cp in f.get("cuisine", "").lower() for cp in cuisine_prefs)
        ]


# ── Convenience function ──────────────────────────────────────────────────────

def apply_safety_filter(foods: List[Dict], preferences: Dict) -> List[Dict]:
    """Functional interface to SafetyFilter."""
    return SafetyFilter(preferences).filter(foods)
