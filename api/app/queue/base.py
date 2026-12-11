"""Queue backends.

The queue only *triggers* work; Postgres (`publish_jobs`) holds the state.
- qstash:  Upstash QStash delivers a signed HTTP call at `run_at` (serverless / Vercel).
- local:   no-op; `worker.py` polls Postgres for due jobs (docker-compose / dev).
- inline:  records messages in memory (tests drive execution explicitly).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Protocol

from app.config import get_settings

log = logging.getLogger(__name__)


class QueueBackend(Protocol):
    name: str

    def enqueue(self, job_id: uuid.UUID, run_at: datetime, dedup_id: str) -> str | None: ...


class LocalQueue:
    name = "local"

    def enqueue(self, job_id, run_at, dedup_id):
        return None  # the polling worker discovers due jobs from the DB


class InlineQueue:
    name = "inline"

    def __init__(self) -> None:
        self.messages: list[dict] = []

    def enqueue(self, job_id, run_at, dedup_id):
        self.messages.append({"job_id": job_id, "run_at": run_at, "dedup_id": dedup_id})
        return f"inline-{len(self.messages)}"


class QStashQueue:
    name = "qstash"

    def __init__(self) -> None:
        from qstash import QStash

        s = get_settings()
        self.client = QStash(s.qstash_token, base_url=s.qstash_url or None)
        self.base = s.api_public_url.rstrip("/")

    def enqueue(self, job_id, run_at, dedup_id):
        res = self.client.message.publish_json(
            url=f"{self.base}/api/internal/jobs/{job_id}/run",
            body={"job_id": str(job_id)},
            not_before=int(run_at.timestamp()) if run_at > datetime.now(UTC) else None,
            deduplication_id=dedup_id,
            retries=3,  # transport-level redelivery; business retries are ours
            label="publish-job",
        )
        return res.message_id


_inline = InlineQueue()


def get_queue() -> QueueBackend:
    backend = get_settings().queue_backend
    if backend == "qstash":
        return QStashQueue()
    if backend == "inline":
        return _inline
    return LocalQueue()


def safe_enqueue(job_id: uuid.UUID, run_at: datetime, dedup_id: str) -> str | None:
    """Enqueue without failing the request: if the queue is down the job stays
    `queued` in Postgres and the sweeper re-enqueues it."""
    try:
        return get_queue().enqueue(job_id, run_at, dedup_id)
    except Exception as exc:  # noqa: BLE001
        log.warning("Enqueue failed for job %s (sweeper will retry): %s", job_id, exc)
        return None
