"""Tests for the SQLite read-only historical repository."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest

from ram_guardian.config import Config
from ram_guardian.read_repository import (
    CPURecord,
    DatabaseInvalidError,
    DatabaseNotFoundError,
    ProcessIdentity,
    ReadRepository,
    ReadRepositoryError,
    SchemaCompatibilityError,
)

SCHEMA = """
CREATE TABLE schema_info (version INTEGER PRIMARY KEY, applied_at REAL NOT NULL);
INSERT INTO schema_info VALUES (2, 1.0);
CREATE TABLE memory_samples (
    id INTEGER PRIMARY KEY, timestamp REAL NOT NULL, total_kb INTEGER NOT NULL,
    free_kb INTEGER NOT NULL, available_kb INTEGER NOT NULL, buffers_kb INTEGER NOT NULL,
    cached_kb INTEGER NOT NULL, swap_total_kb INTEGER NOT NULL, swap_free_kb INTEGER NOT NULL,
    ram_used_percent REAL NOT NULL, swap_used_percent REAL
);
CREATE TABLE cpu_global_samples (
    id INTEGER PRIMARY KEY, timestamp REAL NOT NULL,
    user_jiffies INTEGER, nice_jiffies INTEGER, system_jiffies INTEGER,
    idle_jiffies INTEGER, iowait_jiffies INTEGER, irq_jiffies INTEGER,
    softirq_jiffies INTEGER, steal_jiffies INTEGER, guest_jiffies INTEGER,
    guest_nice_jiffies INTEGER, usage_percent REAL, num_cpus INTEGER NOT NULL,
    source TEXT NOT NULL
);
CREATE TABLE process_samples (
    id INTEGER PRIMARY KEY, timestamp REAL NOT NULL, pid INTEGER NOT NULL,
    name TEXT NOT NULL, utime_jiffies INTEGER NOT NULL, stime_jiffies INTEGER NOT NULL,
    cutime_jiffies INTEGER NOT NULL, cstime_jiffies INTEGER NOT NULL,
    starttime_jiffies INTEGER NOT NULL, num_threads INTEGER NOT NULL,
    rss_pages INTEGER NOT NULL, cpu_percent REAL
);
"""


def make_config(tmp_path: Path, db: Path) -> Config:
    config = tmp_path / "guardian.yaml"
    config.write_text(f"""read_only: true
storage:
  path: "{db}"
logging:
  path: "{tmp_path / "ram.log"}"
