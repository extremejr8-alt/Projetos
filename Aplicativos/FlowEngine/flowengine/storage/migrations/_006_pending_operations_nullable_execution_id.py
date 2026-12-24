from __future__ import annotations

import sqlite3


def _pending_operations_nullable_execution_id_schema(connection: sqlite3.Connection) -> None:
    """
    Migration v6: Allow pending_operations.execution_id to be NULL.

    Enables durable non-execution operations (such as 'dispatch_event') to use
    the existing pending_operations queue, leases, retries, and recovery
    without creating synthetic rows in executions.
    """
    cols = connection.execute("PRAGMA table_info(pending_operations)").fetchall()
    if not cols:
        return
    for col in cols:
        if col[1] == "execution_id" and col[3] == 0:
            # Already nullable
            return

    connection.execute("""
        CREATE TABLE pending_operations_new (
            id TEXT PRIMARY KEY,
            execution_id TEXT REFERENCES executions(id) ON DELETE CASCADE,
            step_id TEXT REFERENCES execution_steps(id),
            operation_type TEXT NOT NULL,
            payload TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','processing','retry','completed','failed','cancelled')),
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 5,
            next_retry_at TEXT NOT NULL,
            lease_until TEXT,
            lease_owner TEXT,
            last_error TEXT,
            idempotency_key TEXT UNIQUE,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    connection.execute("""
        INSERT INTO pending_operations_new (
            id, execution_id, step_id, operation_type, payload, status,
            attempts, max_attempts, next_retry_at, lease_until, lease_owner,
            last_error, idempotency_key, created_at, updated_at
        )
        SELECT
            id, execution_id, step_id, operation_type, payload, status,
            attempts, max_attempts, next_retry_at, lease_until, lease_owner,
            last_error, idempotency_key, created_at, updated_at
        FROM pending_operations
    """)

    connection.execute("DROP TABLE pending_operations")
    connection.execute("ALTER TABLE pending_operations_new RENAME TO pending_operations")
    connection.execute("CREATE INDEX idx_operations_claim ON pending_operations(status, next_retry_at, lease_until)")
