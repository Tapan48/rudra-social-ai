"""Local background worker (docker-compose / dev).

Polls Postgres for due publish jobs every POLL_SECONDS and executes them with the
same `run_job()` used by the QStash HTTP handler in production. Several workers can
run concurrently: rows are picked with FOR UPDATE SKIP LOCKED and claimed atomically.
"""

import logging
import os
import signal
import time

from app.db import SessionLocal
from app.queue import runner

POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "2"))
SWEEP_EVERY = 30  # seconds

log = logging.getLogger("worker")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
_running = True


def _stop(*_):
    global _running
    _running = False
    log.info("shutting down…")


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log.info("worker started (poll every %ss)", POLL_SECONDS)
    last_sweep = 0.0
    while _running:
        try:
            with SessionLocal() as db:
                if time.monotonic() - last_sweep > SWEEP_EVERY:
                    res = runner.sweep(db, reenqueue_due=False)
                    if any(res.values()):
                        log.info("sweep: %s", res)
                    last_sweep = time.monotonic()
                for job_id in runner.due_job_ids(db):
                    outcome = runner.run_job(db, job_id)
                    log.info("job %s → %s", job_id, outcome)
        except Exception:  # keep the worker alive on transient DB errors
            log.exception("worker loop error")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
