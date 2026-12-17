from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from flowengine.storage.migrations import apply as apply_migrations
from flowengine.storage.repositories import Repositories


class DatabaseManager:
    def __init__(self, path: str | Path, timeout_seconds: float = 5.0, *, wal_enabled: bool = True):
        self.path = Path(path)
        self.timeout_seconds = timeout_seconds
        self.wal_enabled = wal_enabled
        self.connection: sqlite3.Connection | None = None
        self.repositories: Repositories | None = None
        self.schema_version = 0
        self.lock = threading.RLock()

    def initialize(self) -> None:
        if self.connection is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=self.timeout_seconds, check_same_thread=False)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(f"PRAGMA busy_timeout = {int(self.timeout_seconds * 1000)}")
            if self.wal_enabled:
                connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("SELECT 1")
            self.schema_version = apply_migrations(connection)
            self.repositories = Repositories(connection, self.lock)
            self.connection = connection
        except Exception:
            connection.close()
            raise

    def check(self) -> bool:
        if self.connection is None:
            return False
        try:
            self.connection.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        if self.connection is None:
            raise RuntimeError("DatabaseManager não inicializado")
        with self.lock:
            with self.connection:
                yield self.connection

    def close(self) -> None:
        if self.connection is not None:
            self.connection.close()
            self.connection = None
            self.repositories = None

    def __enter__(self) -> "DatabaseManager":
        self.initialize()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
