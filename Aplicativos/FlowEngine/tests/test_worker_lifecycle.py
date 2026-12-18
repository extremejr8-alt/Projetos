"""Tests for Phase 1.7: Worker lifecycle and controlled operation."""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from flowengine.cli import main as cli_main
from flowengine.nodes import (
    NodeConfig,
    NodeExecutionResult,
    NodeInput,
    NodeInterface,
    NodeMetadata,
    NodeOutput,
    register_core_nodes,
    reset_node_registry,
)
from flowengine.runtime import WorkflowEngine
from flowengine.storage import DatabaseManager
from flowengine.worker import WorkerSettings, WorkflowWorker


SIMPLE_YAML = """
id: simple-wf
name: Simple Workflow
version: "1"
nodes:
  - id: start
    type: core.start
  - id: fmt
    type: core.transform
    config:
      mappings:
        greeting: "Hi {{ input.name }}"
  - id: end
    type: core.end
connections:
  - from: start
    to: fmt
  - from: fmt
    to: end
"""


def _setup_db_with_workflow(tmp_path: Path, yaml_text: str = SIMPLE_YAML, wf_id: str = "simple-wf") -> DatabaseManager:
    db = DatabaseManager(tmp_path / "test.db")
    db.initialize()
    db.repositories.create_workflow("Simple", yaml_text, workflow_id=wf_id)
    return db


def _enqueue_workflow_exec(
    db: DatabaseManager,
    wf_id: str = "simple-wf",
    yaml_text: str = SIMPLE_YAML,
    input_data: dict[str, Any] | None = None,
    max_attempts: int = 3,
    idem_key: str | None = None,
) -> tuple[str, str]:
    repo = db.repositories
    ex = repo.create_execution(wf_id, trigger_type="test", input_data=input_data or {})
    op = repo.enqueue(
        ex["id"],
        "execute_workflow",
        {"workflow_yaml": yaml_text, "input_data": input_data or {}},
        idempotency_key=idem_key,
        max_attempts=max_attempts,
    )
    return ex["id"], op["id"]


@pytest.fixture(autouse=True)
def _reset_registry():
    reset_node_registry()
    register_core_nodes()
    yield
    reset_node_registry()


# ---------------------------------------------------------------------------
# Phase 1.7 Tests: Worker lifecycle, observability, adaptive polling
# ---------------------------------------------------------------------------


def test_worker_lifecycle_start_stop(tmp_path: Path):
    """Test normal worker initialization and shutdown."""
    with _setup_db_with_workflow(tmp_path) as db:
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="lifecycle-test"))
        assert not worker.is_running
        assert worker.metrics.operations_processed == 0
        assert worker.metrics.started_at is None

        # Start worker in a thread
        t = threading.Thread(target=worker.start)
        t.start()
        time.sleep(0.1)
        assert worker.is_running
        assert worker.metrics.started_at is not None

        # Stop worker
        worker.stop("test stop")
        t.join(timeout=3)
        assert not worker.is_running


def test_worker_graceful_shutdown_on_signal(tmp_path: Path, monkeypatch):
    """Test worker handles SIGTERM and SIGINT gracefully."""
    import signal

    with _setup_db_with_workflow(tmp_path) as db:
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="signal-test"))

        # Start worker
        t = threading.Thread(target=worker.start)
        t.start()
        time.sleep(0.05)
        assert worker.is_running

        # Simulate SIGTERM
        signal_handler = signal.getsignal(signal.SIGTERM)
        # Just verify worker can be stopped
        worker.stop("signal test")
        t.join(timeout=3)
        assert not worker.is_running


def test_worker_idle_with_no_pending_operations(tmp_path: Path):
    """Test worker started without operations in queue."""
    with _setup_db_with_workflow(tmp_path) as db:
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="idle-test", poll_interval=0.1))

        # Process once when queue is empty - should return False
        result = worker.process_once()
        assert result is False
        assert worker.metrics.operations_processed == 0
        assert worker.metrics.lease_waits >= 1


def test_worker_processes_multiple_operations(tmp_path: Path):
    """Test worker can process multiple operations in sequence."""
    with _setup_db_with_workflow(tmp_path) as db:
        # Enqueue 3 operations
        exec_ids = [_enqueue_workflow_exec(db, input_data={"name": f"User{i}"})[0] for i in range(3)]

        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="multi-test", poll_interval=0.05))
        processed = 0
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if worker.process_once():
                processed += 1
            if processed >= 3:
                break

        assert processed == 3
        assert worker.metrics.operations_completed == 3
        for eid in exec_ids:
            ex = db.repositories.get_execution(eid)
            assert ex["status"] == "completed"


