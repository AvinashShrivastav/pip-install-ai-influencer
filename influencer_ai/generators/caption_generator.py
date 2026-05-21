"""
influencer_ai.generators.caption_generator
Generates on-brand Instagram captions.
Primary: OpenRouter (cheap LLM)
Fallback: Kie.ai chat API
"""
from __future__ import annotations

import logging

from ..clients.openrouter_client import OpenRouterClient
from ..clients.kie_client import KieClient
from ..persona import Persona
from ..utils import build_caption

logger = logging.getLogger("influencer_ai.caption")

KIE_CHAT_PATH = "/api/v1/chat/completions"


class CaptionGenerator:
    def __init__(
        self,
        openrouter_client: OpenRouterClient | None,
        kie_client: KieClient,
    ):
        self._openrouter = openrouter_client
        self._kie = kie_client

    def generate(
        self,
        topic: str,
        persona: Persona,
        hashtags: list[str] | None = None,
    ) -> str:
        """
        Generate an on-brand caption for *topic*.
        Returns caption text with hashtags appended.
        """
        if self._openrouter:
            caption_text = self._openrouter.generate_caption(
                topic=topic,
                persona_context=persona.to_prompt_context(),
                language=persona.language,
            )
        else:
            caption_text = self._kie_fallback_caption(topic, persona)

        return build_caption(caption_text, hashtags or [])

    # ── Kie.ai chat fallback ──────────────────────────────────────────────────

    def _kie_fallback_caption(self, topic: str, persona: Persona) -> str:
        """Use Kie.ai's chat endpoint when OpenRouter is not configured."""
        import requests

        prompt = (
            f"{persona.to_prompt_context()} "
            f"Write an Instagram caption about: {topic}. "
            "Include emojis. Max 2200 characters. "
            "Return ONLY the caption."
        )
        try:
            resp = self._kie._session.post(
                "https://api.kie.ai/api/v1/chat/completions",
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": 512,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            logger.warning("Kie chat fallback failed (%s). Using bare topic.", exc)
            return topic
