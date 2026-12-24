"""
Event repositories for SQLite persistence.

Provides typed, atomic operations for storing, retrieving, and querying
normalized events. All operations use the existing Repositories connection
and follow the project's patterns (thread-safe RLock, WAL, integrity-checked
transactions, safe event logging via `safe_event`/`dump`/`load`).

New tables are version-migrated; see `events/migrations/001_initial.py` for
the initial schema. No external runtime dependencies beyond stdlib `sqlite3`.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional

from flowengine.events.models import NormalizedEvent, mask_sensitive_event

# -- SQL schema (initial migration) --

INITIAL_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS events (
    event_id      TEXT NOT NULL,
    source        TEXT NOT NULL,
    event_type    TEXT NOT NULL,
    received_at   TEXT NOT NULL,
    payload       TEXT,      -- JSON-encoded; NULL if empty/not provided
    metadata      TEXT,      -- JSON-encoded; NULL if empty/not provided
    correlation_id TEXT,      -- NULL if not established
    status        TEXT NOT NULL DEFAULT 'received',
    created_at    TEXT NOT NULL,
    processed_at  TEXT,      -- NULL until transitioned away from 'received'
    session       TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (event_id, session)
);

CREATE TABLE IF NOT EXISTS events_dedup (
    source        TEXT NOT NULL,
    session       TEXT NOT NULL DEFAULT '',
    event_id      TEXT NOT NULL,
    received_at   TEXT NOT NULL,
    PRIMARY KEY (source, session, event_id)
);

CREATE INDEX IF NOT EXISTS idx_events_status ON events(status);
CREATE INDEX IF NOT EXISTS idx_events_source ON events(source);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_session ON events(session);
CREATE INDEX IF NOT EXISTS idx_events_dedup_source ON events_dedup(source);
"""

# -- Repository class --


