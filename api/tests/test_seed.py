from sqlalchemy import select

from app.models import Business, User
from app.security import hash_password, verify_password
from app.seed import BUSINESSES, LEGACY_DEMO_EMAIL, seed_demo


def test_seed_creates_demo_user_and_businesses(db):
    user = seed_demo(db, "Reviewer@Example.com", "first-pass-123")
    assert user.email == "reviewer@example.com"
    assert verify_password("first-pass-123", user.password_hash)
    names = set(db.scalars(select(Business.name).where(Business.owner_id == user.id)))
    assert names == {b["name"] for b in BUSINESSES}
    # idempotent
    seed_demo(db, "reviewer@example.com", "first-pass-123")
    assert db.query(Business).filter(Business.owner_id == user.id).count() == len(BUSINESSES)


def test_seed_rotates_password_and_migrates_legacy_login(db):
    legacy = User(email=LEGACY_DEMO_EMAIL, name="Demo Marketer", password_hash=hash_password("old-pass"))
    db.add(legacy)
    db.commit()

    user = seed_demo(db, "new-login@example.com", "new-pass-456")

    assert user.id == legacy.id  # same account, posts and history are kept
    assert user.email == "new-login@example.com"
    assert verify_password("new-pass-456", user.password_hash)
    assert not verify_password("old-pass", user.password_hash)
    assert db.scalar(select(User).where(User.email == LEGACY_DEMO_EMAIL)) is None
