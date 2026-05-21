"""
influencer_ai — Persona dataclass
"""
from __future__ import annotations

from dataclasses import dataclass, field


MAX_REFERENCE_IMAGES = 5  # max images kept in the sliding window


@dataclass
class Persona:
    name: str
    gender: str = "unspecified"
    age: int | None = None
    niche: str = "lifestyle"
    tone: str = "friendly"
    language: str = "en"
    sample_images: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    def to_prompt_context(self) -> str:
        """
        Returns a concise natural-language description of the influencer
        that is injected into every AI generation prompt so captions and
        visuals stay on-brand.
        """
        age_str = f"{self.age}-year-old " if self.age else ""
        gender_str = f"{self.gender} " if self.gender != "unspecified" else ""
        parts = [
            f"You are generating content for {self.name}, "
            f"a {age_str}{gender_str}{self.niche} influencer.",
            f"Tone: {self.tone}.",
            f"Language: {self.language}.",
        ]
        if self.extra:
            for k, v in self.extra.items():
                parts.append(f"{k}: {v}.")
        return " ".join(parts)

    def effective_reference_images(self, post_history: list[str]) -> list[str]:
        """
        Returns up to MAX_REFERENCE_IMAGES reference image URLs:
        - persona.sample_images take priority
        - filled with the most recent post history images
        """
        combined = list(self.sample_images)
        for url in reversed(post_history):
            if url not in combined:
                combined.append(url)
            if len(combined) >= MAX_REFERENCE_IMAGES:
                break
        return combined[:MAX_REFERENCE_IMAGES]
