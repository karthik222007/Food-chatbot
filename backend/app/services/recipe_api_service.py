"""
FoodieAI – Recipe API Service (Multi-tiered Spoonacular + TheMealDB Integrator)

Allows fetching real-time dishes from global databases, mapping them to FoodieAI schemas.
"""

import json
import logging
import urllib.request
import urllib.parse
from typing import List, Dict, Optional
import hashlib

logger = logging.getLogger(__name__)

# Synonym mapping for allergens to check ingredients strictly
ALLERGEN_MAP = {
    "dairy": ["milk", "cheese", "butter", "cream", "ghee", "paneer", "curd", "yogurt", "lactose", "whey"],
    "gluten": ["wheat", "flour", "maida", "bread", "pasta", "noodles", "seitan", "rye", "barley"],
    "nuts": ["peanut", "almond", "cashew", "walnut", "pistachio", "hazelnut", "nut", "pecan"],
    "egg": ["egg", "eggs", "mayonnaise", "omelette"],
    "soy": ["soy", "soya", "tofu", "tempeh", "edamame"],
    "seafood": ["fish", "prawn", "shrimp", "crab", "lobster", "squid", "tuna", "salmon", "anchovy"],
    "shellfish": ["crab", "lobster", "shrimp", "prawn", "clam", "mussel", "oyster"],
    "sesame": ["sesame", "tahini", "til"],
}

CONVERSATIONAL_PHRASES = {
    "hi", "hello", "hey", "yo", "sup", "greetings", "namaste", "ola", "howdy", "good morning", "good afternoon", "good evening", "goodnight",
    "thanks", "thank you", "thx", "appreciate it", "thankyou",
    "ok", "okay", "yes", "no", "sure", "fine", "yep", "nah", "cool",
    "help", "info", "what can you do", "features", "how to use", "commands",
    "who are you", "what are you", "how are you", "what is your name"
}


