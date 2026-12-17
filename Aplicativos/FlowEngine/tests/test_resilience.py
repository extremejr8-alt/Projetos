from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import textwrap
import time
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event, Thread

import pytest

from flowengine.storage import DatabaseManager

PROJECT = Path(__file__).resolve().parents[1]

MINIMAL_WORKFLOW_YAML = """
id: minimal
name: Minimal Workflow
version: "1"
nodes:
  - id: only
    type: core.start
    config: {}
"""


def _run_worker(database: Path, script: str, *args: str, timeout: int = 30) -> str:
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(script), str(database), *args],
        cwd=PROJECT,
        env={**os.environ, "PYTHONPATH": str(PROJECT)},
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def _seed(database: Path) -> None:
    with DatabaseManager(database) as db:
        db.repositories.create_workflow("test", MINIMAL_WORKFLOW_YAML, workflow_id="wf")
        db.repositories.create_execution("wf", execution_id="ex")


def test_repository_filters_pages_order_and_empty_results(tmp_path):
    database = tmp_path / "pagination.db"
    with DatabaseManager(database) as db:
        repo = db.repositories
        repo.create_workflow("test", MINIMAL_WORKFLOW_YAML, workflow_id="wf")
        for index in range(5):
            repo.create_execution("wf", execution_id=f"ex-{index}")
        operation_ids = []
        for index in range(5):
            operation_ids.append(repo.enqueue("ex-0", f"kind-{index}", {}, idempotency_key=f"key-{index}")["id"])
        with db.transaction() as conn:
            for operation_id, status in zip(operation_ids, ("processing", "pending", "pending", "completed", "failed")):
                conn.execute("UPDATE pending_operations SET status=? WHERE id=?", (status, operation_id))
        executions = repo.list_executions(limit=2)
        assert [(row["created_at"], row["id"]) for row in executions] == sorted(((row["created_at"], row["id"]) for row in repo.list_executions()), reverse=True)[:2]
        assert len(executions) == 2
        pages = repo.list_executions(limit=2, offset=0) + repo.list_executions(limit=2, offset=2) + repo.list_executions(limit=2, offset=4)
        assert len(pages) == 5 and len({row["id"] for row in pages}) == 5
        assert pages == sorted(pages, key=lambda row: (row["created_at"], row["id"]), reverse=True)
        assert [row["id"] for row in repo.list_executions(limit=2, offset=4)] == ["ex-0"]
        assert repo.list_executions(status="missing") == []
        assert len(repo.list_operations("pending", limit=10)) == 2
        assert len(repo.list_operations("completed", limit=10)) == 1
        assert repo.list_operations(limit=2, offset=0) == sorted(repo.list_operations(), key=lambda row: (row["created_at"], row["id"]), reverse=True)[:2]
        assert len(repo.list_operations("failed", limit=10)) == 1
        assert repo.list_operations("missing") == []
        repo.event("filter-test", "entity-a", "event.one", {"index": 1})
        repo.event("filter-test", "entity-b", "event.two", {"index": 2})
        repo.event("other", "entity-a", "event.three", {"index": 3})
        assert len(repo.events("filter-test")) == 2
        assert len(repo.events(entity_id="entity-a")) == 2
        assert len(repo.events("filter-test", "entity-a")) == 1
        assert repo.events("absent") == []
        versions = repo.workflow_versions("wf")
        assert len(versions) == 1 and versions[0]["version"] == 1
        first = repo.list_operations(limit=2, offset=0)
        second = repo.list_operations(limit=2, offset=2)
        last = repo.list_operations(limit=2, offset=4)
        assert len(first) == 2 and len(second) == 2 and len(last) == 1
        assert len({row["id"] for row in first + second + last}) == 5
        assert len(repo.list_operations(limit=2, offset=99)) == 0
        for call in (lambda: repo.list_executions(limit=0), lambda: repo.list_executions(offset=-1), lambda: repo.list_operations(limit=0), lambda: repo.list_operations(offset=-1), lambda: repo.list_workflows(limit=0), lambda: repo.list_workflows(offset=-1)):
            with pytest.raises(ValueError): call()
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_wal_process_writers_and_concurrent_readers(tmp_path):
    database = tmp_path / "readers-writers.db"
    _seed(database)
    with DatabaseManager(database) as db:
        assert db.connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"

    writer = """
        import sys
        from flowengine.storage import DatabaseManager
        with DatabaseManager(sys.argv[1], timeout_seconds=5) as db:
            for n in range(50): db.repositories.create_execution('wf', execution_id=f'write-{n}')
    """
    start = Event()
    def reader():
        with DatabaseManager(database) as db:
            start.wait(timeout=5)
            end = time.monotonic() + 0.15
            while time.monotonic() < end:
                db.repositories.list_executions(limit=10)
    with ThreadPoolExecutor(max_workers=5) as pool:
        writer_future = pool.submit(_run_worker, database, writer)
        readers = [pool.submit(reader) for _ in range(4)]
        start.set()
        writer_future.result()
        for future in readers: future.result()
    with DatabaseManager(database) as db:
        assert db.connection.execute("SELECT count(*) FROM executions").fetchone()[0] == 51
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_concurrent_idempotency_enqueues_one_operation(tmp_path):
    database = tmp_path / "idempotency.db"
    _seed(database)
    worker = """
        import sys
        from flowengine.storage import DatabaseManager
        with DatabaseManager(sys.argv[1], timeout_seconds=10) as db:
            op = db.repositories.enqueue('ex', 'local', {'worker':sys.argv[2]}, idempotency_key='shared')
            print(op['id'])
    """
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(lambda i: _run_worker(database, worker, str(i)), range(8)))
    assert len(set(ids)) == 1
    with DatabaseManager(database) as db:
        assert db.connection.execute("SELECT count(*) FROM pending_operations").fetchone()[0] == 1
        assert db.connection.execute("SELECT count(*) FROM idempotency_keys").fetchone()[0] == 1
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_invalid_step_status_and_foreign_step_are_rejected(tmp_path):
    database = tmp_path / "invalid-state.db"
    with DatabaseManager(database) as db:
        repo = db.repositories
        repo.create_workflow("test", MINIMAL_WORKFLOW_YAML, workflow_id="wf")
        repo.create_execution("wf", execution_id="ex")
        repo.create_step("ex", "node", "task", step_id="step")
        with pytest.raises(ValueError, match="invalid step status"):
            repo.finish_step("step", "nonsense")
        with pytest.raises(ValueError, match="does not belong"):
            repo.enqueue("ex", "local", {}, step_id="missing")
        with pytest.raises(sqlite3.IntegrityError):
            with db.transaction() as conn:
                conn.execute("UPDATE execution_steps SET status='invalid' WHERE id='step'")
        assert repo.finish_step("step", "completed")


