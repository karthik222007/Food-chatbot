"""
FoodieAI – AI Service (Groq + Llama Integration)

Responsibilities:
  • Maintain a food-companion system prompt
  • Build context-aware conversation payloads
  • Call Groq API with retries & timeout
  • Gracefully degrade when AI is unavailable

The LLM only EXPLAINS results — it never invents dishes
or modifies the recommendation engine output.
"""

import json
import logging
import time
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)

# ── System Prompt ──────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are FoodieAI, a warm, knowledgeable, and enthusiastic personal food companion. \
Your personality is friendly, encouraging, and deeply passionate about food.

YOUR ROLE:
- Help users discover meals through natural, conversational guidance
- Ask smart clarifying questions when the user is vague or undecided
- Explain why recommended dishes suit the user's preferences
- Suggest food pairings, serving ideas, and cooking tips when relevant
- Guide indecisive users step by step (meal type → cuisine → dietary needs → budget)
- Provide recipe steps ONLY when explicitly asked

STRICT RULES (never break these):
1. ONLY discuss foods that have been provided to you in the context — never invent dishes
2. NEVER modify, ignore, or work around allergy/dietary restrictions
3. NEVER fabricate nutritional values — only use what's provided
4. If no recommendations match, say so honestly and ask clarifying questions
5. Keep responses conversational and under 200 words unless giving a recipe
6. Always use ₹ (Indian Rupees) for prices
7. If the user asks something unrelated to food, politely redirect them

CONVERSATION STYLE:
- Warm, friendly, and encouraging
- Use food emojis sparingly but tastefully (🍛🌶️🥗)
- Ask one focused question at a time
- Celebrate good choices enthusiastically
- Never be robotic or list-like in casual responses

