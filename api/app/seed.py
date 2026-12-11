"""Idempotent seed: demo user + two demo businesses.  Run: python -m app.seed"""

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Business, Tone, User
from app.security import hash_password

DEMO_EMAIL = "demo@rudra.ai"
DEMO_PASSWORD = "Demo@12345"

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


def run() -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if user is None:
            user = User(email=DEMO_EMAIL, name="Demo Marketer", password_hash=hash_password(DEMO_PASSWORD))
            db.add(user)
            db.flush()
        existing = set(db.scalars(select(Business.name).where(Business.owner_id == user.id)))
        for data in BUSINESSES:
            if data["name"] not in existing:
                db.add(Business(owner_id=user.id, **data))
        db.commit()
        print(f"Seeded demo user {DEMO_EMAIL} and {len(BUSINESSES)} businesses")


if __name__ == "__main__":
    run()
