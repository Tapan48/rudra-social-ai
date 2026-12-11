"""Endpoints called by infrastructure, not users.

- POST /internal/jobs/{id}/run  ← QStash (signed with Upstash-Signature)
- GET|POST /internal/sweep      ← QStash schedule (signed) or Vercel Cron (Bearer CRON secret)
"""

import hmac
import logging
import uuid

from fastapi import APIRouter, HTTPException, Request, status

from app.config import get_settings
from app.deps import DbSession
from app.queue import runner

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)
log = logging.getLogger(__name__)


async def _verify(request: Request) -> None:
    s = get_settings()
    signature = request.headers.get("upstash-signature")
    if signature and s.qstash_current_signing_key:
        from qstash import Receiver

        body = (await request.body()).decode()
        url = s.api_public_url.rstrip("/") + request.url.path
        try:
            Receiver(s.qstash_current_signing_key, s.qstash_next_signing_key).verify(
                signature=signature, body=body, url=url, clock_tolerance=5
            )
            return
        except Exception as exc:  # noqa: BLE001
            log.warning("Invalid QStash signature: %s", exc)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid QStash signature") from exc

    auth = request.headers.get("authorization", "")
    if s.internal_cron_secret and hmac.compare_digest(auth, f"Bearer {s.internal_cron_secret}"):
        return
    if s.app_env == "development" and not s.qstash_current_signing_key:
        return  # local manual testing only
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid internal credentials")


@router.post("/jobs/{job_id}/run")
async def run_job(job_id: uuid.UUID, request: Request, db: DbSession) -> dict:
    await _verify(request)
    outcome = runner.run_job(db, job_id)
    # Always 200 for handled outcomes: retries are scheduled by us, not by QStash redelivery.
    return {"job_id": str(job_id), "outcome": outcome}


@router.api_route("/sweep", methods=["GET", "POST"])
async def sweep(request: Request, db: DbSession) -> dict:
    await _verify(request)
    return runner.sweep(db, reenqueue_due=get_settings().queue_backend == "qstash")
