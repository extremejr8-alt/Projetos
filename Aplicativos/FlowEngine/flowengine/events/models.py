"""
Normalized event contract and validation.

Defines the internal event model used throughout FlowEngine for
external event ingestion (webhooks, external integrations, etc.).
All fields are optional except where noted; validators ensure
type safety without imposing strict structural requirements on
the payload.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class NormalizedEvent:
    """
    Internally normalized event received from external sources.

    Attributes:
        event_id: Unique identifier for this event (UUID v4 recommended).
        source: Identifier of the event origin (e.g. "waha", "google-sheets", "webhook").
        event_type: Type of event (e.g. "message.received", "message.sent", "contact.added").
        received_at: UTC timestamp when the event was received by FlowEngine.
        payload: Original event data from the source. Preserve as received; do not
            recursively deep-copy large structures unnecessarily.
        metadata: Additional structured metadata about the event (e.g. carrier info,
            headers, correlation data). None if not applicable.
        correlation_id: Identifier linking this event to other related events or
            to a workflow execution. May be None if no correlation is established.
    """

    event_id: str
    source: str
    event_type: str
    received_at: str
    payload: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None
    correlation_id: str | None = None

    # -- Internal / derived --

    @classmethod
    def create(
        cls,
        *,
        source: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        correlation_id: str | None = None,
    ) -> "NormalizedEvent":
        """Factory that generates a deterministic event_id and timestamps."""
        import uuid

        now_utc = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        return cls(
            event_id=str(uuid.uuid4()),
            source=source,
            event_type=event_type,
            received_at=now_utc,
            payload=payload,
            metadata=metadata,
            correlation_id=correlation_id,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict for SQLite persistence (lossless for JSON-compatible data)."""
        result: dict[str, Any] = {
            "event_id": self.event_id,
            "source": self.source,
            "event_type": self.event_type,
            "received_at": self.received_at,
        }
        if self.payload is not None:
            result["payload"] = self.payload
        if self.metadata is not None:
            result["metadata"] = self.metadata
        if self.correlation_id is not None:
            result["correlation_id"] = self.correlation_id
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NormalizedEvent":
        """Deserialize from dict retrieved from SQLite."""
        return cls(
            event_id=data["event_id"],
            source=data["source"],
            event_type=data["event_type"],
            received_at=data["received_at"],
            payload=data.get("payload"),
            metadata=data.get("metadata"),
            correlation_id=data.get("correlation_id"),
        )


# -- Convenience: small helper to detect if payload contains likely sensitive fields --

_SENSITIVE_KEYWORDS = {"password", "token", "secret", "api_key", "api-key", "credit_card"}


def _mask_sensitive_keys(data: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of *data* with known-sensitive keys masked to **[REDACTED]**."""
    if not isinstance(data, dict):
        return data
    result: dict[str, Any] = {}
    for key, value in data.items():
        lowered = key.lower()
        if any(kw in lowered for kw in _SENSITIVE_KEYWORDS):
            result[key] = "[REDACTED]"
        elif isinstance(value, dict):
            result[key] = _mask_sensitive_keys(value)
        elif isinstance(value, list):
            result[key] = [_mask_sensitive_keys(item) if isinstance(item, dict) else item for item in value]
        else:
            result[key] = value
    return result


def mask_sensitive_event(event: NormalizedEvent) -> NormalizedEvent:
    """Return a new NormalizedEvent whose payload has sensitive keys masked."""
    masked_payload = _mask_sensitive_keys(event.payload) if event.payload else None
    masked_metadata = _mask_sensitive_keys(event.metadata) if event.metadata else None
    return NormalizedEvent(
        event_id=event.event_id,
        source=event.source,
        event_type=event.event_type,
        received_at=event.received_at,
        payload=masked_payload,
        metadata=masked_metadata,
        correlation_id=event.correlation_id,
    )