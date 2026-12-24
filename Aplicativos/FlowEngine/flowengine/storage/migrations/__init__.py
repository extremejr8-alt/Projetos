from __future__ import annotations

import sqlite3
from collections.abc import Callable

from flowengine.storage.migrations._002_credentials import _credentials_schema
from flowengine.storage.migrations._003_http_idempotency import _http_idempotency_schema
from flowengine.storage.migrations._004_events_dedup_session import _events_dedup_session_schema
from flowengine.storage.migrations._005_events_session_pk import _events_session_pk_schema
from flowengine.storage.migrations._006_pending_operations_nullable_execution_id import (
    _pending_operations_nullable_execution_id_schema,
)

Migration = Callable[[sqlite3.Connection], None]


def _initial_schema(connection: sqlite3.Connection) -> None:
    script = """
        CREATE TABLE workflows (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
            version INTEGER NOT NULL CHECK(version > 0), definition_yaml TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE workflow_versions (
            workflow_id TEXT NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
            version INTEGER NOT NULL, definition_yaml TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(workflow_id, version)
        );
        CREATE TABLE executions (
            id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL REFERENCES workflows(id),
            workflow_version INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN
              ('pending','queued','running','completed','failed','cancelled','interrupted')),
            trigger_type TEXT NOT NULL, trigger_data TEXT, input_data TEXT, output_data TEXT,
            error TEXT, started_at TEXT, finished_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            FOREIGN KEY(workflow_id, workflow_version) REFERENCES workflow_versions(workflow_id, version)
        );
        CREATE TABLE execution_steps (
            id TEXT PRIMARY KEY, execution_id TEXT NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
            node_id TEXT NOT NULL, node_type TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','running','completed','failed','cancelled','interrupted')),
            input_data TEXT, output_data TEXT, error TEXT, attempt INTEGER NOT NULL DEFAULT 1,
            started_at TEXT, finished_at TEXT, duration_ms INTEGER,
            UNIQUE(execution_id, node_id, attempt)
        );
        CREATE TABLE pending_operations (
            id TEXT PRIMARY KEY, execution_id TEXT NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
            step_id TEXT REFERENCES execution_steps(id), operation_type TEXT NOT NULL, payload TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','processing','retry','completed','failed','cancelled')),
            attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 5,
            next_retry_at TEXT NOT NULL, lease_until TEXT, lease_owner TEXT, last_error TEXT,
            idempotency_key TEXT UNIQUE, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE idempotency_keys (
            id INTEGER PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE, operation_type TEXT NOT NULL,
            execution_id TEXT REFERENCES executions(id), step_id TEXT REFERENCES execution_steps(id),
            status TEXT NOT NULL, result_reference TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE event_log (
            id INTEGER PRIMARY KEY, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL,
            event_type TEXT NOT NULL, details TEXT, created_at TEXT NOT NULL
        );
        CREATE INDEX idx_executions_status_created ON executions(status, created_at);
        CREATE INDEX idx_steps_execution ON execution_steps(execution_id, id);
        CREATE INDEX idx_operations_claim ON pending_operations(status, next_retry_at, lease_until);
        CREATE INDEX idx_events_entity ON event_log(entity_type, entity_id, id);
    """
    for statement in script.split(";\n"):
        if statement.strip():
            connection.execute(statement)


MIGRATIONS: tuple[tuple[int, str, Migration], ...] = (
    (1, "initial workflow persistence schema", _initial_schema),
    (2, "credentials and credential keys schema", _credentials_schema),
    (3, "http idempotency schema", _http_idempotency_schema),
    (4, "events dedup session column", _events_dedup_session_schema),
    (5, "events session composite pk", _events_session_pk_schema),
    (6, "pending_operations nullable execution_id", _pending_operations_nullable_execution_id_schema),
)


def apply(connection: sqlite3.Connection) -> int:
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)")
    connection.commit()
    applied = current_version(connection)
    available = {version for version, _, _ in MIGRATIONS}
    if applied > max(available, default=0):
        raise RuntimeError(f"Database schema version {applied} is newer than supported")
    for version, name, migration in MIGRATIONS:
        if connection.execute("SELECT 1 FROM schema_migrations WHERE version = ?", (version,)).fetchone():
            continue
        try:
            connection.execute("BEGIN IMMEDIATE")
            migration(connection)
            connection.execute("INSERT INTO schema_migrations(version,name,applied_at) VALUES(?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))", (version, name))
            connection.commit()
        except Exception:
            connection.rollback()
            raise
    return current_version(connection)


def current_version(connection: sqlite3.Connection) -> int:
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'").fetchone():
        return 0
    row = connection.execute("SELECT COALESCE(MAX(version),0) FROM schema_migrations").fetchone()
    return int(row[0])
