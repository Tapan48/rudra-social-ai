import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.models import JobAttempt, JobStatus, ProviderPublication, PublishJob
from app.queue import runner
from app.queue.base import _inline


@pytest.fixture(autouse=True)
def _reset_queue():
    _inline.messages.clear()
    yield


def _publish(client, auth, post_id, **body):
    return client.post(f"/api/posts/{post_id}/publish", headers=auth, json={"mode": "now", **body})


def _jobs(db, post_id) -> list[PublishJob]:
    db.expire_all()
    return list(db.scalars(select(PublishJob).where(PublishJob.post_id == uuid.UUID(post_id))))


def _provider_count(db) -> int:
    return db.scalar(select(func.count()).select_from(ProviderPublication))


def _run_all(db, post_id):
    return [runner.run_job(db, j.id) for j in _jobs(db, post_id)]


# ---------- approval gate ----------
def test_cannot_publish_unapproved_post(client, auth, make_post):
    post = make_post()
    res = _publish(client, auth, post["id"])
    assert res.status_code == 409 and res.json()["error"]["code"] == "NOT_APPROVED"


# ---------- immediate publishing ----------
def test_publish_now_end_to_end(client, auth, make_post, db):
    post = make_post(approve=True)
    res = _publish(client, auth, post["id"])
    assert res.status_code == 202, res.text
    body = res.json()
    assert body["status"] == "publishing"
    assert {j["platform"] for j in body["jobs"]} == {"instagram", "facebook"}
    assert all(j["status"] == "queued" for j in body["jobs"])
    assert len(_inline.messages) == 2  # one trigger per job

    assert sorted(_run_all(db, post["id"])) == ["published", "published"]
    detail = client.get(f"/api/posts/{post['id']}", headers=auth).json()
    assert detail["status"] == "published" and detail["published_at"]
    assert all(j["external_id"].startswith("mock_") and j["attempts"] == 1 for j in detail["jobs"])


# ---------- idempotency ----------
def test_duplicate_delivery_publishes_once(client, auth, make_post, db):
    post = make_post(approve=True)
    _publish(client, auth, post["id"])
    job = _jobs(db, post["id"])[0]
    assert runner.run_job(db, job.id) == "published"
    assert runner.run_job(db, job.id) == "skipped"  # redelivered message
    assert runner.run_job(db, job.id) == "skipped"
    assert _provider_count(db) == 1


def test_duplicate_publish_request_is_rejected(client, auth, make_post):
    post = make_post(approve=True)
    assert _publish(client, auth, post["id"]).status_code == 202
    res = _publish(client, auth, post["id"])  # double click
    assert res.status_code == 409 and res.json()["error"]["code"] == "DUPLICATE_PUBLISH"


def test_concurrent_workers_claim_job_once(client, auth, make_post, db):
    post = make_post(approve=True, platforms=["instagram"])
    _publish(client, auth, post["id"])
    job_id = _jobs(db, post["id"])[0].id
    outcomes: list[str] = []

    def worker():
        with SessionLocal() as s:
            outcomes.append(runner.run_job(s, job_id))

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["published"] + ["skipped"] * 4
    assert _provider_count(db) == 1


def test_provider_dedupes_if_worker_crashed_after_publishing(client, auth, make_post, db):
    from app.providers.mock import MockSocialProvider

    post = make_post(approve=True, platforms=["instagram"])
    _publish(client, auth, post["id"])
    job = _jobs(db, post["id"])[0]
    # Provider accepted the post but the worker died before recording success:
    MockSocialProvider().publish(db, platform="instagram", text="x", idempotency_key=job.idempotency_key)
    assert runner.run_job(db, job.id) == "duplicate"
    assert _provider_count(db) == 1
    assert _jobs(db, post["id"])[0].status == JobStatus.PUBLISHED


# ---------- scheduling ----------
def test_schedule_validation(client, auth, make_post):
    post = make_post(approve=True)
    past = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    res = _publish(client, auth, post["id"], mode="schedule", scheduled_at=past)
    assert res.status_code == 422
    res = _publish(client, auth, post["id"], mode="schedule")
    assert res.status_code == 422
    naive = (datetime.now() + timedelta(hours=1)).replace(tzinfo=None).isoformat()
    assert _publish(client, auth, post["id"], mode="schedule", scheduled_at=naive).status_code == 422


def test_scheduled_job_runs_only_when_due(client, auth, make_post, db):
    post = make_post(approve=True, platforms=["facebook"])
    when = datetime.now(UTC) + timedelta(hours=2)
    res = _publish(client, auth, post["id"], mode="schedule", scheduled_at=when.isoformat())
    assert res.status_code == 202
    assert res.json()["status"] == "scheduled" and res.json()["jobs"][0]["status"] == "scheduled"
    assert _inline.messages[0]["run_at"] == when.replace(microsecond=when.microsecond)

    job = _jobs(db, post["id"])[0]
    assert runner.run_job(db, job.id) == "skipped"  # not due yet
    job.run_at = datetime.now(UTC) - timedelta(seconds=1)  # time passes…
    db.commit()
    assert runner.run_job(db, job.id) == "published"


