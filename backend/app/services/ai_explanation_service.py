"""
FoodieAI – AI Explanation Service (Phase 1)
Responsible strictly for generating natural language explanations for dishes.
Does NOT execute search queries or generate new dishes out of context.
"""

import logging
import time
from typing import Optional, List, Dict
from flask import current_app

from .ai_service import SYSTEM_PROMPT, AIService

logger = logging.getLogger(__name__)


class AIExplanationService:
    """Invokes LLM to construct conversational copy explaining the matches."""

    def __init__(self, api_key: str, model: str = "llama-3.3-70b-versatile"):
        self.api_key = api_key
        self.model = model
        self._ai_service = AIService(api_key, model)

    def generate_explanation(
        self,
        user_message: str,
        recommendations: List[Dict],
        conversation_history: List[Dict],
        preferences: Optional[Dict] = None,
    ) -> Dict:
        """
        Takes matched recommendations and structures them into a conversational AI response.
        """
        # Under the hood, we can delegate the prompt creation and calling logic to the underlying AI wrapper
        # while keeping the explanation service as the primary interface.
        try:
            return self._ai_service.generate_response(
                user_message=user_message,
                recommendations=recommendations,
                conversation_history=conversation_history,
                preferences=preferences,
            )
        except Exception as exc:
            logger.error("[AIExplanationService] LLM call failed: %s", exc)
            return self._ai_service._fallback_response(
                user_message=user_message,
                recommendations=recommendations,
                reason="api_error",
            )