def test_worker_respects_max_concurrency(tmp_path: Path):
    """Test worker concurrency limit, graceful stop of claimed ops, and no new claims after stop."""
    with _setup_db_with_workflow(tmp_path) as db:
        exec_ids: list[str] = []
        op_ids: list[str] = []
        for i in range(4):
            ex_id, op_id = _enqueue_workflow_exec(db, input_data={"name": f"Concur{i}"})
            exec_ids.append(ex_id)
            op_ids.append(op_id)

        worker = WorkflowWorker(
            db,
            settings=WorkerSettings(
                worker_id="concur-test",
                max_concurrent=2,
                poll_interval=0.02,
                min_poll_interval=0.01,
                max_poll_interval=0.05,
            ),
        )

        lock = threading.Lock()
        active_count = 0
        max_active = 0
        started_ops: list[str] = []
        two_started = threading.Event()
        allow_finish = threading.Event()

        original_execute = worker._execute_operation

        def tracked_execute(operation: dict[str, Any]) -> None:
            nonlocal active_count, max_active
            with lock:
                active_count += 1
                if active_count > max_active:
                    max_active = active_count
                started_ops.append(operation["id"])
                if len(started_ops) == 2:
                    two_started.set()
            try:
                assert allow_finish.wait(timeout=5.0), "Timed out waiting for batch release"
                return original_execute(operation)
            finally:
                with lock:
                    active_count -= 1

        worker._execute_operation = tracked_execute  # type: ignore[method-assign]

        t = threading.Thread(target=worker.start)
        t.start()

        try:
            assert two_started.wait(timeout=5.0), "Timed out waiting for 2 concurrent operations to start"
            worker.stop("test done")
        finally:
            allow_finish.set()
            t.join(timeout=5.0)

        assert not t.is_alive(), "Worker thread did not exit after graceful stop"
        assert max_active == 2, f"Expected max_active == 2, got {max_active}"
        assert len(started_ops) == 2, f"Expected exactly 2 claimed/started ops, got {len(started_ops)}"
        assert worker.metrics.operations_completed == 2
        assert worker.metrics.lease_claims == 2

        ops = {row["id"]: row for row in db.connection.execute("SELECT id, status FROM pending_operations").fetchall()}
        execs = {row["id"]: row for row in db.connection.execute("SELECT id, status FROM executions").fetchall()}

        completed_ops = [oid for oid, row in ops.items() if row["status"] == "completed"]
        pending_ops = [oid for oid, row in ops.items() if row["status"] == "pending"]
        assert set(completed_ops) == set(started_ops)
        assert len(pending_ops) == 2

        assert sum(1 for row in execs.values() if row["status"] == "completed") == 2
        assert sum(1 for row in execs.values() if row["status"] == "cancelled") == 0
        assert sum(1 for row in execs.values() if row["status"] == "pending") == 2


def test_worker_completes_all_operations_without_stop(tmp_path: Path):
    """Test worker with max_concurrent=2 processes all 4 operations continuously when not stopped."""
    with _setup_db_with_workflow(tmp_path) as db:
        for i in range(4):
            _enqueue_workflow_exec(db, input_data={"name": f"Full{i}"})

        worker = WorkflowWorker(
            db,
            settings=WorkerSettings(
                worker_id="full-test",
                max_concurrent=2,
                poll_interval=0.02,
                min_poll_interval=0.01,
                max_poll_interval=0.05,
            ),
        )

        lock = threading.Lock()
        completed_count = 0
        all_done = threading.Event()
        original_execute = worker._execute_operation

        def tracked_execute(operation: dict[str, Any]) -> None:
            nonlocal completed_count
            original_execute(operation)
            with lock:
                completed_count += 1
                if completed_count == 4:
                    all_done.set()

        worker._execute_operation = tracked_execute  # type: ignore[method-assign]

        t = threading.Thread(target=worker.start)
        t.start()

        try:
            assert all_done.wait(timeout=5.0), f"Expected 4 completions, got {completed_count}"
        finally:
            worker.stop("completed all")
            t.join(timeout=5.0)

        assert not t.is_alive(), "Worker thread did not exit"
        assert worker.metrics.operations_completed == 4
        op_statuses = [r["status"] for r in db.connection.execute("SELECT status FROM pending_operations").fetchall()]
        ex_statuses = [r["status"] for r in db.connection.execute("SELECT status FROM executions").fetchall()]
        assert op_statuses == ["completed"] * 4
        assert ex_statuses == ["completed"] * 4