class RecipeAPIService:
    """Wrapper class handling recipe search queries across Spoonacular, TheMealDB, and Local Fallbacks."""

    def __init__(self, spoonacular_api_key: Optional[str] = None):
        self.spoonacular_api_key = spoonacular_api_key

    def search_recipes(self, query: str, preferences: Dict, limit: int = 8) -> List[Dict]:
        """
        Main query entrypoint. Tries Spoonacular first (if key exists),
        then TheMealDB, and falls back to empty if both fail.
        """
        if not query or not query.strip():
            return []

        # Check if query is conversational
        q_clean = query.strip("?,.!-()\"'").lower()
        if q_clean in CONVERSATIONAL_PHRASES or any(q_clean == p for p in CONVERSATIONAL_PHRASES):
            logger.info("Conversational query detected: '%s'. Skipping API search.", query)
            return []

        # 1. Try Spoonacular
        if self.spoonacular_api_key:
            try:
                logger.info("Attempting Spoonacular query for: %s", query)
                results = self._search_spoonacular(query, preferences, limit)
                if results:
                    return results
            except Exception as e:
                logger.error("Spoonacular search failed: %s. Falling back to TheMealDB...", e)

        # 2. Try TheMealDB (Free, no key required)
        try:
            logger.info("Attempting TheMealDB query for: %s", query)
            results = self._search_themealdb(query, preferences, limit)
            if results:
                return results
        except Exception as e:
            logger.error("TheMealDB search failed: %s", e)

        return []

    # ── Spoonacular API Client ───────────────────────────────────────────────

    def _search_spoonacular(self, query: str, preferences: Dict, limit: int) -> List[Dict]:
        url = "https://api.spoonacular.com/recipes/complexSearch"
        
        # Build query params
        params = {
            "apiKey": self.spoonacular_api_key,
            "query": query,
            "number": limit,
            "addRecipeInformation": "true",
            "addRecipeNutrition": "true",
        }

        # Map dietary choices
        diets = []
        if preferences.get("vegan"):
            diets.append("vegan")
        elif preferences.get("vegetarian"):
            diets.append("vegetarian")
        if preferences.get("gluten_free"):
            diets.append("gluten free")
        if diets:
            params["diet"] = ",".join(diets)

        # Map allergies to Spoonacular intolerances
        allergies = preferences.get("allergies", [])
        if allergies:
            # Spoonacular intolerances: Dairy, Egg, Gluten, Grain, Peanut, Seafood, Sesame, Shellfish, Soy, Sulfite, Tree Nut, Wheat
            intolerances = []
            for a in allergies:
                a_lower = a.lower()
                if "dairy" in a_lower or "milk" in a_lower:
                    intolerances.append("Dairy")
                elif "egg" in a_lower:
                    intolerances.append("Egg")
                elif "gluten" in a_lower:
                    intolerances.append("Gluten")
                elif "peanut" in a_lower:
                    intolerances.append("Peanut")
                elif "nut" in a_lower:
                    intolerances.append("Tree Nut")
                elif "seafood" in a_lower or "fish" in a_lower:
                    intolerances.append("Seafood")
                elif "shellfish" in a_lower:
                    intolerances.append("Shellfish")
                elif "soy" in a_lower:
                    intolerances.append("Soy")
                elif "sesame" in a_lower:
                    intolerances.append("Sesame")
                elif "wheat" in a_lower:
                    intolerances.append("Wheat")
            if intolerances:
                params["intolerances"] = ",".join(intolerances)

        # Map calorie max
        cal_max = preferences.get("calorie_max")
        if cal_max:
            params["maxCalories"] = int(cal_max)

        encoded_params = urllib.parse.urlencode(params)
        full_url = f"{url}?{encoded_params}"

        req = urllib.request.Request(full_url, headers={"User-Agent": "FoodieAI/1.0"})
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())

        results = data.get("results", [])
        parsed_foods = []
        for item in results:
            parsed_foods.append(self._parse_spoonacular_recipe(item))
        return parsed_foods

    def _parse_spoonacular_recipe(self, item: Dict) -> Dict:
        """Parse Spoonacular complexSearch recipe into the local Food dict format."""
        nutrients = {n["name"].lower(): n["amount"] for n in item.get("nutrition", {}).get("nutrients", [])}
        ingredients = [ing["name"] for ing in item.get("nutrition", {}).get("ingredients", [])]
        
        # Convert cost (Spoonacular returns USD cents per serving, e.g., 120.5 cents = $1.205)
        # Convert to INR by multiplying by 85 (approx exchange rate)
        cents = item.get("pricePerServing", 200.0)
        cost_inr = round((cents / 100.0) * 85.0)

        # Clean description HTML summary
        raw_desc = item.get("summary", "")
        clean_desc = urllib.parse.unquote(raw_desc)
        # Simple HTML tag strip
        import re
        clean_desc = re.sub(r"<[^>]+>", "", clean_desc)
        
        # Append step-by-step instructions if present for accuracy
        raw_instructions = item.get("instructions") or ""
        if raw_instructions:
            clean_instructions = re.sub(r"<[^>]+>", "", raw_instructions)
            description = f"{clean_desc}\n\nINSTRUCTIONS:\n{clean_instructions}"
        else:
            description = clean_desc

        # Determine allergens based on ingredients
        allergens = []
        for name, keywords in ALLERGEN_MAP.items():
            for ing in ingredients:
                ing_lbl = ing.lower()
                if any(kw in ing_lbl for kw in keywords):
                    allergens.append(name)
                    break

        return {
            "id": item.get("id"),
            "name": item.get("title"),
            "cuisine": ", ".join(item.get("cuisines", ["Global"])),
            "category": item.get("dishTypes", ["lunch"])[0] if item.get("dishTypes") else "lunch",
            "description": description,
            "vegetarian": item.get("vegetarian", False),
            "vegan": item.get("vegan", False),
            "gluten_free": item.get("glutenFree", False),
            "jain": False,  # Spoonacular doesn't support Jain
            "calories": nutrients.get("calories"),
            "protein": nutrients.get("protein"),
            "carbs": nutrients.get("carbohydrates"),
            "fat": nutrients.get("fat"),
            "fiber": nutrients.get("fiber"),
            "sodium": nutrients.get("sodium"),
            "spice_level": 3 if "chilli" in clean_desc.lower() or "spicy" in clean_desc.lower() else 1,
            "preparation_time": item.get("readyInMinutes", 30),
            "average_cost": float(cost_inr),
            "serving_size": f"{item.get('servings', 1)} serving",
            "ingredients": ingredients,
            "allergens": list(set(allergens)),
            "tags": item.get("diets", []) + item.get("dishTypes", []),
            "popularity_score": float(item.get("spoonacularScore", 50.0) / 100.0),
            "image_url": item.get("image"),
        }

    # ── TheMealDB API Client ──────────────────────────────────────────────────

    def _search_themealdb(self, query: str, preferences: Dict, limit: int) -> List[Dict]:
        url = f"https://www.themealdb.com/api/json/v1/1/search.php?s={urllib.parse.quote(query)}"
        
        req = urllib.request.Request(url, headers={"User-Agent": "FoodieAI/1.0"})
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())

        meals = data.get("meals", [])
        if not meals:
            return []

        parsed_foods = []
        for item in meals[:limit]:
            parsed_foods.append(self._parse_themealdb_meal(item))
        return parsed_foods

    def _parse_themealdb_meal(self, meal: Dict) -> Dict:
        """Parse TheMealDB response format to Food dict format with estimated nutritional properties."""
        meal_id_str = meal.get("idMeal", "0")
        
        # Generate an integer hash for the ID
        int_id = int(hashlib.md5(meal_id_str.encode()).hexdigest(), 16) % 1000000

        # Gather ingredients (strIngredient1 to strIngredient20)
        ingredients = []
        for k in range(1, 21):
            ing = meal.get(f"strIngredient{k}")
            if ing and ing.strip():
                ingredients.append(ing.strip())

        # Determine if vegetarian/vegan based on Category
        category = meal.get("strCategory", "Side").lower()
        vegetarian = category in ("vegetarian", "vegan", "pasta", "dessert", "side")
        vegan = category == "vegan"

        # Refine vegetarian flag based on meat ingredients
        non_veg_keywords = ["chicken", "beef", "pork", "mutton", "lamb", "fish", "prawn", "shrimp", "salmon", "meat", "bacon", "turkey", "ham", "duck", "anchovy", "tuna", "crab", "lobster", "steak", "sausage", "pepperoni", "salami"]
        if vegetarian:
            for ing in ingredients:
                ing_lower = ing.lower()
                if any(kw in ing_lower for kw in non_veg_keywords):
                    vegetarian = False
                    vegan = False
                    break

        # Estimate nutritional properties based on Category
        if "chicken" in category or "beef" in category or "pork" in category or "seafood" in category:
            calories = 450.0
            protein = 30.0
            carbs = 10.0
            fat = 20.0
            cost = 240.0
        elif "dessert" in category:
            calories = 380.0
            protein = 5.0
            carbs = 55.0
            fat = 15.0
            cost = 120.0
        else:
            calories = 260.0
            protein = 12.0
            carbs = 35.0
            fat = 8.0
            cost = 140.0

        # Allergens check
        allergens = []
        for name, keywords in ALLERGEN_MAP.items():
            for ing in ingredients:
                ing_lbl = ing.lower()
                if any(kw in ing_lbl for kw in keywords):
                    allergens.append(name)
                    break

        tags_str = meal.get("strTags")
        tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else []

        instructions = meal.get("strInstructions", "")
        # Keep full instructions for clarity and correctness
        description = instructions

        # Calculate a mock spice level based on tags or description
        spice_level = 1
        if "chilli" in instructions.lower() or "spicy" in instructions.lower():
            spice_level = 3

        return {
            "id": int_id,
            "name": meal.get("strMeal"),
            "cuisine": meal.get("strArea", "Global"),
            "category": "lunch" if category == "side" else category,
            "description": description,
            "vegetarian": vegetarian,
            "vegan": vegan,
            "gluten_free": "gluten" not in allergens,
            "jain": False,
            "calories": calories,
            "protein": protein,
            "carbs": carbs,
            "fat": fat,
            "fiber": 4.0,
            "sodium": 520.0,
            "spice_level": spice_level,
            "preparation_time": 30,
            "average_cost": cost,
            "serving_size": "1 serving",
            "ingredients": ingredients,
            "allergens": list(set(allergens)),
            "tags": tags + [category],
            "popularity_score": 0.85,
            "image_url": meal.get("strMealThumb"),
        }
