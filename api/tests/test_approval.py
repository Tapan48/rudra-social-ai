def _act(client, auth, post_id, action, **body):
    return client.post(f"/api/posts/{post_id}/{action}", headers=auth, json=body)


def test_approve_pins_version_and_logs_history(client, auth, make_post):
    post = make_post()
    res = _act(client, auth, post["id"], "approve", comment="Looks great")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "approved" and body["approved_version"] == body["version"] == 1
    ev = body["approval_events"][0]
    assert ev["action"] == "approved" and ev["comment"] == "Looks great" and ev["actor_name"] == "Owner"


def test_submit_then_reject_requires_reason(client, auth, make_post):
    post = make_post()
    assert _act(client, auth, post["id"], "submit").json()["status"] == "pending_approval"
    assert _act(client, auth, post["id"], "reject").status_code == 422  # reason required
    res = _act(client, auth, post["id"], "reject", comment="Too salesy")
    assert res.status_code == 200 and res.json()["status"] == "rejected"
    # rejected posts can be resubmitted
    assert _act(client, auth, post["id"], "submit").json()["status"] == "pending_approval"


def test_edit_after_approval_resets_to_draft(client, auth, make_post):
    post = make_post(approve=True)
    res = client.patch(
        f"/api/posts/{post['id']}", headers=auth, json={"caption": "Fresh coffee, see you soon"}
    )
    body = res.json()
    assert body["status"] == "draft"
    assert body["approved_version"] is None and body["version"] == 2


def test_cannot_approve_with_high_severity_claims(client, auth, make_post):
    post = make_post()
    client.patch(
        f"/api/posts/{post['id']}", headers=auth, json={"caption": "Guaranteed weight loss, 50% off!"}
    )
    res = _act(client, auth, post["id"], "approve")
    assert res.status_code == 409
    err = res.json()["error"]
    assert err["code"] == "UNSUPPORTED_CLAIMS" and len(err["details"]) >= 2


def test_invalid_transitions_return_409(client, auth, make_post):
    post = make_post(approve=True)
    res = _act(client, auth, post["id"], "approve")
    assert res.status_code == 409 and res.json()["error"]["code"] == "INVALID_TRANSITION"
    assert _act(client, auth, post["id"], "submit").status_code == 409


def test_ensure_publishable_guard(db, make_post):
    import uuid

    import pytest

    from app.errors import Conflict
    from app.models import Post
    from app.services.approval_service import ensure_publishable

    draft = db.get(Post, uuid.UUID(make_post()["id"]))
    with pytest.raises(Conflict) as exc:
        ensure_publishable(draft)
    assert exc.value.code == "NOT_APPROVED"

    approved = db.get(Post, uuid.UUID(make_post(approve=True)["id"]))
    ensure_publishable(approved)  # no error
    approved.version += 1  # simulate content drift after approval
    with pytest.raises(Conflict):
        ensure_publishable(approved)
