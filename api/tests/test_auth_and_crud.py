def test_login_success_and_me(client, user):
    res = client.post("/api/auth/login", json={"email": "OWNER@test.dev", "password": "Secret123!"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "owner@test.dev"


def test_login_wrong_password_returns_401_envelope(client, user):
    res = client.post("/api/auth/login", json={"email": "owner@test.dev", "password": "nope"})
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_protected_routes_require_token(client):
    for path in ("/api/businesses", "/api/posts", "/api/auth/me"):
        assert client.get(path).status_code == 401
    assert client.get("/api/posts", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_business_crud_and_fact_cleanup(client, auth):
    res = client.post(
        "/api/businesses",
        headers=auth,
        json={
            "name": "PulseFit",
            "industry": "Fitness",
            "verified_facts": [" First class free ", "first class free", ""],
            "default_tone": "bold",
        },
    )
    assert res.status_code == 201, res.text
    biz = res.json()
    assert biz["verified_facts"] == ["First class free"]

    res = client.patch(f"/api/businesses/{biz['id']}", headers=auth, json={"location": "Bengaluru"})
    assert res.status_code == 200 and res.json()["location"] == "Bengaluru"

    assert len(client.get("/api/businesses", headers=auth).json()) == 1
    assert client.delete(f"/api/businesses/{biz['id']}", headers=auth).status_code == 204


def test_validation_errors_use_envelope(client, auth):
    res = client.post(
        "/api/businesses", headers=auth, json={"name": "x", "industry": "y", "default_tone": "angry"}
    )
    assert res.status_code == 422
    err = res.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert {d["field"] for d in err["details"]} >= {"name", "default_tone"}


def test_cannot_access_other_users_business(client, auth, db):
    from app.models import Business, User
    from app.security import hash_password

    other = User(email="other@test.dev", name="Other", password_hash=hash_password("x"))
    db.add(other)
    db.flush()
    biz = Business(owner_id=other.id, name="Secret Biz", industry="Other")
    db.add(biz)
    db.commit()
    assert client.get(f"/api/businesses/{biz.id}", headers=auth).status_code == 404


def test_posts_list_empty_page(client, auth):
    res = client.get("/api/posts", headers=auth)
    assert res.status_code == 200
    assert res.json() == {"items": [], "total": 0, "page": 1, "page_size": 20}