def test_cancel_schedule_returns_post_to_approved(client, auth, make_post):
    post = make_post(approve=True)
    when = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    _publish(client, auth, post["id"], mode="schedule", scheduled_at=when)
    res = client.post(f"/api/posts/{post['id']}/cancel-schedule", headers=auth)
    assert res.status_code == 200
    assert res.json()["status"] == "approved" and res.json()["jobs"] == []


def test_scheduled_post_is_locked_for_edits(client, auth, make_post):
    post = make_post(approve=True)
    when = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    _publish(client, auth, post["id"], mode="schedule", scheduled_at=when)
    res = client.patch(f"/api/posts/{post['id']}", headers=auth, json={"caption": "changed"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "POST_LOCKED"


# ---------- retries ----------
def test_retries_with_backoff_then_fails_then_manual_retry(client, auth, make_post, db, monkeypatch):
    post = make_post(approve=True, platforms=["instagram"])
    client.put(f"/api/posts/{post['id']}/simulate-failure", headers=auth, json={"enabled": True})
    _publish(client, auth, post["id"])
    job_id = _jobs(db, post["id"])[0].id

    assert runner.run_job(db, job_id) == "retrying"
    assert runner.run_job(db, job_id) == "retrying"
    assert runner.run_job(db, job_id) == "failed"
    assert runner.run_job(db, job_id) == "skipped"  # terminal

    detail = client.get(f"/api/jobs/{job_id}", headers=auth).json()
    assert detail["status"] == "failed" and detail["attempts"] == 3
    assert [a["outcome"] for a in detail["attempt_logs"]] == ["failure"] * 3
    assert "503" in detail["last_error"]
    assert client.get(f"/api/posts/{post['id']}", headers=auth).json()["status"] == "failed"
    assert len(_inline.messages) == 1 + 2  # initial + two backoff re-enqueues

    # Fix the cause, retry manually
    client.put(f"/api/posts/{post['id']}/simulate-failure", headers=auth, json={"enabled": False})
    res = client.post(f"/api/jobs/{job_id}/retry", headers=auth)
    assert res.status_code == 200 and res.json()["status"] == "queued"
    assert runner.run_job(db, job_id) == "published"
    assert client.get(f"/api/posts/{post['id']}", headers=auth).json()["status"] == "published"
    assert db.scalar(select(func.count()).select_from(JobAttempt)) == 4


def test_backoff_is_exponential(monkeypatch):
    monkeypatch.setattr(get_settings(), "job_backoff_base_seconds", 30)
    assert [runner.backoff_seconds(n) for n in (1, 2, 3)] == [30, 120, 480]


def test_retry_only_failed_jobs(client, auth, make_post, db):
    post = make_post(approve=True, platforms=["instagram"])
    _publish(client, auth, post["id"])
    job = _jobs(db, post["id"])[0]
    res = client.post(f"/api/jobs/{job.id}/retry", headers=auth)
    assert res.status_code == 409 and res.json()["error"]["code"] == "JOB_NOT_FAILED"


# ---------- sweeper ----------
def test_sweeper_releases_stuck_jobs(client, auth, make_post, db):
    post = make_post(approve=True, platforms=["instagram"])
    _publish(client, auth, post["id"])
    job = _jobs(db, post["id"])[0]
    job.status, job.attempts = JobStatus.PROCESSING, 1
    job.locked_at = datetime.now(UTC) - timedelta(minutes=30)
    db.commit()
    assert runner.sweep(db, reenqueue_due=False)["released_stuck"] == 1
    assert runner.run_job(db, job.id) == "published"


# ---------- internal endpoint security ----------
def test_internal_run_requires_credentials(client, monkeypatch):
    res = client.post(f"/api/internal/jobs/{uuid.uuid4()}/run", json={})
    assert res.status_code == 401


def test_internal_run_rejects_bad_qstash_signature(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "qstash_current_signing_key", "sig_current_test")
    monkeypatch.setattr(s, "qstash_next_signing_key", "sig_next_test")
    res = client.post(
        f"/api/internal/jobs/{uuid.uuid4()}/run", json={}, headers={"Upstash-Signature": "not-a-valid-jwt"}
    )
    assert res.status_code == 401


def test_internal_sweep_accepts_cron_secret(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "internal_cron_secret", "cron-secret-123")
    assert client.get("/api/internal/sweep", headers={"Authorization": "Bearer wrong"}).status_code == 401
    res = client.get("/api/internal/sweep", headers={"Authorization": "Bearer cron-secret-123"})
    assert res.status_code == 200 and res.json() == {"released_stuck": 0, "reenqueued": 0}


def test_setup_requires_cron_secret(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "internal_cron_secret", "")
    assert client.post("/api/internal/setup").status_code == 401  # disabled when no secret configured
    monkeypatch.setattr(get_settings(), "internal_cron_secret", "s3cret-value")
    assert client.post("/api/internal/setup", headers={"Authorization": "Bearer nope"}).status_code == 401
