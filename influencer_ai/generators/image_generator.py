"""
influencer_ai.generators.image_generator
Generates images via Kie.ai using the influencer's reference images.
Default model: gpt-image-2-image-to-image (supports reference inputs)
"""
from __future__ import annotations

import logging

from ..clients.kie_client import KieClient
from ..clients.cloudinary_client import CloudinaryClient
from ..clients.openrouter_client import OpenRouterClient
from ..persona import Persona

logger = logging.getLogger("influencer_ai.image_gen")

DEFAULT_IMAGE_MODEL = "gpt-image-2-image-to-image"


class ImageGenerator:
    def __init__(
        self,
        kie: KieClient,
        cloudinary: CloudinaryClient,
        openrouter: OpenRouterClient | None = None,
    ):
        self._kie = kie
        self._cloudinary = cloudinary
        self._openrouter = openrouter

    def generate(
        self,
        prompt: str,
        persona: Persona,
        post_history: list[str],
        model: str = DEFAULT_IMAGE_MODEL,
        aspect_ratio: str = "1:1",
        improve_prompt: bool = False,
        resolution: str = "1K",
        theme_context: str | None = None,
    ) -> str:
        """
        Generate an image of the influencer and return a permanent Cloudinary URL.

        *theme_context* is used for carousel consistency — it is prepended to
        the prompt so all slides share the same visual theme (outfit, setting, etc.)
        """
        # 1. Optionally enhance the prompt
        effective_prompt = prompt
        if improve_prompt and self._openrouter:
            effective_prompt = self._openrouter.enhance_prompt(prompt, media_type="image")
            logger.info("Prompt enhanced.")

        # 2. Prepend persona + optional theme context
        full_prompt = persona.to_prompt_context()
        if theme_context:
            full_prompt += f" Theme: {theme_context}."
        full_prompt += f" {effective_prompt}"

        # 3. Get reference images (sample + recent posts, max 5)
        ref_images = persona.effective_reference_images(post_history)
        logger.info(
            "Generating image with model=%s, %d reference image(s)…",
            model, len(ref_images),
        )

        # 4. Upload reference images to Kie's own CDN.
        #    Kie.ai cannot fetch external URLs (Cloudinary / R2) — it requires
        #    files hosted on its own CDN (same issue that affects the video step).
        if ref_images:
            logger.info("Uploading %d reference image(s) to Kie CDN…", len(ref_images))
            kie_ref_urls = []
            for url in ref_images:
                kie_url = self._kie.upload_file_url(url)
                kie_ref_urls.append(kie_url)
                logger.debug("  %s → %s", url[:60], kie_url[:60])
        else:
            kie_ref_urls = []

        # 5. Build Kie task payload
        input_data: dict = {
            "prompt": full_prompt,
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
        }
        if kie_ref_urls:
            input_data["input_urls"] = kie_ref_urls

        # 6. Submit & poll
        task_id = self._kie.create_task(model, input_data)
        task = self._kie.poll_until_done(task_id)

        # 7. Extract URL from resultJson, download, re-host on Cloudinary
        kie_image_url = self._extract_url(task)

        # 7. Get a 20-min download URL then upload to Cloudinary for permanence
        download_url = self._kie.get_download_url(kie_image_url)
        permanent_url = self._cloudinary.upload_from_url(download_url, resource_type="image")
        logger.info("Image ready: %s", permanent_url[:80])
        return permanent_url

    def _extract_url(self, task: dict) -> str:
        """
        Extract the primary output URL from a completed Kie task.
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
            f"Could not extract output URL from task. resultJson={task.get('resultJson')!r}, "
            f"state={task.get('state')!r}"
        )