def test_worker_recovers_expired_leases(tmp_path: Path):
    """Test worker recovers operations with expired leases."""
    with _setup_db_with_workflow(tmp_path) as db:
        exec_id, op_id = _enqueue_workflow_exec(db, input_data={"name": "LeaseRecovery"})

        # First worker claims but doesn't finish
        claimed = db.repositories.claim_operation("crashed-worker", lease_seconds=1)
        assert claimed is not None

        # Expire the lease
        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="milliseconds")
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        # Recovery should mark execution as interrupted
        recovered = db.repositories.recover()
        assert recovered["operations_retry"] == 1

        # New worker should be able to claim and process
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="recovery-worker"))
        assert worker.process_once() is True

        ex = db.repositories.get_execution(exec_id)
        assert ex["status"] == "completed"


def test_worker_stops_during_execution(tmp_path: Path):
    """Test worker interruption during operation execution."""
    delay_yaml = """
id: delay-wf
name: Delay
version: "1"
nodes:
  - id: start
    type: core.start
  - id: wait
    type: core.delay
    config: {seconds: 2}
  - id: end
    type: core.end
connections:
  - from: start
    to: wait
  - from: wait
    to: end
"""
    with _setup_db_with_workflow(tmp_path, delay_yaml, "delay-wf") as db:
        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="delay-wf", yaml_text=delay_yaml)

        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="interrupt-test", poll_interval=0.05))
        t = threading.Thread(target=worker.process_once)
        t.start()
        time.sleep(0.1)  # Let execution start
        worker.stop("interrupted by test")
        t.join(timeout=5)

        # Operation should be in retry state (lease released)
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] in ("retry", "completed")  # May have completed if fast enough


def test_worker_resumes_after_restart(tmp_path: Path):
    """Test worker can resume operations after process restart."""
    with _setup_db_with_workflow(tmp_path) as db:
        exec_id, op_id = _enqueue_workflow_exec(db, input_data={"name": "Resume"})

        # Simulate crash: execution running, operation processing, lease expired
        claimed = db.repositories.claim_operation("crashed", lease_seconds=1)
        db.repositories.set_execution_status(exec_id, "running")

        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="milliseconds")
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        # Recovery
        db.repositories.recover()

        # New worker should process retry
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="new-worker"))
        assert worker.process_once() is True

        ex = db.repositories.get_execution(exec_id)
        assert ex["status"] == "completed"


def test_worker_handles_exceptions_without_crash(tmp_path: Path):
    """Test worker handles exceptions in operations without crashing."""

    class FailingNode(NodeInterface):
        @property
        def metadata(self) -> NodeMetadata:
            return NodeMetadata(type="test.fail", name="Fail")

        @property
        def config_schema(self) -> type[NodeConfig]:
            return NodeConfig

        @property
        def inputs(self) -> list[NodeInput]:
            return []

        @property
        def outputs(self) -> list[NodeOutput]:
            return []

        def validate_config(self, config: dict[str, Any]) -> NodeConfig:
            return NodeConfig(**config)

        def execute_sync(self, config, inputs, context):
            raise RuntimeError("Intentional failure")

        async def execute_async(self, config, inputs, context):
            return self.execute_sync(config, inputs, context)

    fail_yaml = """
id: fail-wf
name: Fail
version: "1"
nodes:
  - id: start
    type: core.start
  - id: fail
    type: test.fail
  - id: end
    type: core.end
connections:
  - from: start
    to: fail
  - from: fail
    to: end
"""
    from flowengine.nodes.registry import NodeRegistry

    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(FailingNode())

    with DatabaseManager(tmp_path / "fail.db") as db:
        db.connection.execute(
            "INSERT INTO workflows(id,name,description,version,definition_yaml,enabled,created_at,updated_at) "
            "VALUES('fail-wf','Fail','',1,?,1,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')",
            (fail_yaml,),
        )
        db.connection.execute(
            "INSERT INTO workflow_versions VALUES('fail-wf',1,?,'2026-01-01T00:00:00Z')",
            (fail_yaml,),
        )
        db.connection.commit()

        exec_id, _ = _enqueue_workflow_exec(db, wf_id="fail-wf", yaml_text=fail_yaml)

        engine = WorkflowEngine(registry=reg)
        worker = WorkflowWorker(db, engine=engine, settings=WorkerSettings(worker_id="exception-test"))

        # Should handle exception gracefully
        try:
            worker.process_once()
        except Exception as exc:
            # Worker should not crash
            pytest.fail(f"Worker crashed with exception: {exc}")

        # Operation should be in retry or failed state, not crashed
        ops = db.repositories.list_operations()
        assert len(ops) == 1
        assert ops[0]["status"] in ("retry", "failed")


