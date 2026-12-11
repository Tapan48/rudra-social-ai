import uuid

from sqlalchemy import select

from app.models import PublishJob
from app.queue import runner


def test_dashboard_counts_match_state(client, auth, make_post, db):
    make_post()  # draft
    ok = make_post(approve=True, platforms=["instagram"])
    bad = make_post(approve=True, platforms=["facebook"])
    client.put(f"/api/posts/{bad['id']}/simulate-failure", headers=auth, json={"enabled": True})
    for p in (ok, bad):
        client.post(f"/api/posts/{p['id']}/publish", headers=auth, json={"mode": "now"})
    for _ in range(3):
        for job in db.scalars(select(PublishJob)).all():
            runner.run_job(db, job.id)
        db.expire_all()

    res = client.get("/api/dashboard/stats", headers=auth)
    assert res.status_code == 200
    d = res.json()
    assert d["totals"]["total_posts"] == 3
    assert d["totals"]["published_posts"] == 1
    assert d["totals"]["failed_jobs"] == 1
    assert d["totals"]["awaiting_approval"] == 1
    assert d["posts_by_status"]["failed"] == 1
    assert d["jobs_by_status"]["published"] == 1
    assert len(d["publish_trend"]) == 7 and d["publish_trend"][-1]["instagram"] == 1
    assert len(d["recent_jobs"]) == 2


def test_dashboard_is_scoped_to_user(client, auth, db):
    from app.models import Business, Post, Tone, User
    from app.security import hash_password

    other = User(email="x@test.dev", name="X", password_hash=hash_password("x"))
    db.add(other)
    db.flush()
    biz = Business(owner_id=other.id, name="Other", industry="Other")
    db.add(biz)
    db.flush()
    db.add(
        Post(
            business_id=biz.id,
            created_by=other.id,
            topic="t",
            audience="a",
            tone=Tone.FRIENDLY,
            platforms=["instagram"],
            id=uuid.uuid4(),
        )
    )
    db.commit()
    assert client.get("/api/dashboard/stats", headers=auth).json()["totals"]["total_posts"] == 0
