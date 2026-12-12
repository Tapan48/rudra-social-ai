"""Endpoints called by infrastructure, not users.

- POST /internal/jobs/{id}/run  ← QStash (signed with Upstash-Signature)
- GET|POST /internal/sweep      ← QStash schedule (signed) or Vercel Cron (Bearer CRON secret)
- POST /internal/setup          ← one-time bootstrap (Bearer CRON secret): migrate, seed, sweeper schedule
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


def _require_cron_secret(request: Request) -> None:
    s = get_settings()
    auth = request.headers.get("authorization", "")
    if not s.internal_cron_secret or not hmac.compare_digest(auth, f"Bearer {s.internal_cron_secret}"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid internal credentials")


@router.post("/setup")
def setup(request: Request) -> dict:
    """Idempotent production bootstrap, so no production secrets are needed on a laptop:
    1. `alembic upgrade head`   2. seed demo data   3. upsert the per-minute QStash sweeper schedule."""
    _require_cron_secret(request)
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    from app import seed

    s = get_settings()
    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(cfg, "head")
    seed.run()

    schedule_id = None
    if s.queue_backend == "qstash" and s.qstash_token:
        from qstash import QStash

        schedule_id = QStash(s.qstash_token, base_url=s.qstash_url or None).schedule.create(
            destination=f"{s.api_public_url.rstrip('/')}/api/internal/sweep",
            cron="*/5 * * * *",  # every 5 min: stays well inside the QStash free tier (1,000 msgs/day)
            schedule_id="rudra-sweeper",
            retries=1,
            label="sweeper",
        )
    return {"migrated": True, "seeded": True, "sweeper_schedule_id": schedule_id}
