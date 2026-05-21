"""
influencer_ai.generators.video_generator
Two-step video pipeline:
  Step 1 — ImageGenerator: influencer in the described scene
  Step 2 — Grok image-to-video: animate the scene image
"""
from __future__ import annotations

import logging

from ..clients.kie_client import KieClient
from ..clients.cloudinary_client import CloudinaryClient
from ..clients.openrouter_client import OpenRouterClient
from ..generators.image_generator import ImageGenerator
from ..persona import Persona

logger = logging.getLogger("influencer_ai.video_gen")

DEFAULT_VIDEO_MODEL = "grok-imagine/image-to-video"
DEFAULT_DURATION = 15      # seconds (15 s, 720p per user preference)
DEFAULT_RESOLUTION = "720p"


class VideoGenerator:
    def __init__(
        self,
        kie: KieClient,
        cloudinary: CloudinaryClient,
        image_generator: ImageGenerator,
        openrouter: OpenRouterClient | None = None,
    ):
        self._kie = kie
        self._cloudinary = cloudinary
        self._image_gen = image_generator
        self._openrouter = openrouter

    def generate(
        self,
        prompt: str,
        persona: Persona,
        post_history: list[str],
        model: str = DEFAULT_VIDEO_MODEL,
        aspect_ratio: str = "9:16",
        duration: int = DEFAULT_DURATION,
        resolution: str = DEFAULT_RESOLUTION,
        improve_prompt: bool = False,
    ) -> str:
        """
        Full two-step pipeline:
          1. Generate influencer image in the described scene.
          2. Animate it into a video with Grok image-to-video.
        Returns a permanent Cloudinary video URL.
        """
        # ── Step 1: enhance prompt if requested ──────────────────────────────
        effective_prompt = prompt
        if improve_prompt and self._openrouter:
            effective_prompt = self._openrouter.enhance_prompt(prompt, media_type="video")
            logger.info("Prompt enhanced for video.")

        # ── Step 2: generate scene image of the influencer ───────────────────
        logger.info("Step 1/2: Generating scene image…")
        scene_image_url = self._image_gen.generate(
            prompt=effective_prompt,
            persona=persona,
            post_history=post_history,
            # Use portrait aspect to match video frame
            aspect_ratio="9:16" if aspect_ratio == "9:16" else "16:9",
            improve_prompt=False,  # already enhanced above if needed
        )

        # ── Step 3: upload scene image to Kie CDN (image-to-video needs a Kie URL) ──
        logger.info("Step 2/2: Uploading scene image to Kie CDN…")
        kie_image_url = self._kie.upload_file_url(scene_image_url)

        # ── Step 4: submit Grok image-to-video task ──────────────────────────
        logger.info("Submitting Grok image-to-video task…")
        input_data: dict = {
            "image_urls": [kie_image_url],
            "prompt": effective_prompt,
            "mode": "normal",
            "duration": str(duration),
            "resolution": resolution,
            "aspect_ratio": aspect_ratio,
        }
        task_id = self._kie.create_task(DEFAULT_VIDEO_MODEL, input_data)
        task = self._kie.poll_until_done(task_id, timeout=900)  # video takes longer

        # ── Step 5: extract video URL, download, rehost on Cloudinary ────────
        kie_video_url = self._extract_video_url(task)
        download_url = self._kie.get_download_url(kie_video_url)
        permanent_url = self._cloudinary.upload_from_url(download_url, resource_type="video")
        logger.info("Video ready: %s", permanent_url[:80])
        return permanent_url

    def _extract_video_url(self, task: dict) -> str:
        """
        Extract video output URL from a completed Kie task.
        The API returns resultJson as a JSON string: {"resultUrls": ["https://..."]}
        """
        import json
        result_json_str = task.get("resultJson", "")
        if result_json_str:
            try:
                result = json.loads(result_json_str)
                urls = result.get("resultUrls") or []
                if urls:
                    return urls[0]
            except (json.JSONDecodeError, TypeError):
                pass
        raise ValueError(
            f"Could not extract video URL from task. resultJson={task.get('resultJson')!r}, "
            f"state={task.get('state')!r}"
        )