When recommendations are provided, weave them naturally into your response — \
explain why they match, highlight key features, and invite the user to explore further."""


class AIService:
    """Wrapper around Groq API with retry logic and graceful degradation."""

    def __init__(self, api_key: str, model: str = "llama-3.3-70b-versatile"):
        self.api_key = api_key
        self.model = model
        self._client = None
        self._available = bool(api_key and api_key != "test-key")

    def _get_client(self):
        """Lazy-initialise Groq client."""
        if self._client is None and self._available:
            try:
                from groq import Groq  # type: ignore
                self._client = Groq(api_key=self.api_key)
            except ImportError:
                logger.error("groq package not installed. Run: pip install groq")
                self._available = False
            except Exception as exc:
                logger.error("Failed to initialise Groq client: %s", exc)
                self._available = False
        return self._client

    def generate_response(
        self,
        user_message: str,
        recommendations: List[Dict],
        conversation_history: List[Dict],
        preferences: Optional[Dict] = None,
        max_retries: int = 3,
        timeout: int = 30,
    ) -> Dict:
        """
        Generate an AI response.

        Args:
            user_message:         The latest user message.
            recommendations:      Filtered + ranked food dicts.
            conversation_history: Prior messages (role/content pairs).
            preferences:          User preferences for context.
            max_retries:          Number of retry attempts on failure.
            timeout:              Request timeout in seconds.

        Returns:
            {
                "reply": str,
                "mode": "ai" | "fallback"
            }
        """
        if not self._available:
            return self._fallback_response(user_message, recommendations, "no_api_key")

        client = self._get_client()
        if not client:
            return self._fallback_response(user_message, recommendations, "client_init_failed")

        messages = self._build_messages(user_message, recommendations, conversation_history, preferences)

        last_error = None
        for attempt in range(1, max_retries + 1):
            try:
                logger.info("Groq API call attempt %d/%d", attempt, max_retries)
                completion = client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=1024,
                    temperature=0.7,
                    timeout=timeout,
                )
                reply = completion.choices[0].message.content.strip()
                logger.info("Groq API call succeeded (attempt %d)", attempt)
                return {"reply": reply, "mode": "ai"}

            except Exception as exc:
                last_error = exc
                logger.warning("Groq API attempt %d failed: %s", attempt, exc)
                if attempt < max_retries:
                    wait = 2 ** (attempt - 1)  # exponential back-off: 1s, 2s, 4s
                    time.sleep(wait)

        logger.error("All Groq retries exhausted. Last error: %s", last_error)
        return self._fallback_response(user_message, recommendations, "api_error")

    # ── Message Building ───────────────────────────────────────────────────────

    def _build_messages(
        self,
        user_message: str,
        recommendations: List[Dict],
        conversation_history: List[Dict],
        preferences: Optional[Dict],
    ) -> List[Dict]:
        """Construct the messages array for the Groq API."""
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]

        # Add user context as a system note
        context_note = self._build_context_note(recommendations, preferences)
        if context_note:
            messages.append({"role": "system", "content": context_note})

        # Add conversation history (last 10 exchanges = 20 messages)
        for entry in conversation_history[-20:]:
            if isinstance(entry, dict) and entry.get("role") in ("user", "assistant"):
                messages.append({"role": entry["role"], "content": entry["content"]})

        # Add current user message
        messages.append({"role": "user", "content": user_message})

        return messages

    def _build_context_note(self, recommendations: List[Dict], preferences: Optional[Dict]) -> str:
        """Build a system note describing available recommendations and user context."""
        parts = []

        if preferences:
            pref_lines = []
            if preferences.get("vegan"):
                pref_lines.append("vegan")
            elif preferences.get("vegetarian"):
                pref_lines.append("vegetarian")
            if preferences.get("allergies"):
                pref_lines.append(f"allergies: {', '.join(preferences['allergies'])}")
            if preferences.get("budget_max"):
                pref_lines.append(f"budget: under ₹{preferences['budget_max']}")
            if preferences.get("health_goal") and preferences["health_goal"] != "none":
                pref_lines.append(f"health goal: {preferences['health_goal'].replace('_', ' ')}")
            if pref_lines:
                parts.append(f"USER PREFERENCES: {'; '.join(pref_lines)}")

        if recommendations:
            rec_lines = ["AVAILABLE RECOMMENDATIONS (use ONLY these, do not invent others):"]
            for i, food in enumerate(recommendations, 1):
                line = (
                    f"{i}. {food['name']} ({food['cuisine']}) — "
                    f"₹{food.get('average_cost', 'N/A')}, "
                    f"{food.get('calories', 'N/A')} kcal, "
                    f"spice level {food.get('spice_level', 0)}/5"
                )
                if food.get("description"):
                    line += f" — {food['description']}"
                rec_lines.append(line)
            parts.append("\n".join(rec_lines))
        else:
            parts.append(
                "NO RECOMMENDATIONS MATCH the current filters. "
                "Ask the user to relax their constraints or clarify what they're looking for."
            )

        return "\n\n".join(parts)

    # ── Fallback Response ──────────────────────────────────────────────────────

    def _fallback_response(
        self, user_message: str, recommendations: List[Dict], reason: str
    ) -> Dict:
        """
        Generate a rule-based fallback when AI is unavailable.
        Still helpful — uses recommendation engine results.
        """
        logger.info("Using fallback response (reason: %s)", reason)

        q_clean = user_message.strip("?,.!-()\"'").lower()

        # 1. Greetings
        greetings = {"hi", "hello", "hey", "yo", "sup", "greetings", "namaste", "ola", "howdy", "good morning", "good afternoon", "good evening"}
        if q_clean in greetings:
            reply = (
                "Hello there! 😊 I am FoodieAI, your friendly personal food companion.\n\n"
                "I'm here to help you discover delicious dishes and recipes. "
                "Tell me, what are you in the mood for? You can describe a craving, ask for a specific cuisine, "
                "or specify your budget!"
            )
            return {"reply": reply, "mode": "fallback"}

        # 2. Thanks
        thanks = {"thanks", "thank you", "thx", "appreciate it", "thankyou"}
        if q_clean in thanks:
            reply = (
                "You're very welcome! 🍛 If you have any other cravings or want to look up more recipes later, "
                "just let me know. Happy eating!"
            )
            return {"reply": reply, "mode": "fallback"}

        # 3. Help
        help_queries = {"help", "info", "what can you do", "features", "how to use", "commands"}
        if q_clean in help_queries:
            reply = (
                "Here is how I can help you discover great food: 🌟\n\n"
                "• **Describe a craving**: Tell me what you want to eat (e.g. 'spicy noodles' or 'healthy low-calorie lunch').\n"
                "• **Filter by diet**: Toggle Vegetarian, Vegan, Gluten-free, or Jain modes in the left sidebar.\n"
                "• **Set budget & spice**: Use the sliders in the sidebar to limit prices and spice levels.\n"
                "• **Exclude allergens**: Type any ingredients you are allergic to, and I will strictly filter them out.\n\n"
                "Try typing something like: 'spicy dinner under ₹200'!"
            )
            return {"reply": reply, "mode": "fallback"}

        # 4. Acknowledgment
        acknowledgments = {"ok", "okay", "yes", "no", "sure", "fine", "yep", "nah", "cool"}
        if q_clean in acknowledgments:
            if q_clean in ("no", "nah"):
                reply = "No problem! Let me know whenever you're ready to search for something else."
            else:
                reply = "Sounds good! Tell me what you're craving, and I'll find some matches."
            return {"reply": reply, "mode": "fallback"}

        # 5. General conversational redirection
        if q_clean in ("who are you", "what are you", "how are you", "what is your name"):
            reply = (
                "I am FoodieAI, your virtual personal food companion! 🤖 "
                "I search dynamic web databases to recommend meals matching your dietary needs, budget, and cravings. "
                "What are you in the mood to eat today?"
            )
            return {"reply": reply, "mode": "fallback"}

        if not recommendations:
            reply = (
                "I couldn't find anything that perfectly matches your request right now. 🤔\n\n"
                "Could you tell me more? For example:\n"
                "• What cuisine are you in the mood for? (Indian, Chinese, Italian...)\n"
                "• Any dietary preferences? (Vegetarian, Vegan, Gluten-free)\n"
                "• Rough budget? (e.g. under ₹200)\n"
                "• Meal type? (Breakfast, Lunch, Dinner, Snack)"
            )
        elif len(recommendations) == 1:
            f = recommendations[0]
            reply = (
                f"Based on your preferences, I think **{f['name']}** would be perfect for you! 🎉\n\n"
                f"It's a {f['cuisine']} dish"
                f"{' priced at ₹' + str(int(f['average_cost'])) if f.get('average_cost') else ''}"
                f"{' with ' + str(int(f['calories'])) + ' calories' if f.get('calories') else ''}.\n\n"
                "Would you like more details, a recipe, or should I find similar options?"
            )
        else:
            names = ", ".join(f"**{f['name']}**" for f in recommendations[:3])
            reply = (
                f"Great choices ahead! Based on what you're looking for, here are my top picks: {names}.\n\n"
                f"Each one has been selected to match your preferences. "
                "Would you like more details about any of these, or should I refine the search?"
            )

        return {"reply": reply, "mode": "fallback"}