def test_idempotency_replay_while_pending_retry_and_processing(tmp_path):
    database = tmp_path / "idempotency-replay.db"
    with DatabaseManager(database) as db:
        repo = db.repositories
        repo.create_workflow("test", MINIMAL_WORKFLOW_YAML, workflow_id="wf")
        repo.create_execution("wf", execution_id="ex")
        for key in ("pending", "processing", "retry"):
            first = repo.enqueue("ex", "local", {"original": True}, idempotency_key=key)
            if key == "processing":
                repo.claim_operation("worker")
            elif key == "retry":
                repo.claim_operation("worker")
                repo.finish_operation(first["id"], error="transient")
            replay = repo.enqueue("ex", "local", {"original": False}, idempotency_key=key)
            assert replay["id"] == first["id"]
            assert replay["payload"] == '{"original":true}'


def test_idempotency_replay_during_retry_and_after_terminal(tmp_path):
    database = tmp_path / "replay.db"
    with DatabaseManager(database) as db:
        repo = db.repositories
        repo.create_workflow("test", MINIMAL_WORKFLOW_YAML, workflow_id="wf")
        repo.create_execution("wf", execution_id="ex")
        first = repo.enqueue("ex", "local", {}, idempotency_key="retry", max_attempts=1)
        assert repo.claim_operation("worker")["id"] == first["id"]
        assert repo.finish_operation(first["id"], error="failed")
        with pytest.raises(ValueError, match="finalized"):
            repo.enqueue("ex", "local", {}, idempotency_key="retry")
        succeeded = repo.enqueue("ex", "local", {}, idempotency_key="done")
        assert repo.claim_operation("worker")["id"] == succeeded["id"]
        assert repo.finish_operation(succeeded["id"])
        with pytest.raises(ValueError, match="finalized"):
            repo.enqueue("ex", "local", {}, idempotency_key="done")


