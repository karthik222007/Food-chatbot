"""
FoodieAI – Recommendation Service (Phases 3 & 4)
Responsible strictly for fetching, filtering, and ranking recommendations.
Does NOT communicate with LLM or generate natural language explanations.
"""

import logging
from typing import Optional, List, Dict
from flask import current_app

from .safety_filter import SafetyFilter
from .recipe_api_service import RecipeAPIService
from .intent_parser import IntentParser
from .recommendation_engine import RecommendationEngine
from .. import db
from ..models import Food

logger = logging.getLogger(__name__)


class RecommendationService:
    """Handles the query parsing, database query, safety filtering, and ranking of dishes."""

    def __init__(self):
        self._legacy_engine = RecommendationEngine()
        self._intent_parser = IntentParser()

    def _merge_preferences(self, preferences: Dict, intent: Dict) -> Dict:
        """
        Merge stored preferences from frontend with parsed text intent.
        Sidebar preferences strictly override/constrain text intent (anomalies).
        """
        # Start with a clean copy of the sidebar preferences
        merged = dict(preferences)

        # 1. Dietary constraints: Vegetarian & Vegan
        # If sidebar has vegetarian/vegan set, they must remain True.
        if preferences.get("vegan"):
            merged["vegan"] = True
            merged["vegetarian"] = True
            merged["non_vegetarian"] = False
        elif preferences.get("vegetarian"):
            merged["vegetarian"] = True
            merged["non_vegetarian"] = False
            # If query asks for vegan, we can upgrade to vegan
            if intent.get("vegan"):
                merged["vegan"] = True
        else:
            # If sidebar is not vegetarian/vegan, query can restrict to vegan/vegetarian
            if intent.get("vegan"):
                merged["vegan"] = True
                merged["vegetarian"] = True
                merged["non_vegetarian"] = False
            elif intent.get("vegetarian"):
                merged["vegetarian"] = True
                merged["non_vegetarian"] = False
            elif intent.get("non_vegetarian"):
                merged["non_vegetarian"] = True

        # Jain & Gluten-Free (sidebar rules are authoritative if True)
        if preferences.get("jain"):
            merged["jain"] = True
        elif intent.get("jain"):
            merged["jain"] = True

        if preferences.get("gluten_free"):
            merged["gluten_free"] = True
        elif intent.get("gluten_free"):
            merged["gluten_free"] = True

        # 2. Budget ceiling
        sidebar_budget = preferences.get("budget_max")
        intent_budget = intent.get("budget_max")
        if sidebar_budget is not None:
            if intent_budget is not None:
                # Text query can only restrict budget further, not expand it
                merged["budget_max"] = min(float(sidebar_budget), float(intent_budget))
            else:
                merged["budget_max"] = float(sidebar_budget)
        elif intent_budget is not None:
            merged["budget_max"] = float(intent_budget)

        # 3. Spice tolerance
        sidebar_spice = preferences.get("spice_preference")
        intent_spice_max = intent.get("spice_max")
        if sidebar_spice is not None:
            if intent_spice_max is not None:
                # Text query can only restrict spice further, not exceed sidebar tolerance
                merged["spice_preference"] = min(int(sidebar_spice), int(intent_spice_max))
            else:
                merged["spice_preference"] = int(sidebar_spice)
        elif intent_spice_max is not None:
            merged["spice_preference"] = int(intent_spice_max)

        # 4. Health Goals
        sidebar_goal = preferences.get("health_goal")
        intent_goal = intent.get("health_goal")
        if sidebar_goal and sidebar_goal != "none":
            merged["health_goal"] = sidebar_goal
        elif intent_goal:
            merged["health_goal"] = intent_goal
        else:
            merged["health_goal"] = "none"

        # 5. Allergies
        sidebar_allergies = preferences.get("allergies") or []
        intent_allergies = intent.get("allergies") or []
        # Normalise and deduplicate
        merged_allergies = list(set(
            [a.strip().lower() for a in sidebar_allergies if a.strip()] +
            [a.strip().lower() for a in intent_allergies if a.strip()]
        ))
        merged["allergies"] = merged_allergies

        return merged

    def _fetch_local_exact_match(self, dish_name: str) -> List[Dict]:
        """Tier 1: Find local dishes matching the name exactly (case-insensitive)."""
        if not dish_name:
            return []
        try:
            foods = db.session.query(Food).filter(Food.name.ilike(dish_name)).all()
            return [f.to_dict() for f in foods]
        except Exception as exc:
            logger.error("[RecommendationService] Local exact query failed: %s", exc)
            return []

    def _fetch_local_fuzzy_match(self, dish_name: str) -> List[Dict]:
        """Tier 2: Find local dishes using substring matching and SequenceMatcher similarity."""
        if not dish_name:
            return []
        try:
            from difflib import SequenceMatcher
            
            all_local_foods = db.session.query(Food).all()
            matches = []
            dish_clean = dish_name.strip().lower()
            
            for f in all_local_foods:
                food_dict = f.to_dict()
                food_name = food_dict["name"].strip().lower()
                
                # Check for substring matches (either way)
                if dish_clean in food_name or food_name in dish_clean:
                    matches.append((1.0, food_dict))
                    continue
                
                # Check fuzzy similarity
                ratio = SequenceMatcher(None, dish_clean, food_name).ratio()
                if ratio >= 0.65:
                    matches.append((ratio, food_dict))
            
            # Sort by highest similarity ratio first
            matches.sort(key=lambda x: x[0], reverse=True)
            return [m[1] for m in matches]
        except Exception as exc:
            logger.error("[RecommendationService] Local fuzzy query failed: %s", exc)
            return []

    def get_recommendations(
        self,
        user_message: str,
        preferences: Optional[Dict] = None,
        conversation_history: Optional[List] = None,
        limit: int = 5,
    ) -> List[Dict]:
        """
        Retrieves, filters, and ranks dishes matching the query and preferences using a tiered search architecture.
        """
        preferences = preferences or {}
        conversation_history = conversation_history or []

        # Check if query is conversational
        from .recipe_api_service import CONVERSATIONAL_PHRASES
        q_clean = user_message.strip("?,.!-()\"'").lower()
        if q_clean in CONVERSATIONAL_PHRASES or any(q_clean == p for p in CONVERSATIONAL_PHRASES):
            logger.info("[RecommendationService] Conversational query. Skipping search.")
            return []

        # 1. Parse intent
        intent = self._intent_parser.parse_query(user_message, conversation_history)
        logger.info("[RecommendationService] Intent parsed: %s", intent)

        # 2. Merge intent with active preferences (Sidebar is authoritative)
        merged_prefs = self._merge_preferences(preferences, intent)
        logger.info("[RecommendationService] Merged preferences: %s", merged_prefs)

        dish_query = intent.get("dish")
        
        # ── Tier 1: Local Exact Match ─────────────────────────────────────────
        if dish_query:
            logger.info("[RecommendationService] Tier 1 Search (Exact Local) for: '%s'", dish_query)
            candidates = self._fetch_local_exact_match(dish_query)
            safe_candidates = SafetyFilter(merged_prefs).filter(candidates)
            if safe_candidates:
                logger.info("[RecommendationService] Tier 1 Match Success: Found %d safe dishes.", len(safe_candidates))
                ranked_candidates = self._legacy_engine._rank(safe_candidates, merged_prefs, intent, conversation_history)
                return ranked_candidates[:limit]

        # ── Tier 2: Local Fuzzy Match ─────────────────────────────────────────
        if dish_query:
            logger.info("[RecommendationService] Tier 2 Search (Fuzzy Local) for: '%s'", dish_query)
            candidates = self._fetch_local_fuzzy_match(dish_query)
            safe_candidates = SafetyFilter(merged_prefs).filter(candidates)
            if safe_candidates:
                logger.info("[RecommendationService] Tier 2 Match Success: Found %d safe dishes.", len(safe_candidates))
                ranked_candidates = self._legacy_engine._rank(safe_candidates, merged_prefs, intent, conversation_history)
                return ranked_candidates[:limit]

        # ── Tier 3: External API Match ────────────────────────────────────────
        # If no local exact/fuzzy matches, query external APIs
        logger.info("[RecommendationService] Tier 3 Search (External API) for: '%s'", dish_query or user_message)
        candidates = []
        try:
            spoonacular_key = current_app.config.get("SPOONACULAR_API_KEY", "")
            api_service = RecipeAPIService(spoonacular_key)
            candidates = api_service.search_recipes(
                query=dish_query or user_message,
                preferences=merged_prefs,
                limit=limit * 3
            )
        except Exception as exc:
            logger.error("[RecommendationService] Recipe API failed: %s", exc)

        safe_candidates = SafetyFilter(merged_prefs).filter(candidates)
        if safe_candidates:
            logger.info("[RecommendationService] Tier 3 Match Success: Found %d safe dishes.", len(safe_candidates))
            ranked_candidates = self._legacy_engine._rank(safe_candidates, merged_prefs, intent, conversation_history)
            return ranked_candidates[:limit]

        # ── Tier 4: Local DB Semantic / Broad Fallback ────────────────────────
        logger.info("[RecommendationService] Tier 4 Search (Broad Local Fallback)")
        all_local = []
        try:
            foods = db.session.query(Food).all()
            all_local = [f.to_dict() for f in foods]
        except Exception as exc:
            logger.error("[RecommendationService] Fetch all local failed: %s", exc)

        safe_candidates = SafetyFilter(merged_prefs).filter(all_local)
        if safe_candidates:
            logger.info("[RecommendationService] Tier 4 Match Success: Found %d safe dishes.", len(safe_candidates))
            ranked_candidates = self._legacy_engine._rank(safe_candidates, merged_prefs, intent, conversation_history)
            return ranked_candidates[:limit]

        logger.warning("[RecommendationService] All tiered searches yielded 0 results.")
        return []

