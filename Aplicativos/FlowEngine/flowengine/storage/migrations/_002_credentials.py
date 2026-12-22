from __future__ import annotations

import sqlite3
from collections.abc import Callable


Migration = Callable[[sqlite3.Connection], None]


def _credentials_schema(connection: sqlite3.Connection) -> None:
    script = """
        CREATE TABLE IF NOT EXISTS credential_keys (
            id INTEGER PRIMARY KEY,
            key_id INTEGER NOT NULL UNIQUE,
            kek_encrypted TEXT NOT NULL,
            kek_nonce TEXT NOT NULL,
            kdf_salt TEXT NOT NULL,
            kdf_params TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            rotated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS credentials (
            id TEXT PRIMARY KEY,
            namespace TEXT NOT NULL,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            dek_encrypted TEXT NOT NULL,
            dek_nonce TEXT NOT NULL,
            value_encrypted TEXT NOT NULL,
            value_nonce TEXT NOT NULL,
            key_version INTEGER NOT NULL DEFAULT 1,
            expires_at TEXT,
            metadata TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(namespace, name),
            FOREIGN KEY (key_version) REFERENCES credential_keys(key_id)
        );

        CREATE INDEX IF NOT EXISTS idx_credentials_namespace ON credentials(namespace);
        CREATE INDEX IF NOT EXISTS idx_credentials_expires ON credentials(expires_at);
    """
    for statement in script.split(";\n"):
        if statement.strip():
            connection.execute(statement)


MIGRATION_002: Migration = _credentials_schema