from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import textwrap
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from pathlib import Path

import pytest

from flowengine.storage import DatabaseManager


PROJECT = Path(__file__).resolve().parents[1]


def _run_worker(database: Path, script: str, *args: str, timeout: int = 30) -> str:
    env = {**os.environ, "PYTHONPATH": str(PROJECT)}
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(script), str(database), *args],
        cwd=PROJECT,
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_wal_multiple_process_writers_and_integrity(tmp_path):
    database = tmp_path / "writers.db"
    with DatabaseManager(database, timeout_seconds=10) as db:
        db.repositories.create_workflow("test", "nodes: []", workflow_id="wf")
        assert db.connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"

    worker = """
        import sys
        from flowengine.storage import DatabaseManager
        count = int(sys.argv[2])
        with DatabaseManager(sys.argv[1], timeout_seconds=10) as db:
            for n in range(count):
                db.repositories.create_execution('wf', execution_id=f'{sys.argv[3]}-{n}')
    """
    workers = 4
    writes_per_worker = 25
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_run_worker, database, worker, str(writes_per_worker), f"p{i}") for i in range(workers)]
        for future in futures:
            future.result()

    with DatabaseManager(database, timeout_seconds=10) as db:
        assert db.connection.execute("SELECT count(*) FROM executions").fetchone()[0] == workers * writes_per_worker
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_concurrent_same_idempotency_key_has_one_durable_operation(tmp_path):
    database = tmp_path / "idempotency.db"
    with DatabaseManager(database, timeout_seconds=10) as db:
        db.repositories.create_workflow("test", "nodes: []", workflow_id="wf")
        db.repositories.create_execution("wf", execution_id="ex")

    worker = """
        import sys
        from flowengine.storage import DatabaseManager
        with DatabaseManager(sys.argv[1], timeout_seconds=10) as db:
            op = db.repositories.enqueue('ex', 'local', {'worker':sys.argv[2]}, idempotency_key='shared-key')
            print(op['id'])
    """
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(lambda i: _run_worker(database, worker, str(i)), range(8)))

    assert len(set(ids)) == 1
    with DatabaseManager(database) as db:
        assert db.connection.execute("SELECT count(*) FROM pending_operations").fetchone()[0] == 1
        assert db.connection.execute("SELECT count(*) FROM idempotency_keys").fetchone()[0] == 1
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_repeated_idempotency_key_after_completed_or_failed_operation(tmp_path):
    database = tmp_path / "idempotency-terminal.db"
    with DatabaseManager(database) as db:
        repo = db.repositories
        repo.create_workflow("test", "nodes: []", workflow_id="wf")
        repo.create_execution("wf", execution_id="ex")
        for key in ("completed", "failed"):
            operation = repo.enqueue("ex", "local", {"key": key}, idempotency_key=key, max_attempts=1)
            claimed = repo.claim_operation("worker")
            assert claimed["id"] == operation["id"]
            assert repo.finish_operation(operation["id"], error=("no" if key == "failed" else None))
            with pytest.raises(ValueError, match="finalized"):
                repo.enqueue("ex", "local", {"changed": True}, idempotency_key=key)


def test_competing_execution_completion_and_step_finish_are_single_write(tmp_path):
    database = tmp_path / "completion.db"
    with DatabaseManager(database) as db:
        db.repositories.create_workflow("test", "nodes: []", workflow_id="wf")
        db.repositories.create_execution("wf", execution_id="ex")
        db.repositories.create_step("ex", "node", "task", status="running", step_id="step")

    barrier = Barrier(2)
    def finish(status: str) -> bool:
        with DatabaseManager(database) as db:
            barrier.wait()
            return db.repositories.set_execution_status("ex", status, output={"winner": status})

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(finish, ("completed", "failed")))
    assert sorted(outcomes) == [False, True]
    with DatabaseManager(database) as db:
        execution = db.repositories.get_execution("ex")
        assert execution["status"] in {"completed", "failed"}
        if execution["status"] == "failed":
            assert db.repositories.set_execution_status("ex", "completed") is False
        assert db.repositories.finish_step("step", "completed", output_data={"winner": 1})
        assert db.repositories.finish_step("step", "failed", error="duplicate") is False
        assert db.repositories.list_steps("ex")[0]["status"] == "completed"
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_readers_continue_during_wal_writes(tmp_path):
    database = tmp_path / "readers-writers.db"
    with DatabaseManager(database) as db:
        db.repositories.create_workflow("test", "nodes: []", workflow_id="wf")

    writer = """
        import sys
        from flowengine.storage import DatabaseManager
        with DatabaseManager(sys.argv[1], timeout_seconds=5) as db:
            for n in range(50):
                db.repositories.create_execution('wf', execution_id=f'write-{n}')
                db.repositories.list_executions(limit=1)
    """
    start = Event()
    def read_while_writing():
        with DatabaseManager(database) as db:
            start.wait(timeout=5)
            for _ in range(100): db.repositories.list_executions(limit=10)
    with ThreadPoolExecutor(max_workers=5) as pool:
        writer_future = pool.submit(_run_worker, database, writer)
        readers = [pool.submit(read_while_writing) for _ in range(4)]
        start.set()
        writer_future.result()
        for future in readers: future.result()
    with DatabaseManager(database) as db:
        assert db.connection.execute("SELECT count(*) FROM executions").fetchone()[0] == 50
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_process_crash_rolls_back_inflight_transaction(tmp_path):
    database = tmp_path / "crash-transaction.db"
    with DatabaseManager(database) as db:
        db.repositories.create_workflow("test", "nodes: []", workflow_id="wf")

    worker = """
        import os, sys
        from flowengine.storage import DatabaseManager
        db = DatabaseManager(sys.argv[1])
        db.initialize()
        db.connection.execute(\"INSERT INTO executions(id,workflow_id,workflow_version,status,trigger_type,created_at,updated_at) VALUES('uncommitted','wf',1,'pending','manual','now','now')\")
        os._exit(23)
    """
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(worker), str(database)],
        cwd=PROJECT,
        env={**os.environ, "PYTHONPATH": str(PROJECT)},
        timeout=20,
    )
    assert result.returncode == 23
    with DatabaseManager(database) as db:
        assert db.repositories.get_execution("uncommitted") is None
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_busy_timeout_is_respected_and_rollback_preserves_integrity(tmp_path):
    database = tmp_path / "busy.db"
    db = DatabaseManager(database, timeout_seconds=0.2, wal_enabled=False)
    db.initialize()
    connection = db.connection
    assert connection is not None
    assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "delete"
    connection.execute("CREATE TABLE probe(value INTEGER)")
    connection.commit()

    blocker = sqlite3.connect(database, timeout=0)
    blocker.execute("BEGIN EXCLUSIVE")
    start = time.monotonic()
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        with db.transaction() as conn:
            conn.execute("INSERT INTO probe VALUES (1)")
    elapsed = time.monotonic() - start
    blocker.rollback()
    blocker.close()
    assert 0.15 <= elapsed < 2

    with pytest.raises(RuntimeError):
        with db.transaction() as conn:
            conn.execute("INSERT INTO probe VALUES (2)")
            raise RuntimeError("simulate abrupt transaction failure")
    assert connection.execute("SELECT count(*) FROM probe").fetchone()[0] == 0
    assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    db.close()
