from fastapi.testclient import TestClient

from app.main import app


def test_health_reports_db_and_publisher():
    res = TestClient(app).get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["publisher"] == "mock"
    assert body["db"] in {"ok", "unavailable"}


def test_unknown_route_uses_error_envelope():
    res = TestClient(app).get("/api/does-not-exist")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"
