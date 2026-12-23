from __future__ import annotations

import sqlite3
from collections.abc import Callable


Migration = Callable[[sqlite3.Connection], None]


def _http_idempotency_schema(connection: sqlite3.Connection) -> None:
    """
    Migration v3: Add HTTP idempotency table.

    This is a dedicated table for HTTP request idempotency, separate from
    the existing `idempotency_keys` table which is used for operation queue
    deduplication. The HTTP idempotency table tracks full request/response
    state for deduplication across retries and client retries.
    """
    script = """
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
        );

        CREATE INDEX IF NOT EXISTS idx_http_idempotency_lease
            ON http_idempotency(lease_expires_at)
            WHERE lease_expires_at IS NOT NULL;

        CREATE INDEX IF NOT EXISTS idx_http_idempotency_state
            ON http_idempotency(state);

        CREATE INDEX IF NOT EXISTS idx_http_idempotency_fingerprint
            ON http_idempotency(fingerprint);
    """
    for statement in script.split(";\n"):
        if statement.strip():
            connection.execute(statement)