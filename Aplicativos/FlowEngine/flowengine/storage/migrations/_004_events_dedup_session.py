from __future__ import annotations

import sqlite3


def _events_dedup_session_schema(connection: sqlite3.Connection) -> None:
    """
    Migration v4: Add session column to events_dedup table and change PK to (source, session, event_id).

    This enables WAHA webhook deduplication per session while preserving backward compatibility
    for other event sources (session='' by default).

    The caller (apply()) already wraps this in a transaction.

    This migration only runs if the events_dedup table already exists (created by EventRepositories.initialize()).
    If it doesn't exist, the new schema will be created by INITIAL_SCHEMA_SQL when EventRepositories.initialize() runs.
    """
    # Check if events_dedup table exists
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='events_dedup'"
    ).fetchone()
    if row is None:
        # Table doesn't exist yet - will be created with new schema by INITIAL_SCHEMA_SQL
        return

    # Check if session column already exists (idempotent)
    row = connection.execute("PRAGMA table_info(events_dedup)").fetchall()
    has_session = any(col[1] == 'session' for col in row)
    if has_session:
        # Already migrated
        return

    # Create new table with session column and new PK
    connection.execute("""
        CREATE TABLE events_dedup_new (
            source      TEXT NOT NULL,
            session     TEXT NOT NULL DEFAULT '',
            event_id    TEXT NOT NULL,
            received_at TEXT NOT NULL,
            PRIMARY KEY (source, session, event_id)
        )
    """)

    # Copy existing data with empty session (backward compatible)
    connection.execute("""
        INSERT INTO events_dedup_new (source, session, event_id, received_at)
        SELECT source, '', event_id, received_at FROM events_dedup
    """)

    # Drop old table and rename new one
    connection.execute("DROP TABLE events_dedup")
    connection.execute("ALTER TABLE events_dedup_new RENAME TO events_dedup")

    # Recreate index
    connection.execute("CREATE INDEX idx_events_dedup_source ON events_dedup(source)")