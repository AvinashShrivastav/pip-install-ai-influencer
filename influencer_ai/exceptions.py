"""
influencer_ai — exceptions
"""


class InfluencerAIError(Exception):
    """Base exception for all influencer-ai errors."""


class PersonaNotSetError(InfluencerAIError):
    """Raised when a post method is called before set_persona()."""


# ── Kie.ai ────────────────────────────────────────────────────────────────────

class KieAPIError(InfluencerAIError):
    """Non-200 response from the Kie.ai API."""
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class KieTaskFailed(InfluencerAIError):
    """A Kie.ai generation task finished with status = failed."""


class KieTaskTimeout(InfluencerAIError):
    """Polling timed out before a Kie.ai task completed."""


class InsufficientCreditsError(KieAPIError):
    """Kie.ai returned 402 — not enough credits."""


# ── Instagram ─────────────────────────────────────────────────────────────────

class InstagramAPIError(InfluencerAIError):
    """Non-200 response from the Meta Graph API."""
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class InstagramContainerTimeout(InfluencerAIError):
    """Polling timed out waiting for Instagram to finish processing media."""


# ── Cloudinary ────────────────────────────────────────────────────────────────

class CloudinaryUploadError(InfluencerAIError):
    """Cloudinary upload failed."""


# ── OpenRouter ────────────────────────────────────────────────────────────────

class OpenRouterError(InfluencerAIError):
    """OpenRouter API call failed."""
