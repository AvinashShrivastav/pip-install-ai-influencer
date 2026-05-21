"""
influencer_ai.clients.kie_client
Wraps the Kie.ai REST API (https://api.kie.ai)
"""
from __future__ import annotations

import time
import logging
from typing import Any

import requests

from ..exceptions import (
    KieAPIError,
    KieTaskFailed,
    KieTaskTimeout,
    InsufficientCreditsError,
)
from ..utils import retry_with_backoff

logger = logging.getLogger("influencer_ai.kie")

KIE_BASE = "https://api.kie.ai"
KIE_UPLOAD_BASE = "https://kieai.redpandaai.co"

# Task state values from GET /api/v1/jobs/recordInfo
_STATUS_DONE = {"success"}
_STATUS_FAILED = {"fail"}
_STATUS_PENDING = {"waiting", "queuing", "generating"}


class KieClient:
    def __init__(self, api_key: str, callback_url: str | None = None):
        self.api_key = api_key
        self.callback_url = callback_url
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        })

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _post(self, path: str, json: dict, base: str = KIE_BASE) -> dict:
        url = f"{base}{path}"
        resp = retry_with_backoff(
            self._session.post, url, json=json,
            exceptions=(requests.RequestException,),
        )
        return self._handle(resp)

    def _get(self, path: str, params: dict | None = None, base: str = KIE_BASE) -> dict:
        url = f"{base}{path}"
        resp = retry_with_backoff(
            self._session.get, url, params=params,
            exceptions=(requests.RequestException,),
        )
        return self._handle(resp)

    def _handle(self, resp: requests.Response) -> dict:
        try:
            data = resp.json()
        except Exception:
            resp.raise_for_status()
            raise KieAPIError(f"Non-JSON response: {resp.text[:200]}", resp.status_code)

        code = data.get("code", resp.status_code)
        if code == 402:
            raise InsufficientCreditsError("Kie.ai: insufficient credits", 402)
        if code not in (200, 201):
            raise KieAPIError(
                f"Kie.ai error {code}: {data.get('msg', 'unknown error')}",
                code,
            )
        return data

    # ── Task management ───────────────────────────────────────────────────────

    def create_task(self, model: str, input_data: dict) -> str:
        """Submit a generation job. Returns task_id."""
        payload: dict[str, Any] = {"model": model, "input": input_data}
        if self.callback_url:
            payload["callBackUrl"] = self.callback_url
        logger.info("Creating Kie task: model=%s", model)
        data = self._post("/api/v1/jobs/createTask", payload)
        task_id: str = data["data"]["taskId"]
        logger.info("Task created: %s", task_id)
        return task_id

    def get_task(self, task_id: str) -> dict:
        """Fetch current task status via GET /api/v1/jobs/recordInfo."""
        data = self._get("/api/v1/jobs/recordInfo", {"taskId": task_id})
        return data.get("data", {})

    def poll_until_done(
        self,
        task_id: str,
        timeout: int = 600,
        poll_interval: int = 10,
    ) -> dict:
        """
        Block until the task reaches a terminal state.
        Returns the completed task data dict.
        Raises KieTaskTimeout or KieTaskFailed on failure.
        """
        deadline = time.time() + timeout
        logger.info("Polling task %s (timeout=%ds)…", task_id, timeout)
        while time.time() < deadline:
            task = self.get_task(task_id)
            state: str = (task.get("state") or "").lower()
            logger.debug("Task %s state: %s", task_id, state)

            if state in _STATUS_DONE:
                logger.info("Task %s completed successfully.", task_id)
                return task
            if state in _STATUS_FAILED:
                raise KieTaskFailed(
                    f"Kie task {task_id} failed: {task.get('failMsg', 'unknown')}"
                )
            # still pending (waiting / queuing / generating) — keep polling
            time.sleep(poll_interval)

        raise KieTaskTimeout(
            f"Kie task {task_id} did not complete within {timeout}s."
        )

    # ── Download URL ──────────────────────────────────────────────────────────

    def get_download_url(self, file_url: str) -> str:
        """Convert a Kie.ai generated URL to a 20-min downloadable link."""
        data = self._post("/api/v1/common/download-url", {"url": file_url})
        return data["data"]

    # ── Credits ───────────────────────────────────────────────────────────────

    def get_credits(self) -> float:
        """Return current account credit balance."""
        data = self._get("/api/v1/chat/credit")
        return data["data"]

    # ── File uploads ─────────────────────────────────────────────────────────

    def upload_file_url(self, file_url: str, upload_path: str = "influencer_ai") -> str:
        """Re-host a remote URL on Kie CDN. Returns the hosted file URL."""
        # Upload endpoint uses a different base URL
        session = requests.Session()
        session.headers.update({"Authorization": f"Bearer {self.api_key}"})
        resp = retry_with_backoff(
            session.post,
            f"{KIE_UPLOAD_BASE}/api/file-url-upload",
            json={"fileUrl": file_url, "uploadPath": upload_path},
            exceptions=(requests.RequestException,),
        )
        data = self._handle(resp)
        return data["data"]["downloadUrl"]

    def upload_file_stream(self, file_path: str, upload_path: str = "influencer_ai") -> str:
        """Upload a local file to Kie CDN. Returns the hosted file URL."""
        session = requests.Session()
        session.headers.update({"Authorization": f"Bearer {self.api_key}"})
        with open(file_path, "rb") as f:
            resp = retry_with_backoff(
                session.post,
                f"{KIE_UPLOAD_BASE}/api/file-stream-upload",
                files={"file": f},
                data={"uploadPath": upload_path},
                exceptions=(requests.RequestException,),
            )
        data = self._handle(resp)
        return data["data"]["downloadUrl"]

    def upload_file_base64(self, base64_data: str, upload_path: str = "influencer_ai") -> str:
        """Upload base64-encoded file data to Kie CDN. Returns the hosted file URL."""
        session = requests.Session()
        session.headers.update({
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        })
        resp = retry_with_backoff(
            session.post,
            f"{KIE_UPLOAD_BASE}/api/file-base64-upload",
            json={"base64Data": base64_data, "uploadPath": upload_path},
            exceptions=(requests.RequestException,),
        )
        data = self._handle(resp)
        return data["data"]["downloadUrl"]
