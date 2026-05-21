"""
influencer_ai — shared utilities
"""
from __future__ import annotations

import time
import logging
from datetime import datetime
from functools import wraps
from typing import Callable, TypeVar, Any

logger = logging.getLogger("influencer_ai")

T = TypeVar("T")


def retry_with_backoff(
    func: Callable[..., T],
    *args,
    max_attempts: int = 3,
    base_delay: float = 2.0,
    exceptions: tuple = (Exception,),
    **kwargs,
) -> T:
    """
    Call *func* with exponential back-off on failure.
    Raises the last exception if all attempts are exhausted.
    """
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return func(*args, **kwargs)
        except exceptions as exc:
            last_exc = exc
            if attempt < max_attempts - 1:
                delay = base_delay ** (attempt + 1)
                logger.warning(
                    "Attempt %d/%d failed (%s). Retrying in %.1fs…",
                    attempt + 1, max_attempts, exc, delay,
                )
                time.sleep(delay)
    raise last_exc  # type: ignore[misc]


def parse_schedule(schedule: str | None) -> datetime | None:
    """
    Parse a user-supplied schedule string like '2025-06-01 07:00' into a
    timezone-naive datetime.  Returns None if schedule is None.
    """
    if schedule is None:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(schedule, fmt)
        except ValueError:
            continue
    raise ValueError(
        f"Unrecognised schedule format: {schedule!r}. "
        "Use 'YYYY-MM-DD HH:MM' (e.g. '2025-06-01 07:00')."
    )


def build_caption(caption_text: str, hashtags: list[str]) -> str:
    """Append hashtags to a caption string."""
    if not hashtags:
        return caption_text
    tag_block = " ".join(
        h if h.startswith("#") else f"#{h}" for h in hashtags
    )
    return f"{caption_text}\n\n{tag_block}"