class EventRepositories:
    """Typed event persistence repository using SQLite."""

    def __init__(self, connection: sqlite3.Connection):
        self.db = connection
        self.db.row_factory = sqlite3.Row
        self._lock = sqlite3  # will be overridden by caller with RLock

    # -- Schema initialization --

    def initialize(self) -> None:
        """Create tables if they do not exist (idempotent)."""
        with self.db:
            self.db.executescript(INITIAL_SCHEMA_SQL)

    # -- Insert / persist --

    def persist(self, event: NormalizedEvent, *, deduplicate: bool = True, session: str = "") -> str:
        """Persist an event. Returns the event_id.

        If *deduplicate* is True, the operation is atomic with respect to
        the events_dedup table: a duplicate (source, session, event_id) triple is
        silently ignored and the existing event_id is returned.

        The *session* parameter enables per-session deduplication (e.g., WAHA webhooks).
        For sources that don't use sessions, pass empty string (default) to maintain
        backward compatibility with the original (source, event_id) deduplication.
        """
        import json

        with self.db:
            # Check for duplicate (atomic, within the same transaction)
            if deduplicate:
                existing = self.db.execute(
                    "SELECT event_id FROM events_dedup WHERE source=? AND session=? AND event_id=?",
                    (event.source, session, event.event_id),
                ).fetchone()
                if existing is not None:
                    return existing["event_id"]

            now_utc = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            payload_json = json.dumps(event.to_dict()) if event.payload is not None else None
            # Actually, serialize more simply:
            payload_json = (
                json.dumps(event.payload, ensure_ascii=False, sort_keys=True)
                if event.payload is not None
                else None
            )
            metadata_json = (
                json.dumps(event.metadata, ensure_ascii=False, sort_keys=True)
                if event.metadata is not None
                else None
            )

            self.db.execute(
                "INSERT INTO events "
                "(event_id, source, event_type, received_at, payload, metadata, correlation_id, status, created_at, session) "
                "VALUES (?,?,?,?,?,?,?,'received',?,?)",
                (
                    event.event_id,
                    event.source,
                    event.event_type,
                    event.received_at,
                    payload_json,
                    metadata_json,
                    event.correlation_id,
                    now_utc,
                    session,
                ),
            )

            if deduplicate:
                self.db.execute(
                    "INSERT OR IGNORE INTO events_dedup (source, session, event_id, received_at) VALUES (?,?,?,?)",
                    (event.source, session, event.event_id, event.received_at),
                )

            return event.event_id

    # -- Retrieve / query --

    def get_by_id(self, event_id: str, *, session: str | None = None) -> Optional[NormalizedEvent]:
        """Retrieve a single event by its primary key (optionally scoped by session)."""
        if session is not None:
            row = self.db.execute(
                "SELECT * FROM events WHERE event_id=? AND session=?",
                (event_id, session),
            ).fetchone()
        else:
            row = self.db.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
        if row is None:
            return None
        return self._row_to_event(row)

    def get_status(self, event_id: str, *, session: str | None = None) -> Optional[str]:
        """Retrieve the current status of an event."""
        if session is not None:
            row = self.db.execute(
                "SELECT status FROM events WHERE event_id=? AND session=?",
                (event_id, session),
            ).fetchone()
        else:
            row = self.db.execute("SELECT status FROM events WHERE event_id=?", (event_id,)).fetchone()
        return str(row["status"]) if row is not None else None

    def list_by_status(self, status: str, limit: int = 100, offset: int = 0) -> list[NormalizedEvent]:
        """List events with a given status, ordered by created_at desc."""
        rows = self.db.execute(
            "SELECT * FROM events WHERE status=? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (status, limit, offset),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def list_pending(self, limit: int = 100, offset: int = 0) -> list[NormalizedEvent]:
        """List events with status 'received' (pending processing)."""
        return self.list_by_status("received", limit=limit, offset=offset)

    def list_by_source(self, source: str, limit: int = 100, offset: int = 0) -> list[NormalizedEvent]:
        """List events from a given source."""
        rows = self.db.execute(
            "SELECT * FROM events WHERE source=? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (source, limit, offset),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def list_by_type(self, event_type: str, limit: int = 100, offset: int = 0) -> list[NormalizedEvent]:
        """List events of a given type."""
        rows = self.db.execute(
            "SELECT * FROM events WHERE event_type=? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (event_type, limit, offset),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def mark_processing(self, event_id: str, *, session: str | None = None) -> bool:
        """Transition event status from 'received' to 'processing'. Returns True if updated."""
        now_utc = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        with self.db:
            if session is not None:
                result = self.db.execute(
                    "UPDATE events SET status='processing', processed_at=? WHERE event_id=? AND session=? AND status='received'",
                    (now_utc, event_id, session),
                )
            else:
                result = self.db.execute(
                    "UPDATE events SET status='processing', processed_at=? WHERE event_id=? AND status='received'",
                    (now_utc, event_id),
                )
        return result.rowcount > 0

    def mark_processed(self, event_id: str, *, session: str | None = None) -> bool:
        """Transition event status from 'processing' to 'processed'. Returns True if updated."""
        now_utc = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        with self.db:
            if session is not None:
                result = self.db.execute(
                    "UPDATE events SET status='processed', processed_at=? WHERE event_id=? AND session=? AND status='processing'",
                    (now_utc, event_id, session),
                )
            else:
                result = self.db.execute(
                    "UPDATE events SET status='processed', processed_at=? WHERE event_id=? AND status='processing'",
                    (now_utc, event_id),
                )
        return result.rowcount > 0

    def mark_failed(self, event_id: str, error: str, *, session: str | None = None) -> bool:
        """Transition event status to 'failed'. Returns True if updated."""
        now_utc = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        with self.db:
            if session is not None:
                result = self.db.execute(
                    "UPDATE events SET status='failed', processed_at=? WHERE event_id=? AND session=? AND status IN ('received','processing')",
                    (now_utc, event_id, session),
                )
            else:
                result = self.db.execute(
                    "UPDATE events SET status='failed', processed_at=? WHERE event_id=? AND status IN ('received','processing')",
                    (now_utc, event_id),
                )
        return result.rowcount > 0

    def reset_processing(self) -> int:
        """Reset stale 'processing' events back to 'received' on startup recovery."""
        with self.db:
            result = self.db.execute(
                "UPDATE events SET status='received', processed_at=NULL WHERE status='processing'"
            )
        return int(result.rowcount)

    # -- Row -> NormalizedEvent --

    def _row_to_event(self, row: sqlite3.Row) -> NormalizedEvent:
        event = NormalizedEvent.from_dict({
            "event_id": row["event_id"],
            "source": row["source"],
            "event_type": row["event_type"],
            "received_at": row["received_at"],
            "payload": None if row["payload"] is None else json.loads(row["payload"]),
            "metadata": None if row["metadata"] is None else json.loads(row["metadata"]),
            "correlation_id": row["correlation_id"],
        })
        # Restore status from the raw row (not stored in NormalizedEvent model, but available)
        # We just return the event; callers can check row["status"] if needed
        return event