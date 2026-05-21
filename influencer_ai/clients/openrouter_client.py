"""
influencer_ai.clients.openrouter_client
Wraps the OpenRouter chat completion API.
Used for:
  - Caption generation
  - Prompt enhancement (improve_prompt=True)
"""
from __future__ import annotations

import logging
from typing import Any

import requests

from ..exceptions import OpenRouterError
from ..utils import retry_with_backoff

logger = logging.getLogger("influencer_ai.openrouter")

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-4o-mini"   # cheapest capable model


class OpenRouterClient:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL):
        self.api_key = api_key
        self.default_model = model
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/influencer-ai",
            "X-Title": "influencer-ai",
        })

    def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        max_tokens: int = 1024,
    ) -> str:
        """
        Send a chat completion request.
        Returns the assistant's reply text.
        """
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": messages,
            "max_tokens": max_tokens,
        }
        try:
            resp = retry_with_backoff(
                self._session.post,
                f"{OPENROUTER_BASE}/chat/completions",
                json=payload,
                exceptions=(requests.RequestException,),
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            raise OpenRouterError(f"OpenRouter request failed: {exc}") from exc

    def enhance_prompt(self, user_prompt: str, media_type: str = "video") -> str:
        """
        Enhance a user-supplied prompt for AI video/image generation.
        Adds camera motion, lighting, mood, negative hints.
        Returns the enhanced prompt string.
        """
        system = (
            "You are an expert AI art director specialising in social media content. "
            "Enhance prompts for AI video/image generators without changing the core idea. "
            "Add: cinematic camera movement, lighting style, colour grade, background music mood, "
            "and negative prompt cues (what to avoid). "
            "Keep the total output under 400 words. "
            "Return ONLY the enhanced prompt — no explanations, no labels."
        )
        user = (
            f"Enhance this {media_type} generation prompt:\n\n{user_prompt}"
        )
        logger.info("Enhancing prompt via OpenRouter…")
        return self.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=600,
        )

    def generate_caption(
        self,
        topic: str,
        persona_context: str,
        language: str = "en",
        max_chars: int = 2200,
    ) -> str:
        """
        Generate an on-brand Instagram caption.
        """
        system = (
            f"{persona_context} "
            "Write engaging Instagram captions with relevant emojis. "
            f"Write only in {language}. "
            f"Maximum {max_chars} characters. "
            "Return ONLY the caption text — no hashtags, no explanations."
        )
        user = f"Write an Instagram caption about: {topic}"
        logger.info("Generating caption via OpenRouter…")
        return self.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=512,
        )
