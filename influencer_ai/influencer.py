"""
influencer_ai.influencer
Main public interface — the Influencer class.
"""
from __future__ import annotations

import os
import logging
from typing import Any

from dotenv import load_dotenv

from .persona import Persona
from .exceptions import PersonaNotSetError
from .utils import parse_schedule, build_caption
from .scheduler import PostScheduler
from .clients.kie_client import KieClient
from .clients.cloudinary_client import CloudinaryClient
from .clients.openrouter_client import OpenRouterClient
from .clients.instagram_client import InstagramClient
from .generators.caption_generator import CaptionGenerator
from .generators.image_generator import ImageGenerator
from .generators.video_generator import VideoGenerator

load_dotenv()
logger = logging.getLogger("influencer_ai")


class Influencer:
    """
    AI-powered Instagram influencer.

    Usage::

        from influencer_ai import Influencer

        kai = Influencer(
            instagram_access_token="...",
            instagram_user_id="...",
            kie_api_key="...",
            cloudinary_cloud_name="...",
            cloudinary_api_key="...",
            cloudinary_api_secret="...",
        )
        kai.set_persona(name="Kai", niche="fitness", sample_images=["https://..."])
        kai.post_reel(prompt="Morning yoga on the beach", caption="auto")
    """

    def __init__(
        self,
        instagram_access_token: str | None = None,
        instagram_user_id: str | None = None,
        kie_api_key: str | None = None,
        openrouter_api_key: str | None = None,
        cloudinary_cloud_name: str | None = None,
        cloudinary_api_key: str | None = None,
        cloudinary_api_secret: str | None = None,
        kie_callback_url: str | None = None,  # optional webhook URL
    ):
        # ── Resolve credentials (args > env vars) ─────────────────────────────
        ig_token  = instagram_access_token  or os.getenv("INSTAGRAM_ACCESS_TOKEN")
        ig_uid    = instagram_user_id       or os.getenv("INSTAGRAM_USER_ID")
        kie_key   = kie_api_key             or os.getenv("KIE_API_KEY")
        or_key    = openrouter_api_key      or os.getenv("OPENROUTER_API_KEY")
        cld_name  = cloudinary_cloud_name   or os.getenv("CLOUDINARY_CLOUD_NAME")
        cld_key   = cloudinary_api_key      or os.getenv("CLOUDINARY_API_KEY")
        cld_sec   = cloudinary_api_secret   or os.getenv("CLOUDINARY_API_SECRET")

        if not ig_token:
            raise ValueError("instagram_access_token is required.")
        if not ig_uid:
            raise ValueError("instagram_user_id is required.")
        if not kie_key:
            raise ValueError("kie_api_key is required.")
        if not all([cld_name, cld_key, cld_sec]):
            raise ValueError(
                "cloudinary_cloud_name, cloudinary_api_key, and "
                "cloudinary_api_secret are all required."
            )

        # ── Build clients ─────────────────────────────────────────────────────
        self._kie      = KieClient(kie_key, callback_url=kie_callback_url)  # type: ignore[arg-type]
        self._cdn      = CloudinaryClient(cld_name, cld_key, cld_sec)       # type: ignore[arg-type]
        self._ig       = InstagramClient(ig_token, ig_uid)
        self._or       = OpenRouterClient(or_key) if or_key else None

        # ── Build generators ──────────────────────────────────────────────────
        self._img_gen  = ImageGenerator(self._kie, self._cdn, self._or)
        self._vid_gen  = VideoGenerator(self._kie, self._cdn, self._img_gen, self._or)
        self._cap_gen  = CaptionGenerator(self._or, self._kie)

        # ── Scheduler & state ─────────────────────────────────────────────────
        self._scheduler    = PostScheduler()
        self._persona: Persona | None = None
        self._post_history: list[str] = []  # permanent image URLs of past posts

    # ══════════════════════════════════════════════════════════════════════════
    #  Persona
    # ══════════════════════════════════════════════════════════════════════════

    def set_persona(
        self,
        name: str,
        gender: str = "unspecified",
        age: int | None = None,
        niche: str = "lifestyle",
        tone: str = "friendly",
        language: str = "en",
        sample_images: list[str] | None = None,
        **extra_fields,
    ) -> None:
        """
        Define the influencer's identity. Call before any post_*() method.

        sample_images accepts:
          - Public HTTPS URLs
          - Local file paths (auto-uploaded to Cloudinary)
        """
        resolved: list[str] = []
        for item in (sample_images or []):
            if item.startswith("http://") or item.startswith("https://"):
                resolved.append(item)
            else:
                # Local file path — upload to Cloudinary
                import os
                if not os.path.isfile(item):
                    raise FileNotFoundError(f"sample_images: file not found: {item}")
                logger.info("Uploading local reference image: %s", item)
                url = self._cdn.upload_from_file(item, folder="influencer_ai/persona")
                logger.info("Reference image uploaded: %s", url[:80])
                resolved.append(url)

        self._persona = Persona(
            name=name,
            gender=gender,
            age=age,
            niche=niche,
            tone=tone,
            language=language,
            sample_images=resolved,
            extra=extra_fields,
        )
        logger.info("Persona set: %s (%d reference image(s))", name, len(resolved))

    def _require_persona(self) -> Persona:
        if self._persona is None:
            raise PersonaNotSetError(
                "Call set_persona() before posting."
            )
        return self._persona

    # ══════════════════════════════════════════════════════════════════════════
    #  post_reel
    # ══════════════════════════════════════════════════════════════════════════

    def post_reel(
        self,
        prompt: str | None = None,
        video_url: str | None = None,
        caption: str = "auto",
        hashtags: list[str] | None = None,
        model: str = "grok-imagine/image-to-video",
        aspect_ratio: str = "9:16",
        duration: int = 15,
        resolution: str = "720p",
        improve_prompt: bool = False,
        schedule: str | None = None,
    ) -> dict:
        """
        Post a Reel.
        - *prompt*: generate video with the two-step AI pipeline.
        - *video_url*: post a pre-made video URL directly.
        At least one of prompt or video_url must be supplied.
        """
        persona = self._require_persona()
        run_at = parse_schedule(schedule)

        params = dict(
            prompt=prompt, video_url=video_url, caption=caption,
            hashtags=hashtags or [], model=model, aspect_ratio=aspect_ratio,
            duration=duration, resolution=resolution, improve_prompt=improve_prompt,
        )
        if run_at:
            job_id = self._scheduler.schedule(
                self._execute_reel, args=[persona, params], run_at=run_at
            )
            return {"scheduled": True, "job_id": job_id, "run_at": str(run_at)}
        return self._execute_reel(persona, params)

    def _execute_reel(self, persona: Persona, params: dict) -> dict:
        prompt      = params["prompt"]
        video_url   = params.get("video_url")
        caption_arg = params.get("caption", "auto")
        hashtags    = params.get("hashtags", [])
        model       = params.get("model", "grok-imagine/image-to-video")
        aspect_ratio = params.get("aspect_ratio", "9:16")
        duration    = params.get("duration", 15)
        resolution  = params.get("resolution", "720p")
        improve     = params.get("improve_prompt", False)

        if not prompt and not video_url:
            raise ValueError("post_reel requires either prompt= or video_url=.")

        # 1. Caption
        topic = prompt or "lifestyle content"
        final_caption = (
            self._cap_gen.generate(topic, persona, hashtags)
            if caption_arg == "auto"
            else build_caption(caption_arg, hashtags)
        )

        # 2. Video
        if video_url:
            permanent_video = self._cdn.upload_from_url(video_url, resource_type="video")
        else:
            permanent_video = self._vid_gen.generate(
                prompt=prompt,  # type: ignore[arg-type]
                persona=persona,
                post_history=self._post_history,
                model=model,
                aspect_ratio=aspect_ratio,
                duration=duration,
                resolution=resolution,
                improve_prompt=improve,
            )

        # 3. Post to Instagram
        container_id = self._ig.create_reel_container(permanent_video, final_caption)
        self._ig.poll_until_ready(container_id)
        post_id = self._ig.publish_container(container_id)

        logger.info("Reel posted: %s", post_id)
        return {"post_id": post_id, "video_url": permanent_video, "caption": final_caption}

    # ══════════════════════════════════════════════════════════════════════════
    #  post_image
    # ══════════════════════════════════════════════════════════════════════════

    def post_image(
        self,
        prompt: str | None = None,
        image_url: str | None = None,
        caption: str = "auto",
        hashtags: list[str] | None = None,
        model: str = "gpt-image-2-image-to-image",
        aspect_ratio: str = "1:1",
        improve_prompt: bool = False,
        schedule: str | None = None,
    ) -> dict:
        """
        Post an image.
        - *prompt*: AI-generate the image using persona's reference images.
        - *image_url*: post a pre-made image URL directly.
        """
        persona = self._require_persona()
        run_at = parse_schedule(schedule)

        params = dict(
            prompt=prompt, image_url=image_url, caption=caption,
            hashtags=hashtags or [], model=model, aspect_ratio=aspect_ratio,
            improve_prompt=improve_prompt,
        )
        if run_at:
            job_id = self._scheduler.schedule(
                self._execute_image, args=[persona, params], run_at=run_at
            )
            return {"scheduled": True, "job_id": job_id, "run_at": str(run_at)}
        return self._execute_image(persona, params)

    def _execute_image(self, persona: Persona, params: dict) -> dict:
        prompt      = params.get("prompt")
        image_url   = params.get("image_url")
        caption_arg = params.get("caption", "auto")
        hashtags    = params.get("hashtags", [])
        model       = params.get("model", "gpt-image-2-image-to-image")
        aspect_ratio = params.get("aspect_ratio", "1:1")
        improve     = params.get("improve_prompt", False)

        if not prompt and not image_url:
            raise ValueError("post_image requires either prompt= or image_url=.")

        topic = prompt or "lifestyle photo"
        final_caption = (
            self._cap_gen.generate(topic, persona, hashtags)
            if caption_arg == "auto"
            else build_caption(caption_arg, hashtags)
        )

        if image_url:
            permanent_image = self._cdn.upload_from_url(image_url, resource_type="image")
        else:
            permanent_image = self._img_gen.generate(
                prompt=prompt,  # type: ignore[arg-type]
                persona=persona,
                post_history=self._post_history,
                model=model,
                aspect_ratio=aspect_ratio,
                improve_prompt=improve,
            )

        # Store in history for future reference consistency
        self._post_history.append(permanent_image)

        container_id = self._ig.create_image_container(permanent_image, final_caption)
        self._ig.poll_until_ready(container_id)   # wait for FINISHED before publishing
        post_id = self._ig.publish_container(container_id)

        logger.info("Image posted: %s", post_id)
        return {"post_id": post_id, "image_url": permanent_image, "caption": final_caption}

    # ══════════════════════════════════════════════════════════════════════════
    #  post_carousel
    # ══════════════════════════════════════════════════════════════════════════

    def post_carousel(
        self,
        images: list[str] | None = None,
        prompts: list[str] | None = None,
        caption: str = "auto",
        hashtags: list[str] | None = None,
        improve_prompt: bool = False,
        schedule: str | None = None,
    ) -> dict:
        """
        Post a carousel.
        - *prompts*: AI-generate each slide. All slides share a consistent theme
          so the influencer looks the same across all frames (same outfit, setting).
        - *images*: list of pre-made image URLs.
        """
        persona = self._require_persona()
        run_at = parse_schedule(schedule)

        if not images and not prompts:
            raise ValueError("post_carousel requires either images= or prompts=.")

        params = dict(
            images=images, prompts=prompts, caption=caption,
            hashtags=hashtags or [], improve_prompt=improve_prompt,
        )
        if run_at:
            job_id = self._scheduler.schedule(
                self._execute_carousel, args=[persona, params], run_at=run_at
            )
            return {"scheduled": True, "job_id": job_id, "run_at": str(run_at)}
        return self._execute_carousel(persona, params)

    def _execute_carousel(self, persona: Persona, params: dict) -> dict:
        images      = params.get("images") or []
        prompts     = params.get("prompts") or []
        caption_arg = params.get("caption", "auto")
        hashtags    = params.get("hashtags", [])
        improve     = params.get("improve_prompt", False)

        # Build a shared theme_context from the first prompt so all carousel
        # slides look visually consistent (same outfit, setting, style).
        theme_context: str | None = None
        if prompts:
            theme_context = prompts[0]  # anchor the visual theme to slide 1

        permanent_images: list[str] = []

        # AI-generate each slide with shared theme_context
        for p in prompts:
            img_url = self._img_gen.generate(
                prompt=p,
                persona=persona,
                post_history=self._post_history,
                improve_prompt=improve,
                theme_context=theme_context,  # ← consistency anchor
            )
            permanent_images.append(img_url)

        # Upload pre-made images to Cloudinary
        for url in images:
            permanent_images.append(
                self._cdn.upload_from_url(url, resource_type="image")
            )

        topic = prompts[0] if prompts else "carousel post"
        final_caption = (
            self._cap_gen.generate(topic, persona, hashtags)
            if caption_arg == "auto"
            else build_caption(caption_arg, hashtags)
        )

        # Create Instagram carousel
        child_ids = [
            self._ig.create_image_container(url, is_carousel_item=True)
            for url in permanent_images
        ]
        parent_id = self._ig.create_carousel_container(child_ids, final_caption)
        self._ig.poll_until_ready(parent_id)      # wait for FINISHED before publishing
        post_id = self._ig.publish_container(parent_id)

        # Update history with first carousel image
        if permanent_images:
            self._post_history.append(permanent_images[0])

        logger.info("Carousel posted: %s", post_id)
        return {
            "post_id": post_id,
            "images": permanent_images,
            "caption": final_caption,
        }

    # ══════════════════════════════════════════════════════════════════════════
    #  send_message  (v2 — requires instagram_manage_messages permission)
    # ══════════════════════════════════════════════════════════════════════════

    def send_message(self, user_id: str, text: str) -> dict:
        """
        Send a DM to *user_id*.
        Requires instagram_manage_messages permission + a linked Facebook Page.
        """
        message_id = self._ig.send_message(user_id, text)
        return {"message_id": message_id}

    # ══════════════════════════════════════════════════════════════════════════
    #  Utilities
    # ══════════════════════════════════════════════════════════════════════════

    def get_credits(self) -> float:
        """Return remaining Kie.ai credits."""
        return self._kie.get_credits()

    def list_scheduled_posts(self) -> list[dict]:
        """Return all pending scheduled jobs."""
        return self._scheduler.list_jobs()

    def cancel_scheduled_post(self, job_id: str) -> None:
        """Cancel a scheduled post by job_id."""
        self._scheduler.cancel(job_id)
