"""Idempotent seed: demo user + two demo businesses.  Run: python -m app.seed"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.models import Business, Tone, User
from app.security import hash_password, verify_password

# Login used before credentials moved to env vars; an existing account under it is migrated.
LEGACY_DEMO_EMAIL = "demo@rudra.ai"

BUSINESSES = [
    {
        "name": "Brew & Bean Café",
        "industry": "Coffee shop & bakery",
        "description": (
            "Independent neighbourhood café serving specialty coffee and fresh bakes. "
            "Cosy seating, free Wi-Fi and a quiet upstairs workspace."
        ),
        "website": "https://brewandbean.example",
        "location": "Indiranagar, Bengaluru",
        "default_tone": Tone.FRIENDLY,
        "verified_facts": [
            "Open daily 7am to 10pm",
            "Beans sourced from Chikmagalur estates",
            "Croissants and sourdough baked in-house every morning",
            "Free Wi-Fi and a quiet upstairs workspace",
            "Oat and almond milk available at no extra cost",
            "Loyalty card: every 10th coffee free",
        ],
    },
    {
        "name": "PulseFit Studio",
        "industry": "Fitness studio",
        "description": "Boutique fitness studio offering HIIT, strength and yoga classes in small groups.",
        "website": "https://pulsefit.example",
        "location": "Koramangala, Bengaluru",
        "default_tone": Tone.BOLD,
        "verified_facts": [
            "Classes capped at 12 people",
            "Certified trainers",
            "First trial class is free",
            "Open 6am to 9pm on weekdays",
        ],
    },
]


def seed_demo(db: Session, email: str, password: str) -> User:
    """Create or update the demo user so it matches the configured credentials, then add demo businesses.

    Changing DEMO_EMAIL / DEMO_PASSWORD and re-running the seed rotates the login in place: the
    existing demo account (and its posts) moves to the new email and the old password stops working.
    """
    email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None and email != LEGACY_DEMO_EMAIL:
        user = db.scalar(select(User).where(User.email == LEGACY_DEMO_EMAIL))
        if user is not None:
            user.email = email
    if user is None:
        user = User(email=email, name="Demo Marketer", password_hash=hash_password(password))
        db.add(user)
        db.flush()
    elif not verify_password(password, user.password_hash):
        user.password_hash = hash_password(password)
    existing = set(db.scalars(select(Business.name).where(Business.owner_id == user.id)))
    for data in BUSINESSES:
        if data["name"] not in existing:
            db.add(Business(owner_id=user.id, **data))
    db.commit()
    return user


def run() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        seed_demo(db, settings.demo_email, settings.demo_password)
    print(f"Seeded demo user and {len(BUSINESSES)} businesses")


if __name__ == "__main__":
    run()
