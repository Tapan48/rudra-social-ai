"""Social publishing provider interface (Facebook / Instagram)."""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session


class ProviderError(Exception):
    def __init__(self, message: str, *, transient: bool = True):
        super().__init__(message)
        self.transient = transient


@dataclass
class PublishResult:
    external_id: str
    external_url: str
    duplicate: bool = False  # provider had already published this idempotency key


class SocialProvider(Protocol):
    name: str

    def publish(
        self, db: Session, *, platform: str, text: str, idempotency_key: str, force_failure: bool = False
    ) -> PublishResult: ...
