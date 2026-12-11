import pytest

from app.ai import graph as ai
from app.errors import AppError
from tests.fakes import content


@pytest.fixture
def fake_ai(monkeypatch):
    calls = []

    def _gen(brief, *, instruction=None, previous=None):
        calls.append({"brief": brief, "instruction": instruction, "previous": previous})
        text = "Shorter fresh coffee post ☕" if instruction else "Fresh coffee every morning ☕"
        flags = (
            []
            if "clean" in brief.topic or instruction
            else [
                {
                    "text": "best",
                    "reason": "Unverifiable superlative",
                    "severity": "medium",
                    "source": "rules",
                }
            ]
        )
        return ai.GenerationResult(content=content(text), flags=flags, auto_revised=False, model="fake")

    monkeypatch.setattr(ai, "generate_content", _gen)
    return calls


def _generate(client, auth, business, **kw):
    body = {
        "business_id": str(business.id),
        "topic": "Monday coffee",
        "audience": "Office workers",
        "tone": "friendly",
        "platforms": ["instagram", "facebook"],
        **kw,
    }
    return client.post("/api/posts/generate", headers=auth, json=body)


def test_generate_creates_draft_with_version_and_variants(client, auth, business, fake_ai):
    res = _generate(client, auth, business)
    assert res.status_code == 201, res.text
    post = res.json()
    assert post["status"] == "draft" and post["version"] == 1
    assert post["caption"].startswith("Fresh coffee")
    assert post["hashtags"] == ["#coffee", "#Bengaluru"]
    assert set(post["platform_variants"]) == {"instagram", "facebook"}
    assert len(post["versions"]) == 1 and post["versions"][0]["source"] == "ai_generated"
    assert post["claim_flags"][0]["severity"] == "medium"
    assert fake_ai[0]["brief"].verified_facts == business.verified_facts


def test_generate_validation(client, auth, business, fake_ai):
    res = _generate(client, auth, business, tone="angry", platforms=[])
    assert res.status_code == 422
    fields = {d["field"] for d in res.json()["error"]["details"]}
    assert {"tone", "platforms"} <= fields


def test_regenerate_with_instruction_creates_new_version(client, auth, business, fake_ai):
    post = _generate(client, auth, business).json()
    res = client.post(
        f"/api/posts/{post['id']}/regenerate", headers=auth, json={"instruction": "make it shorter"}
    )
    assert res.status_code == 200
    body = res.json()
    assert body["version"] == 2 and body["caption"].startswith("Shorter")
    assert body["versions"][0]["source"] == "ai_regenerated"
    assert fake_ai[-1]["instruction"] == "make it shorter" and fake_ai[-1]["previous"] is not None
    assert body["approval_events"][0]["action"] == "regenerated"


def test_manual_edit_revalidates_claims(client, auth, business, fake_ai):
    post = _generate(client, auth, business).json()
    res = client.patch(
        f"/api/posts/{post['id']}",
        headers=auth,
        json={
            "caption": "The best coffee, guaranteed!",
            "hashtags": ["coffee lovers", "#coffee"],
            "cta": "Come by",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["version"] == 2
    assert body["hashtags"] == ["#coffeelovers", "#coffee"]
    assert any(f["severity"] == "high" for f in body["claim_flags"])
    assert body["versions"][0]["source"] == "user_edit"


def test_edit_rejects_too_many_instagram_hashtags(client, auth, business, fake_ai):
    post = _generate(client, auth, business).json()
    tags = [f"tag{i}" for i in range(31)]
    res = client.patch(f"/api/posts/{post['id']}", headers=auth, json={"caption": "Hi", "hashtags": tags})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "PLATFORM_LIMIT"


def test_ai_failure_returns_502(client, auth, business, monkeypatch):
    def boom(*a, **k):
        raise AppError(502, "AI_UNAVAILABLE", "The AI provider failed")

    monkeypatch.setattr(ai, "generate_content", boom)
    res = _generate(client, auth, business)
    assert res.status_code == 502 and res.json()["error"]["code"] == "AI_UNAVAILABLE"