""")
    return Config(config)


def make_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany(
        """INSERT INTO memory_samples VALUES
        (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (1, 10.0, 100, 20, 60, 5, 10, 200, 100, 40.0, 50.0),
            (2, 20.0, 100, 30, 70, 5, 10, 200, 200, 30.0, None),
            (3, 20.0, 100, 40, 80, 5, 10, 200, 150, 20.0, 25.0),
        ],
    )
    conn.execute("""INSERT INTO cpu_global_samples VALUES
        (1, 10.0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20.0, 4, 'unknown')""")
    conn.execute(
        """INSERT INTO cpu_global_samples VALUES
        (2, 20.0, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 12.5, 4, 'top')"""
    )
    conn.executemany(
        """INSERT INTO process_samples VALUES
        (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (1, 10.0, 7, "old", 1, 2, 0, 0, 100, 1, 10, None),
            (2, 20.0, 7, "old", 2, 3, 0, 0, 100, 1, 11, 5.0),
            (3, 30.0, 7, "new", 1, 1, 0, 0, 200, 1, 12, None),
        ],
    )
    conn.commit()
    conn.close()


def test_open_is_read_only_and_preserves_bytes(tmp_path):
    db = tmp_path / "history.db"
    make_db(db)
    before = hashlib.sha256(db.read_bytes()).digest()
    repo = ReadRepository(make_config(tmp_path, db))
    with pytest.raises(sqlite3.OperationalError):
        repo._conn.execute(
            "INSERT INTO memory_samples VALUES (9, 9, 1, 1, 1, 1, 1, 1, 1, 1, 1)"
        )
    repo.close()
    assert hashlib.sha256(db.read_bytes()).digest() == before


def test_missing_database_or_directory_is_not_created(tmp_path):
    db = tmp_path / "missing" / "history.db"
    with pytest.raises(DatabaseNotFoundError):
        ReadRepository(make_config(tmp_path, db))
    assert not db.exists()
    assert not db.parent.exists()


def test_temporal_queries_are_ascending_bounded_and_typed(tmp_path):
    db = tmp_path / "history.db"
    make_db(db)
    with ReadRepository(make_config(tmp_path, db)) as repo:
        memory = repo.get_memory_samples(10, 20)
        swap = repo.get_swap_samples(10, 20)
        cpu = repo.get_cpu_samples(10, 20)
        processes = repo.get_process_samples(10, 20, pid=7)
    assert [row.id for row in memory] == [1, 2, 3]
    assert [row.timestamp for row in swap] == [10.0, 20.0, 20.0]
    assert isinstance(cpu[0], CPURecord)
    assert cpu[0].source == "unknown"
    assert cpu[1].source == "top"
    assert cpu[1].user_jiffies is None
    assert memory[1].swap_used_percent is None
    assert [row.id for row in processes] == [1, 2]


def test_limits_empty_results_and_process_identity(tmp_path):
    db = tmp_path / "history.db"
    make_db(db)
    with ReadRepository(make_config(tmp_path, db)) as repo:
        assert [row.id for row in repo.get_memory_samples(0, 100, limit=2)] == [2, 3]
        assert [row.id for row in repo.get_process_samples(0, 100, pid=7, limit=1)] == [
            3
        ]
        assert [row.id for row in repo.get_swap_samples(0, 100, limit=2)] == [2, 3]
        assert [row.id for row in repo.get_cpu_samples(0, 100, limit=1)] == [2]
        assert repo.get_cpu_samples(100, 200) == []
        identities = repo.get_process_identities(0, 100, limit=1)
    assert identities == [ProcessIdentity(7, 200, 30.0, 30.0)]


@pytest.mark.parametrize(
    ("start", "end", "limit"), [(20, 10, None), (float("nan"), 1, None), (0, 1, 0)]
)
def test_invalid_query_parameters_are_rejected(tmp_path, start, end, limit):
    db = tmp_path / "history.db"
    make_db(db)
    with (
        ReadRepository(make_config(tmp_path, db)) as repo,
        pytest.raises(ValueError),
    ):
        repo.get_memory_samples(start, end, limit)


@pytest.mark.parametrize("version", [1, 3, 999])
def test_only_exact_schema_v2_is_accepted(tmp_path, version):
    db = tmp_path / f"schema-{version}.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE schema_info (version INTEGER PRIMARY KEY, applied_at REAL NOT NULL)"
    )
    conn.execute("INSERT INTO schema_info VALUES (?, 1.0)", (version,))
    conn.commit()
    conn.close()
    with pytest.raises(SchemaCompatibilityError):
        ReadRepository(make_config(tmp_path, db))


def test_malformed_schema_version_is_controlled(tmp_path):
    db = tmp_path / "malformed-schema.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE schema_info (version TEXT PRIMARY KEY, applied_at REAL NOT NULL)"
    )
    conn.execute("INSERT INTO schema_info VALUES ('two', 1.0)")
    conn.commit()
    conn.close()
    with pytest.raises(SchemaCompatibilityError):
        ReadRepository(make_config(tmp_path, db))


def test_missing_schema_is_controlled(tmp_path):
    db = tmp_path / "missing-schema.db"
    sqlite3.connect(db).close()
    with pytest.raises(SchemaCompatibilityError):
        ReadRepository(make_config(tmp_path, db))


def test_invalid_or_incompatible_database_is_controlled(tmp_path):
    invalid = tmp_path / "invalid.db"
    invalid.write_bytes(b"not sqlite")
    with pytest.raises(DatabaseInvalidError):
        ReadRepository(make_config(tmp_path, invalid))

    old = tmp_path / "old.db"
    conn = sqlite3.connect(old)
    conn.execute(
        "CREATE TABLE schema_info (version INTEGER PRIMARY KEY, applied_at REAL NOT NULL)"
    )
    conn.execute("INSERT INTO schema_info VALUES (1, 1.0)")
    conn.commit()
    conn.close()
    with pytest.raises(SchemaCompatibilityError):
        ReadRepository(make_config(tmp_path, old))


def test_close_rejects_later_queries(tmp_path):
    db = tmp_path / "history.db"
    make_db(db)
    repo = ReadRepository(make_config(tmp_path, db))
    repo.close()
    with pytest.raises(ReadRepositoryError):
        repo.get_memory_samples(0, 100)
