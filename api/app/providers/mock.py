"""MOCK publishing provider: clearly labelled stand-in for the Meta Graph API.

Behaves like a real provider would for the purposes of reliability testing:
- simulated network latency;
- configurable random transient failures (MOCK_FAILURE_RATE) and a per-post
  "simulate failure" switch, so retries/backoff can be demonstrated;
- server-side idempotency: a publication ledger keyed by the client-supplied
  idempotency key, so the same key can never create two posts — even if two
  workers race (enforced by the primary key + ON CONFLICT DO NOTHING).
"""

import random
import secrets
import time

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ProviderPublication
from app.providers.base import ProviderError, PublishResult

_URLS = {"facebook": "https://facebook.com/mock-page/posts/{id}", "instagram": "https://instagram.com/p/{id}"}


class MockSocialProvider:
    name = "mock"

    def publish(
        self, db: Session, *, platform: str, text: str, idempotency_key: str, force_failure: bool = False
    ) -> PublishResult:
        s = get_settings()
        if s.mock_latency_ms:
            time.sleep(random.uniform(0.5, 1.5) * s.mock_latency_ms / 1000)

        existing = db.get(ProviderPublication, idempotency_key)
        if existing is not None:
            return PublishResult(existing.external_id, existing.external_url, duplicate=True)

        if force_failure or random.random() < s.mock_failure_rate:
            raise ProviderError(f"[MOCK] {platform} Graph API returned 503 Service Unavailable (simulated)")

        ext_id = f"mock_{platform[:2]}_{secrets.token_hex(6)}"
        url = _URLS[platform].format(id=ext_id)
        inserted = db.execute(
            insert(ProviderPublication)
            .values(
                idempotency_key=idempotency_key,
                platform=platform,
                external_id=ext_id,
                external_url=url,
                payload={"text": text},
            )
            .on_conflict_do_nothing(index_elements=["idempotency_key"])
            .returning(ProviderPublication.external_id)
        ).scalar()
        db.commit()
        if inserted is None:  # lost a race with a concurrent publish of the same key
            row = db.scalar(
                select(ProviderPublication).where(ProviderPublication.idempotency_key == idempotency_key)
            )
            return PublishResult(row.external_id, row.external_url, duplicate=True)
        return PublishResult(ext_id, url)


def get_provider() -> MockSocialProvider:
    return MockSocialProvider()
