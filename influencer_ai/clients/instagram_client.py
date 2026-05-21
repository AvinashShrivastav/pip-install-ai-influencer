"""
influencer_ai.clients.instagram_client
Wraps Meta's Graph API for Instagram posting.
Graph API v21.0 — https://graph.facebook.com/v21.0
"""
from __future__ import annotations

import time
import logging

import requests

from ..exceptions import InstagramAPIError, InstagramContainerTimeout
from ..utils import retry_with_backoff

logger = logging.getLogger("influencer_ai.instagram")

GRAPH_BASE = "https://graph.facebook.com/v21.0"

# Container status values from Instagram
_CONTAINER_READY = "FINISHED"
_CONTAINER_FAILED = {"ERROR", "EXPIRED"}


class InstagramClient:
    def __init__(self, access_token: str, user_id: str):
        self.access_token = access_token
        self.user_id = user_id
        self._session = requests.Session()

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _params(self, extra: dict | None = None) -> dict:
        p = {"access_token": self.access_token}
        if extra:
            p.update(extra)
        return p

    def _post(self, path: str, data: dict) -> dict:
        url = f"{GRAPH_BASE}{path}"
        resp = retry_with_backoff(
            self._session.post,
            url,
            params={"access_token": self.access_token},
            json=data,
            exceptions=(requests.RequestException,),
        )
        return self._handle(resp)

    def _get(self, path: str, params: dict | None = None) -> dict:
        url = f"{GRAPH_BASE}{path}"
        resp = retry_with_backoff(
            self._session.get,
            url,
            params=self._params(params),
            exceptions=(requests.RequestException,),
        )
        return self._handle(resp)

    def _handle(self, resp: requests.Response) -> dict:
        try:
            data = resp.json()
        except Exception:
            resp.raise_for_status()
            raise InstagramAPIError(f"Non-JSON response: {resp.text[:200]}", resp.status_code)
        if "error" in data:
            err = data["error"]
            raise InstagramAPIError(
                f"Instagram API error {err.get('code')}: {err.get('message')}",
                err.get("code"),
            )
        return data

    # ── Reel ─────────────────────────────────────────────────────────────────

    def create_reel_container(self, video_url: str, caption: str) -> str:
        """Stage a Reel. Returns creation_id (container ID).
        
        Correct endpoint: POST /{user_id}/media with media_type=REELS
        (NOT /{user_id}/reels — that path does not exist in Graph API)
        """
        logger.info("Creating Reel container…")
        data = self._post(
            f"/{self.user_id}/media",
            {
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "share_to_feed": True,
            },
        )
        container_id: str = data["id"]
        logger.info("Reel container created: %s", container_id)
        return container_id

    # ── Image ─────────────────────────────────────────────────────────────────

    def create_image_container(
        self,
        image_url: str,
        caption: str = "",
        is_carousel_item: bool = False,
    ) -> str:
        """Stage an image post or carousel child. Returns container ID."""
        payload: dict = {"image_url": image_url}
        if is_carousel_item:
            payload["is_carousel_item"] = True
        else:
            payload["caption"] = caption
        logger.info("Creating image container (carousel_item=%s)…", is_carousel_item)
        data = self._post(f"/{self.user_id}/media", payload)
        return data["id"]

    # ── Carousel ─────────────────────────────────────────────────────────────

    def create_carousel_container(
        self, child_ids: list[str], caption: str
    ) -> str:
        """Create a parent carousel container from a list of child IDs."""
        logger.info("Creating carousel container with %d items…", len(child_ids))
        data = self._post(
            f"/{self.user_id}/media",
            {
                "media_type": "CAROUSEL",
                "children": ",".join(child_ids),
                "caption": caption,
            },
        )
        return data["id"]

    # ── Publish ───────────────────────────────────────────────────────────────

    def publish_container(self, creation_id: str) -> str:
        """Publish a staged container. Returns the final media ID."""
        logger.info("Publishing container %s…", creation_id)
        data = self._post(
            f"/{self.user_id}/media_publish",
            {"creation_id": creation_id},
        )
        post_id: str = data["id"]
        logger.info("Published! Post ID: %s", post_id)
        return post_id

    # ── Container status polling ──────────────────────────────────────────────

    def poll_until_ready(
        self,
        container_id: str,
        timeout: int = 300,
        poll_interval: int = 10,
    ) -> None:
        """
        Poll container status until Instagram finishes processing the media.
        Raises InstagramContainerTimeout or InstagramAPIError on failure.
        """
        deadline = time.time() + timeout
        logger.info("Waiting for container %s to be ready…", container_id)
        while time.time() < deadline:
            data = self._get(
                f"/{container_id}",
                {"fields": "status_code,status"},
            )
            status: str = data.get("status_code", "")
            logger.debug("Container %s status: %s", container_id, status)
            if status == _CONTAINER_READY:
                return
            if status in _CONTAINER_FAILED:
                raise InstagramAPIError(
                    f"Container {container_id} failed with status: {status}"
                )
            time.sleep(poll_interval)

        raise InstagramContainerTimeout(
            f"Container {container_id} not ready after {timeout}s."
        )

    # ── DM (v2) ───────────────────────────────────────────────────────────────

    def send_message(self, recipient_id: str, text: str) -> str:
        """
        Send a DM via Instagram Messaging API.
        Requires instagram_manage_messages permission + linked Facebook Page.
        """
        logger.info("Sending DM to %s…", recipient_id)
        data = self._post(
            "/me/messages",
            {
                "recipient": {"id": recipient_id},
                "message": {"text": text},
            },
        )
        return data.get("message_id", "")
