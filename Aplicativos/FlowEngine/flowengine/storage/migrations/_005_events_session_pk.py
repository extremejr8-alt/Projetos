from __future__ import annotations

import sqlite3


def _events_session_pk_schema(connection: sqlite3.Connection) -> None:
    """
    Migration v5: Add session column to events table and change PK to (event_id, session).

    This allows the same event_id to exist for different sessions (e.g., WAHA webhooks
    where different sessions can have messages with the same ID).

    For backward compatibility, session defaults to '' (empty string) for existing sources.
    The caller (apply()) already wraps this in a transaction.
    """
    # Check if events table has session column
    row = connection.execute("PRAGMA table_info(events)").fetchall()
    has_session = any(col[1] == 'session' for col in row)
    if has_session:
        # Already migrated
        return

    # Check if events table exists
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'"
    ).fetchone()
    if row is None:
        # Table doesn't exist yet - will be created with new schema by INITIAL_SCHEMA_SQL
        return

    # Create new events table with session column and composite PK
    connection.execute("""
        CREATE TABLE events_new (
            event_id      TEXT NOT NULL,
            source        TEXT NOT NULL,
            event_type    TEXT NOT NULL,
            received_at   TEXT NOT NULL,
            payload       TEXT,
            metadata      TEXT,
            correlation_id TEXT,
            status        TEXT NOT NULL DEFAULT 'received',
            created_at    TEXT NOT NULL,
            processed_at  TEXT,
            session       TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (event_id, session)
        )
    """)

    # Copy existing data with empty session (backward compatible)
    connection.execute("""
        INSERT INTO events_new (event_id, source, event_type, received_at, payload, metadata, correlation_id, status, created_at, processed_at, session)
        SELECT event_id, source, event_type, received_at, payload, metadata, correlation_id, status, created_at, processed_at, ''
        FROM events
    """)

    # Drop old table and rename new one
    connection.execute("DROP TABLE events")
    connection.execute("ALTER TABLE events_new RENAME TO events")

    # Recreate indexes
    connection.execute("CREATE INDEX idx_events_status ON events(status)")
    connection.execute("CREATE INDEX idx_events_source ON events(source)")
    connection.execute("CREATE INDEX idx_events_type ON events(event_type)")
    connection.execute("CREATE INDEX idx_events_session ON events(session)")