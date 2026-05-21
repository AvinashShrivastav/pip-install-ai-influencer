"""
influencer_ai.clients.cloudinary_client
Wraps the Cloudinary SDK for permanent media hosting.
Kie.ai URLs expire in 20 minutes; Cloudinary URLs are permanent.
"""
from __future__ import annotations

import logging

import cloudinary
import cloudinary.uploader

from ..exceptions import CloudinaryUploadError

logger = logging.getLogger("influencer_ai.cloudinary")


class CloudinaryClient:
    def __init__(
        self,
        cloud_name: str,
        api_key: str,
        api_secret: str,
    ):
        cloudinary.config(
            cloud_name=cloud_name,
            api_key=api_key,
            api_secret=api_secret,
            secure=True,
        )
        self._configured = True

    def upload_from_url(
        self,
        url: str,
        resource_type: str = "auto",
        folder: str = "influencer_ai",
    ) -> str:
        """
        Download *url* locally then upload the raw bytes to Cloudinary.
        resource_type="auto" (default) sniffs Content-Type from the response
        so PNG/JPEG/MP4 are all handled correctly without the caller knowing.
        """
        import io
        import requests as _req

        try:
            logger.info("Downloading from Kie CDN: %s…", url[:80])
            resp = _req.get(url, timeout=120)
            resp.raise_for_status()

            # Auto-detect resource type from Content-Type if not overridden
            if resource_type == "auto":
                ct = resp.headers.get("Content-Type", "")
                if "video" in ct:
                    resource_type = "video"
                else:
                    resource_type = "image"
                logger.debug("Detected resource_type=%s from Content-Type: %s", resource_type, ct)

            file_bytes = io.BytesIO(resp.content)
            logger.info(
                "Uploading %d KB to Cloudinary (resource_type=%s)…",
                len(resp.content) // 1024, resource_type,
            )
            result = cloudinary.uploader.upload(
                file_bytes,
                resource_type=resource_type,
                folder=folder,
            )
            permanent_url: str = result["secure_url"]
            logger.info("Cloudinary upload done: %s", permanent_url)
            return permanent_url
        except Exception as exc:
            raise CloudinaryUploadError(
                f"Cloudinary upload failed for {url[:80]}: {exc}"
            ) from exc

    def upload_from_file(
        self,
        file_path: str,
        resource_type: str = "image",
        folder: str = "influencer_ai",
    ) -> str:
        """
        Upload a local file to Cloudinary.
        Returns the permanent Cloudinary secure URL.
        """
        try:
            logger.info("Uploading local file to Cloudinary: %s", file_path)
            result = cloudinary.uploader.upload(
                file_path,
                resource_type=resource_type,
                folder=folder,
            )
            permanent_url: str = result["secure_url"]
            logger.info("Cloudinary upload done: %s", permanent_url)
            return permanent_url
        except Exception as exc:
            raise CloudinaryUploadError(
                f"Cloudinary upload failed for {file_path}: {exc}"
            ) from exc