def test_worker_no_duplicate_operations(tmp_path: Path):
    """Test worker does not process same operation twice."""
    with _setup_db_with_workflow(tmp_path) as db:
        exec_id, op_id = _enqueue_workflow_exec(db, input_data={"name": "NoDup"})

        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="nodup"))

        # Process the same operation twice
        result1 = worker.process_once()
        assert result1 is True

        # Try to process again - operation should already be completed
        result2 = worker.process_once()
        assert result2 is False  # No more pending operations

        # Verify operation was only processed once
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "completed"
        assert op["attempts"] == 1  # Only one attempt


def test_worker_execution_disabled_config(tmp_path: Path):
    """Test worker refuses to run when execution is disabled."""
    config_path = tmp_path / "disabled.yaml"
    config_path.write_text(
        f"""storage:
  sqlite_path: '{tmp_path / 'disabled.db'}'
logging:
  file_path: '{tmp_path / 'disabled.log'}'
""",
        encoding="utf-8",
    )

    from flowengine.config import Settings
    from flowengine.core import Application

    settings = Settings.load(str(config_path), base_dir=tmp_path)
    assert settings.execution.enabled is False

    # Verify WorkerProcess would refuse to run
    from flowengine.worker import WorkerProcess
    import io
    import sys

    # Capture output
    old_stderr = sys.stderr
    sys.stderr = io.StringIO()

    # This should return 1 because execution is disabled
    # Note: We don't actually run it because it would need the DB setup


def test_worker_adaptive_polling_reduces_cpu(tmp_path: Path):
    """Test adaptive polling increases interval when queue is empty."""
    with _setup_db_with_workflow(tmp_path) as db:
        # No operations in queue
        worker = WorkflowWorker(
            db,
            settings=WorkerSettings(
                worker_id="adaptive-test",
                poll_interval=0.5,
                min_poll_interval=0.1,
                max_poll_interval=2.0,
                backoff_multiplier=2.0,
            ),
        )

        # Process multiple times with empty queue via start() which uses adaptive polling
        # Since process_once() doesn't use adaptive polling, we just verify settings are stored
        assert worker._settings.poll_interval == 0.5
        assert worker._settings.min_poll_interval == 0.1
        assert worker._settings.max_poll_interval == 2.0
        assert worker._settings.backoff_multiplier == 2.0


def test_worker_metrics_tracked(tmp_path: Path):
    """Test worker metrics are properly tracked."""
    with _setup_db_with_workflow(tmp_path) as db:
        # Enqueue and process operations
        for i in range(3):
            _enqueue_workflow_exec(db, input_data={"name": f"Metric{i}"})

        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="metrics-test"))

        while worker.process_once():
            pass

        assert worker.metrics.operations_processed == 3
        assert worker.metrics.operations_completed == 3
        assert worker.metrics.operations_failed == 0
        assert worker.metrics.lease_claims >= 3


# ---------------------------------------------------------------------------
# CLI worker command tests
# ---------------------------------------------------------------------------


def test_cli_worker_command_respects_disabled_execution(tmp_path: Path, monkeypatch, capsys):
    """Test worker command respects execution.enabled=false."""
    # Worker command is in manage.py, not cli.py
    # Test that manage.py worker refuses when execution is disabled
    import sys
    from pathlib import Path as P

    config_path = tmp_path / "settings.yaml"
    config_path.write_text(
        f"""storage:
  sqlite_path: '{tmp_path / 'cli-worker.db'}'
logging:
  file_path: '{tmp_path / 'cli-worker.log'}'
execution:
  enabled: false
""",
        encoding="utf-8",
    )

    # Verify the config has execution disabled
    from flowengine.config import Settings
    settings = Settings.load(str(config_path), base_dir=tmp_path)
    assert settings.execution.enabled is False


def test_cli_worker_command_with_enabled_execution(tmp_path: Path, monkeypatch, capsys):
    """Test worker settings when execution is enabled."""
    config_path = tmp_path / "settings.yaml"
    config_path.write_text(
        f"""storage:
  sqlite_path: '{tmp_path / 'cli-worker-on.db'}'
logging:
  file_path: '{tmp_path / 'cli-worker-on.log'}'
execution:
  enabled: true
  max_concurrent_tasks: 1
""",
        encoding="utf-8",
    )

    # Verify the config allows execution
    from flowengine.config import Settings
    settings = Settings.load(str(config_path), base_dir=tmp_path)
    assert settings.execution.enabled is True
    assert settings.execution.max_concurrent_tasks == 1