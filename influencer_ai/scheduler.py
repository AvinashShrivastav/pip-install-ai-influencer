"""
influencer_ai.scheduler
APScheduler-based scheduler for deferred posts.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Callable, Any

from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger("influencer_ai.scheduler")


class PostScheduler:
    def __init__(self):
        self._scheduler = BackgroundScheduler()
        self._scheduler.start()
        logger.info("PostScheduler started.")

    def schedule(
        self,
        func: Callable,
        args: list | None = None,
        kwargs: dict | None = None,
        run_at: datetime | None = None,
    ) -> str:
        """
        Schedule *func* to run at *run_at*.
        Returns the APScheduler job ID.
        """
        job = self._scheduler.add_job(
            func,
            trigger="date",
            run_date=run_at,
            args=args or [],
            kwargs=kwargs or {},
        )
        logger.info("Job %s scheduled for %s.", job.id, run_at)
        return job.id

    def cancel(self, job_id: str) -> None:
        self._scheduler.remove_job(job_id)
        logger.info("Job %s cancelled.", job_id)

    def list_jobs(self) -> list[dict]:
        return [
            {"job_id": j.id, "run_at": str(j.next_run_time)}
            for j in self._scheduler.get_jobs()
        ]

    def shutdown(self) -> None:
        self._scheduler.shutdown(wait=False)