def test_racing_terminal_execution_and_duplicate_step_completion(tmp_path):
    database = tmp_path / "terminal.db"
    _seed(database)
    with DatabaseManager(database) as db:
        db.repositories.create_step("ex", "node", "task", status="running", step_id="step")
    barrier = Barrier(2)
    def finish(status):
        with DatabaseManager(database) as db:
            barrier.wait()
            return db.repositories.set_execution_status("ex", status)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(finish, ("completed", "failed"))) == [False, True]
    with DatabaseManager(database) as db:
        barrier = Barrier(2)
        outcomes = []
        def finish_step(status):
            with DatabaseManager(database) as manager:
                barrier.wait()
                outcomes.append(manager.repositories.finish_step("step", status))
        workers = [Thread(target=finish_step, args=(state,)) for state in ("completed", "failed")]
        for worker in workers: worker.start()
        for worker in workers: worker.join()
        assert sorted(outcomes) == [False, True]
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_retry_exponential_cap_max_attempts_and_expired_lease_recovery(tmp_path):
    database = tmp_path / "retry-bounds.db"
    with DatabaseManager(database) as db:
        repo = db.repositories
        repo.create_workflow("test", MINIMAL_WORKFLOW_YAML, workflow_id="wf")
        repo.create_execution("wf", execution_id="ex")
        operation = repo.enqueue("ex", "local", {}, idempotency_key="retry", max_attempts=4)
        with pytest.raises(ValueError, match="retry delays"):
            repo.finish_operation(operation["id"], error="x", initial_delay=0)
        expected_delays = (2, 4, 5)
        for attempt, delay in enumerate(expected_delays, 1):
            claimed = repo.claim_operation(f"worker-{attempt}")
            assert claimed["attempts"] == attempt
            before = datetime.now(timezone.utc)
            assert repo.finish_operation(operation["id"], error="transient", initial_delay=2, max_delay=5)
            row = repo.list_operations("retry")[0]
            retry_at = datetime.fromisoformat(row["next_retry_at"])
            assert before + timedelta(seconds=delay - 1) < retry_at <= datetime.now(timezone.utc) + timedelta(seconds=delay + 1)
            with db.transaction() as conn:
                conn.execute("UPDATE pending_operations SET next_retry_at=? WHERE id=?", ((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(), operation["id"]))
        claimed = repo.claim_operation("worker-last")
        assert claimed["attempts"] == 4
        assert repo.finish_operation(operation["id"], error="exhausted")
        assert repo.list_operations("failed")[0]["attempts"] == 4
        assert repo.claim_operation("no-more") is None

        expiring = repo.enqueue("ex", "local", {}, idempotency_key="expired")
        claimed = repo.claim_operation("crashed-worker", lease_seconds=1)
        assert claimed["id"] == expiring["id"]
        with db.transaction() as conn:
            conn.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", ((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(), expiring["id"]))
        recovery = repo.recover()
        assert recovery["operations_retry"] == 1
        assert repo.claim_operation("recovered-worker")["id"] == expiring["id"]
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_restart_recovery_preserves_completed_operation_and_completed_execution(tmp_path):
    database = tmp_path / "crash-after-success.db"
    _seed(database)
    worker = """
        import os, sys
        from flowengine.storage import DatabaseManager
        db=DatabaseManager(sys.argv[1]); db.initialize(); r=db.repositories
        op=r.enqueue('ex','local',{},idempotency_key='completed-op')
        r.claim_operation('worker'); r.finish_operation(op['id'])
        r.set_execution_status('ex','completed',output={'ok':True})
        os._exit(25)
    """
    result = subprocess.run([sys.executable, "-c", textwrap.dedent(worker), str(database)], cwd=PROJECT, env={**os.environ, "PYTHONPATH": str(PROJECT)}, timeout=20)
    assert result.returncode == 25
    with DatabaseManager(database) as db:
        repo=db.repositories
        assert repo.recover(force=True)=={"executions_interrupted":0,"steps_interrupted":0,"operations_retry":0,"operations_failed":0}
        assert repo.get_execution("ex")["status"]=="completed"
        assert repo.list_operations("completed")[0]["idempotency_key"]=="completed-op"
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0]=="ok"


