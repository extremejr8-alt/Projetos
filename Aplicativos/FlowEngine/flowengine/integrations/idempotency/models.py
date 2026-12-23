from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class IdempotencyState(str, Enum):
    """State of an idempotency record."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"


class ConflictBehavior(str, Enum):
    """Behavior when a fingerprint conflict is detected."""

    ERROR = "error"
    USE_EXISTING = "use_existing"


class KeyGeneration(str, Enum):
    """How to generate the idempotency key."""

    AUTO = "auto"
    HEADER = "header"
    CUSTOM = "custom"


class HTTPIdempotencyPolicy(BaseModel):
    """
    Immutable HTTP idempotency policy configuration.

    Controls how idempotency keys are generated, validated, and managed
    for HTTP requests.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled: bool = Field(
        default=True,
        description="Enable idempotency for this HTTP node",
    )
    header_name: str = Field(
        default="Idempotency-Key",
        min_length=1,
        max_length=100,
        description="HTTP header name for idempotency key",
    )
    key_generation: KeyGeneration = Field(
        default=KeyGeneration.AUTO,
        description="How to generate the idempotency key",
    )
    lease_seconds: int = Field(
        default=300,
        ge=1,
        le=86400,
        description="Lease duration for RUNNING state in seconds",
    )
    retention_seconds: int = Field(
        default=86400,
        ge=60,
        le=2592000,
        description="How long to retain records after terminal state",
    )
    conflict_behavior: ConflictBehavior = Field(
        default=ConflictBehavior.ERROR,
        description="Behavior when fingerprint conflict detected",
    )


@dataclass(slots=True, frozen=True)
class HTTPIdempotencyRecord:
    """
    Immutable record of an HTTP idempotency operation.

    Tracks the full lifecycle of an idempotent HTTP request.
    """

    idempotency_key: str
    fingerprint: str
    state: IdempotencyState
    request_method: str
    request_url: str
    request_headers: dict[str, str]
    request_body: bytes | None
    response_status: int | None
    response_headers: dict[str, str] | None
    response_body: bytes | None
    created_at: datetime
    updated_at: datetime
    lease_expires_at: datetime | None
    attempts: int
    last_error: str | None

    @classmethod
    def create_pending(
        cls,
        idempotency_key: str,
        fingerprint: str,
        request_method: str,
        request_url: str,
        request_headers: dict[str, str],
        request_body: bytes | None,
        lease_seconds: int,
    ) -> HTTPIdempotencyRecord:
        """Create a new PENDING record."""
        now = datetime.now(timezone.utc)
        return cls(
            idempotency_key=idempotency_key,
            fingerprint=fingerprint,
            state=IdempotencyState.PENDING,
            request_method=request_method,
            request_url=request_url,
            request_headers=request_headers,
            request_body=request_body,
            response_status=None,
            response_headers=None,
            response_body=None,
            created_at=now,
            updated_at=now,
            lease_expires_at=None,
            attempts=0,
            last_error=None,
        )

    def to_running(self, lease_seconds: int) -> HTTPIdempotencyRecord:
        """Transition to RUNNING state with lease."""
        now = datetime.now(timezone.utc)
        from datetime import timedelta

        return HTTPIdempotencyRecord(
            idempotency_key=self.idempotency_key,
            fingerprint=self.fingerprint,
            state=IdempotencyState.RUNNING,
            request_method=self.request_method,
            request_url=self.request_url,
            request_headers=self.request_headers,
            request_body=self.request_body,
            response_status=self.response_status,
            response_headers=self.response_headers,
            response_body=self.response_body,
            created_at=self.created_at,
            updated_at=now,
            lease_expires_at=now + timedelta(seconds=lease_seconds),
            attempts=self.attempts + 1,
            last_error=self.last_error,
        )

    def to_succeeded(
        self,
        response_status: int,
        response_headers: dict[str, str],
        response_body: bytes | None,
    ) -> HTTPIdempotencyRecord:
        """Transition to SUCCEEDED state."""
        now = datetime.now(timezone.utc)
        return HTTPIdempotencyRecord(
            idempotency_key=self.idempotency_key,
            fingerprint=self.fingerprint,
            state=IdempotencyState.SUCCEEDED,
            request_method=self.request_method,
            request_url=self.request_url,
            request_headers=self.request_headers,
            request_body=self.request_body,
            response_status=response_status,
            response_headers=response_headers,
            response_body=response_body,
            created_at=self.created_at,
            updated_at=now,
            lease_expires_at=None,
            attempts=self.attempts,
            last_error=None,
        )

    def to_failed(self, error: str) -> HTTPIdempotencyRecord:
        """Transition to FAILED state."""
        now = datetime.now(timezone.utc)
        return HTTPIdempotencyRecord(
            idempotency_key=self.idempotency_key,
            fingerprint=self.fingerprint,
            state=IdempotencyState.FAILED,
            request_method=self.request_method,
            request_url=self.request_url,
            request_headers=self.request_headers,
            request_body=self.request_body,
            response_status=self.response_status,
            response_headers=self.response_headers,
            response_body=self.response_body,
            created_at=self.created_at,
            updated_at=now,
            lease_expires_at=None,
            attempts=self.attempts,
            last_error=error,
        )

    def to_unknown(self) -> HTTPIdempotencyRecord:
        """Transition to UNKNOWN state (terminal, blocks auto-retry)."""
        now = datetime.now(timezone.utc)
        return HTTPIdempotencyRecord(
            idempotency_key=self.idempotency_key,
            fingerprint=self.fingerprint,
            state=IdempotencyState.UNKNOWN,
            request_method=self.request_method,
            request_url=self.request_url,
            request_headers=self.request_headers,
            request_body=self.request_body,
            response_status=self.response_status,
            response_headers=self.response_headers,
            response_body=self.response_body,
            created_at=self.created_at,
            updated_at=now,
            lease_expires_at=None,
            attempts=self.attempts,
            last_error="State transitioned to UNKNOWN - manual intervention required",
        )

    def is_terminal(self) -> bool:
        """Check if state is terminal (no auto-retry)."""
        return self.state in (
            IdempotencyState.SUCCEEDED,
            IdempotencyState.FAILED,
            IdempotencyState.UNKNOWN,
        )

    def can_retry(self) -> bool:
        """Check if operation can be retried."""
        return self.state in (
            IdempotencyState.PENDING,
            IdempotencyState.RUNNING,
        )

    def is_lease_expired(self) -> bool:
        """Check if RUNNING lease has expired."""
        if self.lease_expires_at is None:
            return False
        return datetime.now(timezone.utc) >= self.lease_expires_at


@dataclass(slots=True, frozen=True)
class IdempotencyResult:
    """Result of an idempotency operation."""

    record: HTTPIdempotencyRecord
    is_new: bool
    should_execute: bool
    response_body: bytes | None = None
    response_status: int | None = None
    response_headers: dict[str, str] | None = None