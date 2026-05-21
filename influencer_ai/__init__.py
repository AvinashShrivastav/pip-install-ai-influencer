"""influencer_ai — AI-powered Instagram influencer package."""

from .influencer import Influencer
from .persona import Persona
from .exceptions import (
    InfluencerAIError,
    PersonaNotSetError,
    KieAPIError,
    KieTaskFailed,
    KieTaskTimeout,
    InsufficientCreditsError,
    InstagramAPIError,
    CloudinaryUploadError,
    OpenRouterError,
)

__all__ = [
    "Influencer",
    "Persona",
    "InfluencerAIError",
    "PersonaNotSetError",
    "KieAPIError",
    "KieTaskFailed",
    "KieTaskTimeout",
    "InsufficientCreditsError",
    "InstagramAPIError",
    "CloudinaryUploadError",
    "OpenRouterError",
]

__version__ = "0.1.0"