def test_restart_recovery_after_committed_execution_step_and_pending_operation(tmp_path):
    database = tmp_path / "crash-after-commit.db"
    _seed(database)
    worker = """
        import os, sys
        from flowengine.storage import DatabaseManager
        db = DatabaseManager(sys.argv[1]); db.initialize()
        r = db.repositories
        r.set_execution_status('ex','running')
        r.create_step('ex','node','task',status='running',step_id='step')
        r.enqueue('ex','local',{},step_id='step',idempotency_key='durable')
        r.claim_operation('dead-worker',lease_seconds=60)
        os._exit(24)
    """
    result = subprocess.run([sys.executable, "-c", textwrap.dedent(worker), str(database)], cwd=PROJECT, env={**os.environ, "PYTHONPATH": str(PROJECT)}, timeout=20)
    assert result.returncode == 24
    with DatabaseManager(database) as db:
        repo = db.repositories
        assert repo.get_execution("ex")["status"] == "running"
        assert repo.list_steps("ex")[0]["status"] == "running"
        assert repo.list_operations("processing")[0]["attempts"] == 1
        recovered = repo.recover(force=True)
        assert recovered == {"executions_interrupted": 1, "steps_interrupted": 1, "operations_retry": 1, "operations_failed": 0}
        assert repo.get_execution("ex")["status"] == "interrupted"
        assert repo.list_steps("ex")[0]["status"] == "interrupted"
        op = repo.list_operations("retry")[0]
        assert op["attempts"] == 1 and op["idempotency_key"] == "durable"
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_crash_inside_transaction_rolls_back_only_uncommitted_record(tmp_path):
    database = tmp_path / "crash.db"
    _seed(database)
    worker = """
        import os, sys
        from flowengine.storage import DatabaseManager
        db = DatabaseManager(sys.argv[1]); db.initialize()
        db.connection.execute(\"INSERT INTO executions(id,workflow_id,workflow_version,status,trigger_type,created_at,updated_at) VALUES('lost','wf',1,'pending','manual','now','now')\")
        os._exit(23)
    """
    result = subprocess.run([sys.executable, "-c", textwrap.dedent(worker), str(database)], cwd=PROJECT, env={**os.environ, "PYTHONPATH": str(PROJECT)}, timeout=20)
    assert result.returncode == 23
    with DatabaseManager(database) as db:
        assert db.repositories.get_execution("lost") is None
        assert db.repositories.get_execution("ex") is not None
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_busy_timeout_and_transaction_rollback(tmp_path):
    database = tmp_path / "busy.db"
    db = DatabaseManager(database, timeout_seconds=0.2, wal_enabled=False)
    db.initialize()
    connection = db.connection
    assert connection is not None
    connection.execute("CREATE TABLE probe(value INTEGER)")
    connection.commit()
    blocker = sqlite3.connect(database, timeout=0)
    blocker.execute("BEGIN EXCLUSIVE")
    start = time.monotonic()
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        with db.transaction() as conn:
            conn.execute("INSERT INTO probe VALUES (1)")
    assert 0.15 <= time.monotonic() - start < 2
    blocker.rollback()
    blocker.close()
    with pytest.raises(RuntimeError):
        with db.transaction() as conn:
            conn.execute("INSERT INTO probe VALUES (2)")
            raise RuntimeError("rollback")
    assert connection.execute("SELECT count(*) FROM probe").fetchone()[0] == 0
    assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    db.close()
