from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any
from contextlib import contextmanager

from flowengine.integrations.idempotency.models import (
    HTTPIdempotencyRecord,
    IdempotencyState,
)


class IdempotencyStore:
    """
    SQLite-backed storage for HTTP idempotency records.

    Uses a dedicated table `http_idempotency` separate from the
    existing `idempotency_keys` table for operation queue deduplication.
    """

    def __init__(self, connection: sqlite3.Connection, lock: threading.RLock | None = None):
        self._conn = connection
        self._lock = lock or threading.RLock()

    @contextmanager
    def _transaction(self):
        """Context manager for immediate transactions."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def initialize_schema(self) -> None:
        """Create the http_idempotency table if not exists."""
        with self._transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS http_idempotency (
                    idempotency_key TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('pending','running','succeeded','failed','unknown')),
                    request_method TEXT NOT NULL,
                    request_url TEXT NOT NULL,
                    request_headers TEXT NOT NULL,
                    request_body BLOB,
                    response_status INTEGER,
                    response_headers TEXT,
                    response_body BLOB,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    lease_expires_at TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT
                )
                """
            )
            # Index for lease expiry queries
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_http_idempotency_lease ON http_idempotency(lease_expires_at) WHERE lease_expires_at IS NOT NULL"
            )
            # Index for state queries
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_http_idempotency_state ON http_idempotency(state)"
            )

    def _row_to_record(self, row: sqlite3.Row) -> HTTPIdempotencyRecord:
        """Convert SQLite row to HTTPIdempotencyRecord."""
        return HTTPIdempotencyRecord(
            idempotency_key=row["idempotency_key"],
            fingerprint=row["fingerprint"],
            state=IdempotencyState(row["state"]),
            request_method=row["request_method"],
            request_url=row["request_url"],
            request_headers=json.loads(row["request_headers"]),
            request_body=row["request_body"] if row["request_body"] else None,
            response_status=row["response_status"] if row["response_status"] is not None else None,
            response_headers=json.loads(row["response_headers"]) if row["response_headers"] else None,
            response_body=row["response_body"] if row["response_body"] else None,
            created_at=datetime.fromisoformat(row["created_at"].replace("Z", "+00:00")),
            updated_at=datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00")),
            lease_expires_at=datetime.fromisoformat(row["lease_expires_at"].replace("Z", "+00:00"))
            if row["lease_expires_at"]
            else None,
            attempts=row["attempts"],
            last_error=row["last_error"],
        )

    def _serialize_record(self, record: HTTPIdempotencyRecord) -> dict[str, Any]:
        """Serialize record for SQLite insertion/update."""
        return {
            "idempotency_key": record.idempotency_key,
            "fingerprint": record.fingerprint,
            "state": record.state.value,
            "request_method": record.request_method,
            "request_url": record.request_url,
            "request_headers": json.dumps(record.request_headers, separators=(",", ":"), sort_keys=True),
            "request_body": record.request_body,
            "response_status": record.response_status,
            "response_headers": json.dumps(record.response_headers, separators=(",", ":"), sort_keys=True)
            if record.response_headers
            else None,
            "response_body": record.response_body,
            "created_at": record.created_at.isoformat(timespec="milliseconds"),
            "updated_at": record.updated_at.isoformat(timespec="milliseconds"),
            "lease_expires_at": record.lease_expires_at.isoformat(timespec="milliseconds")
            if record.lease_expires_at
            else None,
            "attempts": record.attempts,
            "last_error": record.last_error,
        }

    def get(self, idempotency_key: str) -> HTTPIdempotencyRecord | None:
        """Get record by idempotency key."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM http_idempotency WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
            if row is None:
                return None
            return self._row_to_record(row)

    def get_by_fingerprint(self, fingerprint: str) -> HTTPIdempotencyRecord | None:
        """Get record by fingerprint (for conflict detection)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM http_idempotency WHERE fingerprint = ?", (fingerprint,)
            ).fetchone()
            if row is None:
                return None
            return self._row_to_record(row)

    def insert(self, record: HTTPIdempotencyRecord) -> bool:
        """
        Insert a new record.

        Returns True if inserted, False if key already exists.
        """
        data = self._serialize_record(record)
        with self._transaction():
            try:
                self._conn.execute(
                    """
                    INSERT INTO http_idempotency (
                        idempotency_key, fingerprint, state, request_method, request_url,
                        request_headers, request_body, response_status, response_headers,
                        response_body, created_at, updated_at, lease_expires_at, attempts, last_error
                    ) VALUES (
                        :idempotency_key, :fingerprint, :state, :request_method, :request_url,
                        :request_headers, :request_body, :response_status, :response_headers,
                        :response_body, :created_at, :updated_at, :lease_expires_at, :attempts, :last_error
                    )
                    """,
                    data,
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def update(self, record: HTTPIdempotencyRecord) -> bool:
        """
        Update an existing record.

        Returns True if updated, False if not found.
        """
        data = self._serialize_record(record)
        with self._transaction():
            cursor = self._conn.execute(
                """
                UPDATE http_idempotency SET
                    fingerprint = :fingerprint,
                    state = :state,
                    request_method = :request_method,
                    request_url = :request_url,
                    request_headers = :request_headers,
                    request_body = :request_body,
                    response_status = :response_status,
                    response_headers = :response_headers,
                    response_body = :response_body,
                    updated_at = :updated_at,
                    lease_expires_at = :lease_expires_at,
                    attempts = :attempts,
                    last_error = :last_error
                WHERE idempotency_key = :idempotency_key
                """,
                data,
            )
            return cursor.rowcount > 0

    def upsert(self, record: HTTPIdempotencyRecord) -> bool:
        """
        Insert or update a record atomically.

        Returns True if inserted, False if updated.
        """
        data = self._serialize_record(record)
        with self._transaction():
            try:
                self._conn.execute(
                    """
                    INSERT INTO http_idempotency (
                        idempotency_key, fingerprint, state, request_method, request_url,
                        request_headers, request_body, response_status, response_headers,
                        response_body, created_at, updated_at, lease_expires_at, attempts, last_error
                    ) VALUES (
                        :idempotency_key, :fingerprint, :state, :request_method, :request_url,
                        :request_headers, :request_body, :response_status, :response_headers,
                        :response_body, :created_at, :updated_at, :lease_expires_at, :attempts, :last_error
                    )
                    """,
                    data,
                )
                return True
            except sqlite3.IntegrityError:
                # Key exists, update it
                self._conn.execute(
                    """
                    UPDATE http_idempotency SET
                        fingerprint = :fingerprint,
                        state = :state,
                        request_method = :request_method,
                        request_url = :request_url,
                        request_headers = :request_headers,
                        request_body = :request_body,
                        response_status = :response_status,
                        response_headers = :response_headers,
                        response_body = :response_body,
                        updated_at = :updated_at,
                        lease_expires_at = :lease_expires_at,
                        attempts = :attempts,
                        last_error = :last_error
                    WHERE idempotency_key = :idempotency_key
                    """,
                    data,
                )
                return False

    def delete_expired(self, retention_seconds: int) -> int:
        """
        Delete records older than retention_seconds in terminal states.

        Returns number of deleted records.
        """
        cutoff = datetime.now(timezone.utc).timestamp() - retention_seconds
        cutoff_str = datetime.fromtimestamp(cutoff, timezone.utc).isoformat(timespec="milliseconds")

        with self._transaction():
            cursor = self._conn.execute(
                """
                DELETE FROM http_idempotency
                WHERE state IN ('succeeded', 'failed', 'unknown')
                AND updated_at < ?
                """,
                (cutoff_str,),
            )
            return cursor.rowcount

    def count_by_state(self, state: IdempotencyState) -> int:
        """Count records in a specific state."""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM http_idempotency WHERE state = ?", (state.value,)
            ).fetchone()
            return row[0] if row else 0

    def get_expired_leases(self) -> list[HTTPIdempotencyRecord]:
        """Get all records with expired leases in RUNNING state."""
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM http_idempotency
                WHERE state = 'running'
                AND lease_expires_at IS NOT NULL
                AND lease_expires_at < ?
                """,
                (now,),
            ).fetchall()
            return [self._row_to_record(row) for row in rows]