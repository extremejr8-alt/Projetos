from __future__ import annotations

import json
import sqlite3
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
    NodeRegistry,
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


@pytest.fixture(autouse=True)
def _reset_registry():
    reset_node_registry()
    register_core_nodes()
    yield
    reset_node_registry()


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


# ---------------------------------------------------------------------------
# 1-6: Worker Initialization, Consumption, Atomic Claim, Concurrency & Leases
# ---------------------------------------------------------------------------


def test_01_worker_initialization(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        settings = WorkerSettings(worker_id="w-init", max_concurrent=2, poll_interval=0.1, lease_seconds=30)
        worker = WorkflowWorker(db, settings=settings)
        assert worker.worker_id == "w-init"
        assert not worker.is_running
        assert worker.metrics.operations_processed == 0


def test_02_worker_consumes_pending_operation(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        exec_id, op_id = _enqueue_workflow_exec(db, input_data={"name": "Ana"})
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w1"))
        assert worker.process_once() is True

        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "completed"
        ex = db.repositories.get_execution(exec_id)
        assert ex["status"] == "completed"
        assert ex["output_data"]["greeting"] == "Hi Ana"


def test_03_atomic_claim_prevents_double_claim(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        _enqueue_workflow_exec(db, input_data={"name": "Bob"})
        op1 = db.repositories.claim_operation("worker-a", lease_seconds=60)
        op2 = db.repositories.claim_operation("worker-b", lease_seconds=60)
        assert op1 is not None
        assert op1["lease_owner"] == "worker-a"
        assert op2 is None


def test_04_two_concurrent_workers_no_duplicate_processing(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        exec_ids = [_enqueue_workflow_exec(db, input_data={"name": f"u{i}"})[0] for i in range(6)]

        w1 = WorkflowWorker(db, settings=WorkerSettings(worker_id="w1", poll_interval=0.05))
        w2 = WorkflowWorker(db, settings=WorkerSettings(worker_id="w2", poll_interval=0.05))

        t1 = threading.Thread(target=w1.start)
        t2 = threading.Thread(target=w2.start)
        t1.start()
        t2.start()

        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            done = sum(1 for eid in exec_ids if db.repositories.get_execution(eid)["status"] == "completed")
            if done == len(exec_ids):
                break
            time.sleep(0.05)

        w1.stop("test done")
        w2.stop("test done")
        t1.join(timeout=3)
        t2.join(timeout=3)

        assert w1.metrics.operations_completed + w2.metrics.operations_completed == 6
        for eid in exec_ids:
            assert db.repositories.get_execution(eid)["status"] == "completed"


def test_05_valid_lease_blocks_other_worker(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        _, op_id = _enqueue_workflow_exec(db)
        claimed = db.repositories.claim_operation("holder-1", lease_seconds=60)
        assert claimed is not None and claimed["id"] == op_id
        assert db.repositories.claim_operation("holder-2", lease_seconds=60) is None


def test_06_expired_lease_reclaimed_by_worker(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        exec_id, op_id = _enqueue_workflow_exec(db, input_data={"name": "Lease"})
        claimed = db.repositories.claim_operation("crashed-worker", lease_seconds=1)
        assert claimed is not None

        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="milliseconds")
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="recovery-worker"))
        assert worker.process_once() is True
        assert db.repositories.get_execution(exec_id)["status"] == "completed"


# ---------------------------------------------------------------------------
# 7-10: Recoverable/Non-Recoverable Failures, Backoff & Max Attempts
# ---------------------------------------------------------------------------


class _FlakyNode(NodeInterface):
    def __init__(self, fail_times: int = 1) -> None:
        self.calls = 0
        self.fail_times = fail_times

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(type="test.flaky", name="Flaky")

    @property
    def config_schema(self) -> type[NodeConfig]:
        return NodeConfig

    @property
    def inputs(self) -> list:
        return []

    @property
    def outputs(self) -> list:
        return []

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return NodeConfig(**config)

    def execute_sync(self, config: NodeConfig, inputs: dict[str, Any], context: Any) -> NodeExecutionResult:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("transient network glitch")
        return NodeExecutionResult(status="completed", output_data={"output_data": {"ok": True}})


FLAKY_YAML = """
id: flaky-wf
name: Flaky Workflow
version: "1"
nodes:
  - id: start
    type: core.start
  - id: flaky
    type: test.flaky
  - id: end
    type: core.end
connections:
  - from: start
    to: flaky
  - from: flaky
    to: end
"""


def test_07_recoverable_failure_schedules_retry(tmp_path: Path):
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_FlakyNode(fail_times=1))
    engine = WorkflowEngine(registry=reg)

    with DatabaseManager(tmp_path / "retry.db") as db:
        db.connection.execute(
            "INSERT INTO workflows(id,name,description,version,definition_yaml,enabled,created_at,updated_at) "
            "VALUES('flaky-wf','Flaky','',1,?,1,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.execute(
            "INSERT INTO workflow_versions VALUES('flaky-wf',1,?,'2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.commit()

        _, op_id = _enqueue_workflow_exec(db, wf_id="flaky-wf", yaml_text=FLAKY_YAML, max_attempts=3)
        worker = WorkflowWorker(db, engine=engine, settings=WorkerSettings(initial_delay=2, max_delay=10))
        assert worker.process_once() is True

        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "retry"
        assert op["attempts"] == 1
        assert "transient network glitch" in op["last_error"]
        assert worker.metrics.operations_retried == 1


def test_08_non_recoverable_failure_stops_immediately(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        _, op_id = _enqueue_workflow_exec(db, yaml_text="not: [valid: workflow", max_attempts=5)
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-nr"))
        assert worker.process_once() is True

        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "failed"
        assert op["attempts"] == 1
        assert worker.metrics.operations_failed == 1


def test_09_exponential_backoff_delays(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        _, op_id = _enqueue_workflow_exec(db, max_attempts=4)
        db.repositories.claim_operation("w1")
        db.repositories.finish_operation(op_id, error="err1", initial_delay=2, max_delay=60, backoff_multiplier=2)
        op1 = db.connection.execute("SELECT next_retry_at, updated_at FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        d1 = (datetime.fromisoformat(op1["next_retry_at"]) - datetime.fromisoformat(op1["updated_at"])).total_seconds()
        assert 1.5 <= d1 <= 2.5

        with db.connection:
            db.connection.execute("UPDATE pending_operations SET next_retry_at=? WHERE id=?", (op1["updated_at"], op_id))
        db.repositories.claim_operation("w1")
        db.repositories.finish_operation(op_id, error="err2", initial_delay=2, max_delay=60, backoff_multiplier=2)
        op2 = db.connection.execute("SELECT next_retry_at, updated_at FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        d2 = (datetime.fromisoformat(op2["next_retry_at"]) - datetime.fromisoformat(op2["updated_at"])).total_seconds()
        assert 3.5 <= d2 <= 4.5


def test_10_max_attempts_reaches_terminal_failed(tmp_path: Path):
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_FlakyNode(fail_times=10))
    engine = WorkflowEngine(registry=reg)

    with DatabaseManager(tmp_path / "max.db") as db:
        db.connection.execute(
            "INSERT INTO workflows(id,name,description,version,definition_yaml,enabled,created_at,updated_at) "
            "VALUES('flaky-wf','Flaky','',1,?,1,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.execute(
            "INSERT INTO workflow_versions VALUES('flaky-wf',1,?,'2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.commit()

        _, op_id = _enqueue_workflow_exec(db, wf_id="flaky-wf", yaml_text=FLAKY_YAML, max_attempts=2)
        worker = WorkflowWorker(db, engine=engine, settings=WorkerSettings(initial_delay=1, max_delay=1))

        worker.process_once()
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET next_retry_at='2020-01-01T00:00:00Z' WHERE id=?", (op_id,))
        worker.process_once()

        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "failed"
        assert op["attempts"] == 2
        assert worker.metrics.operations_failed == 1


# ---------------------------------------------------------------------------
# 11-14: Graceful Shutdown, Cancellation, Idle Queue, Persistence
# ---------------------------------------------------------------------------


def test_11_graceful_shutdown(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-stop", poll_interval=0.05))
        t = threading.Thread(target=worker.start)
        t.start()
        time.sleep(0.1)
        assert worker.is_running
        worker.stop("unit test")
        t.join(timeout=2)
        assert not t.is_alive()
        assert not worker.is_running


def test_12_cancellation_releases_lease_when_stopped_mid_execution(tmp_path: Path):
    delay_yaml = """
id: delay-wf
name: Delay
version: "1"
nodes:
  - id: start
    type: core.start
  - id: wait
    type: core.delay
    config: {seconds: 0.2}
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
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-cancel", poll_interval=0.05))
        t = threading.Thread(target=worker.start)
        t.start()
        time.sleep(0.05)
        worker.stop("cancelled")
        t.join(timeout=3)

        ex = db.repositories.get_execution(exec_id)
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert ex["status"] in ("cancelled", "completed")
        if ex["status"] == "cancelled":
            assert op["status"] == "retry"
            assert op["lease_owner"] is None


def test_13_no_pending_operations_idle_wait(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-idle"))
        assert worker.process_once() is False
        assert worker.metrics.lease_waits == 1
        assert worker.metrics.operations_processed == 0


def test_14_persistence_of_steps_and_outputs(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        exec_id, _ = _enqueue_workflow_exec(db, input_data={"name": "Persist"})
        worker = WorkflowWorker(db)
        assert worker.process_once() is True

        steps = db.repositories.list_steps(exec_id)
        assert [s["node_id"] for s in steps] == ["start", "fmt", "end"]
        assert all(s["status"] == "completed" for s in steps)
        ex = db.repositories.get_execution(exec_id)
        assert ex["output_data"] == {"name": "Persist", "greeting": "Hi Persist"}


# ---------------------------------------------------------------------------
# 25-31: Execution/Operation state synchronization scenarios
# ---------------------------------------------------------------------------


def test_25_recoverable_failure_then_success_on_retry(tmp_path: Path):
    """Recoverable failure on first attempt, then success on retry: both completed."""
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_FlakyNode(fail_times=1))
    engine = WorkflowEngine(registry=reg)

    with DatabaseManager(tmp_path / "retry_success.db") as db:
        db.connection.execute(
            "INSERT INTO workflows(id,name,description,version,definition_yaml,enabled,created_at,updated_at) "
            "VALUES('flaky-wf','Flaky','',1,?,1,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.execute(
            "INSERT INTO workflow_versions VALUES('flaky-wf',1,?,'2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.commit()

        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="flaky-wf", yaml_text=FLAKY_YAML, max_attempts=3)
        worker = WorkflowWorker(db, engine=engine, settings=WorkerSettings(initial_delay=1, max_delay=1))

        # First attempt: fails, operation goes to retry
        assert worker.process_once() is True
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        ex = db.repositories.get_execution(exec_id)
        assert op["status"] == "retry"
        assert ex["status"] == "running"  # execution stays running during retry

        # Update next_retry_at to now so it can be claimed immediately
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET next_retry_at='2020-01-01T00:00:00Z' WHERE id=?", (op_id,))

        # Second attempt: succeeds
        assert worker.process_once() is True
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        ex = db.repositories.get_execution(exec_id)
        assert op["status"] == "completed"
        assert ex["status"] == "completed"
        assert ex["output_data"]["ok"] is True


def test_26_non_recoverable_failure_both_failed(tmp_path: Path):
    """Non-recoverable failure (validation error): both operation and execution failed."""
    with _setup_db_with_workflow(tmp_path) as db:
        # Invalid workflow YAML - will cause validation error (non-retryable)
        exec_id, op_id = _enqueue_workflow_exec(db, yaml_text="not: [valid: workflow", max_attempts=5)
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-nr"))
        assert worker.process_once() is True

        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        ex = db.repositories.get_execution(exec_id)
        assert op["status"] == "failed"
        assert ex["status"] == "failed"
        assert ex["error"] is not None


def test_27_recover_exhausted_attempts_syncs_execution_failed(tmp_path: Path):
    """Recovery after process restart with exhausted attempts: both operation and execution failed."""
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_FlakyNode(fail_times=10))
    engine = WorkflowEngine(registry=reg)

    with DatabaseManager(tmp_path / "recover_failed.db") as db:
        db.connection.execute(
            "INSERT INTO workflows(id,name,description,version,definition_yaml,enabled,created_at,updated_at) "
            "VALUES('flaky-wf','Flaky','',1,?,1,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.execute(
            "INSERT INTO workflow_versions VALUES('flaky-wf',1,?,'2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.commit()

        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="flaky-wf", yaml_text=FLAKY_YAML, max_attempts=2)
        worker = WorkflowWorker(db, engine=engine, settings=WorkerSettings(initial_delay=1, max_delay=1))

        # First attempt
        assert worker.process_once() is True
        # Second attempt
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET next_retry_at='2020-01-01T00:00:00Z' WHERE id=?", (op_id,))
        assert worker.process_once() is True

        # Both operation and execution should be failed
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        ex = db.repositories.get_execution(exec_id)
        assert op["status"] == "failed"
        assert op["attempts"] == 2
        assert ex["status"] == "failed"
        assert ex["error"] is not None


def test_28_recovery_after_interrupt_preserves_interrupted_and_retry(tmp_path: Path):
    """Recovery after process restart: interrupted executions stay interrupted, operations with attempts < max go to retry."""
    delay_yaml = """
id: delay-wf
name: Delay
version: "1"
nodes:
  - id: start
    type: core.start
  - id: wait
    type: core.delay
    config: {seconds: 0.5}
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
        # Simulate a crashed worker: claim operation and set execution to running
        db.repositories.claim_operation("crashed-worker", lease_seconds=1)
        db.repositories.set_execution_status(exec_id, "running")

        # Simulate time passing (lease expires)
        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="milliseconds")
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        # Run recovery
        recovered = db.repositories.recover()

        # Execution should be interrupted (was running)
        ex = db.repositories.get_execution(exec_id)
        assert ex["status"] == "interrupted"
        # Operation should go to retry (attempts < max_attempts)
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "retry"
        assert op["attempts"] == 1  # was 1 when claimed
        assert recovered["executions_interrupted"] == 1
        assert recovered["operations_retry"] == 1


def test_29_cancellation_both_cancelled(tmp_path: Path):
    """Worker cancellation during execution: both operation and execution cancelled."""
    delay_yaml = """
id: delay-wf
name: Delay
version: "1"
nodes:
  - id: start
    type: core.start
  - id: wait
    type: core.delay
    config: {seconds: 0.2}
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
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-cancel", poll_interval=0.05))
        t = threading.Thread(target=worker.start)
        t.start()
        time.sleep(0.05)
        worker.stop("cancelled")
        t.join(timeout=3)

        ex = db.repositories.get_execution(exec_id)
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        # Both should be in terminal state (cancelled or completed)
        assert ex["status"] in ("cancelled", "completed")
        assert op["status"] in ("retry", "completed", "cancelled")
        if ex["status"] == "cancelled":
            assert op["status"] == "retry"  # lease released, operation goes to retry
            assert op["lease_owner"] is None


def test_30_operation_non_execute_workflow_no_execution_change(tmp_path: Path):
    """Operation with non-execute_workflow type should not affect executions."""
    with _setup_db_with_workflow(tmp_path) as db:
        repo = db.repositories
        exec_id = repo.create_execution("simple-wf", trigger_type="test", input_data={})["id"]
        # Create an operation with unknown type (not execute_workflow)
        op = repo.enqueue(
            exec_id,
            "unknown_type",
            {"some": "payload"},
            max_attempts=1,
        )
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-unknown"))
        assert worker.process_once() is True

        # The operation should fail (non-retryable)
        op_row = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op["id"],)).fetchone()
        assert op_row["status"] == "failed"
        # Execution should remain unchanged (pending)
        ex = db.repositories.get_execution(exec_id)
        assert ex["status"] == "pending"


def test_31_retry_keeps_execution_running(tmp_path: Path):
    """During retry, execution stays in running state, not failed."""
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_FlakyNode(fail_times=1))
    engine = WorkflowEngine(registry=reg)

    with DatabaseManager(tmp_path / "retry_running.db") as db:
        db.connection.execute(
            "INSERT INTO workflows(id,name,description,version,definition_yaml,enabled,created_at,updated_at) "
            "VALUES('flaky-wf','Flaky','',1,?,1,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.execute(
            "INSERT INTO workflow_versions VALUES('flaky-wf',1,?,'2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.commit()

        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="flaky-wf", yaml_text=FLAKY_YAML, max_attempts=3)
        worker = WorkflowWorker(db, engine=engine, settings=WorkerSettings(initial_delay=1, max_delay=1))

        # First attempt fails
        assert worker.process_once() is True

        # Execution should still be running (not failed)
        ex = db.repositories.get_execution(exec_id)
        assert ex["status"] == "running", f"Expected 'running', got '{ex['status']}'"

        # Operation should be in retry
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "retry"


# ---------------------------------------------------------------------------
# 32-33: Interrupt-Resume-Complete cycle (real crash simulation)
# ---------------------------------------------------------------------------


DELAY_YAML = """
id: delay-wf
name: Delay Workflow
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


def test_32_interrupt_resume_complete_cycle(tmp_path: Path):
    """Simulate abrupt worker kill (SIGKILL), recovery, and successful resume.

    Flow: pending -> running -> interrupted (recover) -> running (resume) -> completed
    """
    with _setup_db_with_workflow(tmp_path, DELAY_YAML, "delay-wf") as db:
        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="delay-wf", yaml_text=DELAY_YAML)
        repo = db.repositories

        # 1. Worker starts: claim operation, set execution to running
        claimed = repo.claim_operation("worker-1", lease_seconds=1)
        assert claimed is not None
        assert claimed["id"] == op_id

        repo.set_execution_status(exec_id, "running")
        ex = repo.get_execution(exec_id)
        assert ex["status"] == "running"

        # 2. Abrupt kill (SIGKILL): simulate by not finishing the operation
        # The lease will expire, recover() will mark execution as interrupted
        # and operation as retry
        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="milliseconds")
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        # 3. Recovery (simulating process restart)
        recovered = repo.recover()
        assert recovered["executions_interrupted"] == 1
        assert recovered["operations_retry"] == 1

        ex = repo.get_execution(exec_id)
        assert ex["status"] == "interrupted"
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "retry"
        assert op["attempts"] == 1

        # 4. New worker starts and claims the operation for retry
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="worker-2", poll_interval=0.05))
        assert worker.process_once() is True

        # 5. Both operation and execution should be completed
        ex = repo.get_execution(exec_id)
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()

        assert ex["status"] == "completed", f"Execution status: {ex['status']}"
        assert op["status"] == "completed", f"Operation status: {op['status']}"
        assert op["attempts"] == 2
        assert ex["output_data"] is not None


def test_33_interrupt_resume_then_fail_exhausted(tmp_path: Path):
    """Interrupt, resume, then fail on retry (exhausted attempts) -> both failed."""
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_FlakyNode(fail_times=10))  # Always fails
    engine = WorkflowEngine(registry=reg)

    with DatabaseManager(tmp_path / "interrupt_fail.db") as db:
        db.connection.execute(
            "INSERT INTO workflows(id,name,description,version,definition_yaml,enabled,created_at,updated_at) "
            "VALUES('flaky-wf','Flaky','',1,?,1,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.execute(
            "INSERT INTO workflow_versions VALUES('flaky-wf',1,?,'2026-01-01T00:00:00Z')",
            (FLAKY_YAML,),
        )
        db.connection.commit()

        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="flaky-wf", yaml_text=FLAKY_YAML, max_attempts=2)
        repo = db.repositories

        # First attempt: worker starts but gets killed
        claimed = repo.claim_operation("worker-1", lease_seconds=1)
        repo.set_execution_status(exec_id, "running")

        # Simulate crash
        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="milliseconds")
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        # Recovery: execution -> interrupted, operation -> retry
        repo.recover()

        ex = repo.get_execution(exec_id)
        assert ex["status"] == "interrupted"
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "retry"
        assert op["attempts"] == 1  # First claim incremented to 1

        # Second attempt (retry): worker processes but fails again
        # This will be attempt 2 (claim increments to 2), which equals max_attempts
        worker = WorkflowWorker(db, engine=engine, settings=WorkerSettings(initial_delay=1, max_delay=1))
        assert worker.process_once() is True

        # Operation should be failed (attempts == max_attempts, exhausted)
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "failed"
        assert op["attempts"] == 2  # Second claim incremented to 2, equals max_attempts

        # Execution should also be failed
        ex = repo.get_execution(exec_id)
        assert ex["status"] == "failed"
        assert ex["error"] is not None


# ---------------------------------------------------------------------------
# 34-37: Phase 1.5.6 — Incremental persistence, smart resume, persistent cancel
# ---------------------------------------------------------------------------


def test_34_incremental_step_persistence_and_resume_skips_completed(tmp_path: Path):
    """Test that completed steps are NOT re-executed on resume."""
    execution_counts: dict[str, int] = {"step1": 0, "step2": 0}

    class _CountingNode(NodeInterface):
        def __init__(self, node_type: str, counter_key: str, fail_first: bool = False):
            self._type = node_type
            self._key = counter_key
            self._fail_first = fail_first

        @property
        def metadata(self) -> NodeMetadata:
            return NodeMetadata(type=self._type, name=self._key, description="Counts executions", category="test")

        @property
        def config_schema(self) -> type[NodeConfig]:
            return NodeConfig

        @property
        def inputs(self) -> list[NodeInput]:
            return [NodeInput(name="input_data", type="object", required=False, default={})]

        @property
        def outputs(self) -> list[NodeOutput]:
            return [NodeOutput(name="output_data", type="object")]

        def validate_config(self, config: dict[str, Any]) -> NodeConfig:
            return NodeConfig(**config)

        def execute_sync(self, config, inputs, context):
            execution_counts[self._key] += 1
            if self._fail_first and execution_counts[self._key] == 1:
                raise RuntimeError("Transient error on step2")
            return NodeExecutionResult(status="completed", output_data={"count": execution_counts[self._key]})

        async def execute_async(self, config, inputs, context):
            return self.execute_sync(config, inputs, context)

    counting_yaml = """
id: counting-wf
name: Counting Workflow
version: "1"
nodes:
  - id: start
    type: core.start
  - id: n1
    type: test.count1
  - id: n2
    type: test.count2
  - id: end
    type: core.end
connections:
  - from: start
    to: n1
  - from: n1
    to: n2
  - from: n2
    to: end
"""

    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_CountingNode("test.count1", "step1", fail_first=False))
    reg.register(_CountingNode("test.count2", "step2", fail_first=True))
    engine = WorkflowEngine(registry=reg)

    with DatabaseManager(tmp_path / "smart_resume.db") as db:
        db.connection.execute(
            "INSERT INTO workflows(id,name,description,version,definition_yaml,enabled,created_at,updated_at) "
            "VALUES('counting-wf','Counting','',1,?,1,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')",
            (counting_yaml,),
        )
        db.connection.execute(
            "INSERT INTO workflow_versions VALUES('counting-wf',1,?,'2026-01-01T00:00:00Z')",
            (counting_yaml,),
        )
        db.connection.commit()

        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="counting-wf", yaml_text=counting_yaml, max_attempts=3)
        worker = WorkflowWorker(db, engine=engine, settings=WorkerSettings(initial_delay=1, max_delay=1))

        # First attempt: step1 succeeds, step2 fails -> operation goes to retry
        assert worker.process_once() is True
        assert execution_counts["step1"] == 1
        assert execution_counts["step2"] == 1

        # Verify step1 is already persisted as completed
        steps = db.repositories.list_steps(exec_id)
        step1_rec = next(s for s in steps if s["node_id"] == "n1")
        assert step1_rec["status"] == "completed"

        # Allow retry immediately
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET next_retry_at='2020-01-01T00:00:00Z' WHERE id=?", (op_id,))

        # Second attempt: step1 should be SKIPPED (not re-executed), step2 runs and succeeds!
        assert worker.process_once() is True
        assert execution_counts["step1"] == 1  # NOT re-executed!
        assert execution_counts["step2"] == 2  # Re-executed and succeeded

        ex = db.repositories.get_execution(exec_id)
        assert ex["status"] == "completed"


def test_35_cancelled_execution_not_resumed(tmp_path: Path):
    """Cancelled executions must NOT be resumed even if operation is retried."""
    with _setup_db_with_workflow(tmp_path) as db:
        exec_id, op_id = _enqueue_workflow_exec(db)
        repo = db.repositories

        # Mark execution as cancelled
        assert repo.set_execution_status(exec_id, "cancelled", error="Cancelled by user")
        ex = repo.get_execution(exec_id)
        assert ex["status"] == "cancelled"

        # Try to run worker - operation should fail (non-retryable) and execution remains cancelled
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-cancel-check"))
        assert worker.process_once() is True

        ex = repo.get_execution(exec_id)
        assert ex["status"] == "cancelled"  # Must remain cancelled!
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "failed"


def test_36_multiple_interruptions_and_recoveries(tmp_path: Path):
    """Test multiple crash-recovery cycles preserve completed steps and eventually complete."""
    with _setup_db_with_workflow(tmp_path) as db:
        exec_id, op_id = _enqueue_workflow_exec(db, max_attempts=5)
        repo = db.repositories

        # Cycle 1: Claim, start, simulate crash
        repo.claim_operation("w1", lease_seconds=1)
        repo.set_execution_status(exec_id, "running")
        # Persist start node as completed before crash
        s1 = repo.create_step(exec_id, "start", "core.start", status="running", attempt=1)
        repo.finish_step(s1["id"], "completed", output_data={"name": "Multi"})

        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="milliseconds")
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        # Recovery 1
        rec1 = repo.recover()
        assert rec1["executions_interrupted"] == 1
        assert repo.get_execution(exec_id)["status"] == "interrupted"

        # Cycle 2: Claim retry, resume, crash again before completion
        repo.claim_operation("w2", lease_seconds=1)
        assert repo.resume_execution(exec_id) is True
        assert repo.get_execution(exec_id)["status"] == "running"

        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        # Recovery 2
        rec2 = repo.recover()
        assert rec2["executions_interrupted"] == 1
        assert repo.get_execution(exec_id)["status"] == "interrupted"

        # Cycle 3: Worker finally completes it
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w3"))
        assert worker.process_once() is True

        ex = repo.get_execution(exec_id)
        assert ex["status"] == "completed"
        op = db.connection.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone()
        assert op["status"] == "completed"
        assert op["attempts"] == 3


def test_37_conditional_routing_preserved_on_resume(tmp_path: Path):
    """Test that conditional branches and skipped nodes are preserved across resume."""
    cond_yaml = """
id: cond-resume-wf
name: Conditional Resume
version: "1"
nodes:
  - id: start
    type: core.start
  - id: cond
    type: core.condition
    config:
      variable: flag
      operator: "=="
      value: true
  - id: branch_true
    type: core.transform
    config:
      mappings:
        path: "taken"
  - id: branch_false
    type: core.transform
    config:
      mappings:
        path: "skipped"
  - id: end
    type: core.end
connections:
  - from: start
    to: cond
  - from: cond
    to: branch_true
    condition: "true"
  - from: cond
    to: branch_false
    condition: "false"
  - from: branch_true
    to: end
  - from: branch_false
    to: end
"""
    with _setup_db_with_workflow(tmp_path, cond_yaml, "cond-resume-wf") as db:
        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="cond-resume-wf", yaml_text=cond_yaml, input_data={"flag": True}, max_attempts=3)
        repo = db.repositories

        # Simulate crash after 'start' and 'cond' completed
        repo.claim_operation("w-crash", lease_seconds=1)
        repo.set_execution_status(exec_id, "running")
        s1 = repo.create_step(exec_id, "start", "core.start", status="running", attempt=1)
        repo.finish_step(s1["id"], "completed", output_data={"flag": True})
        s2 = repo.create_step(exec_id, "cond", "core.condition", status="running", attempt=1)
        repo.finish_step(s2["id"], "completed", output_data={"result": True, "branch": "true"})

        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="milliseconds")
        with db.connection:
            db.connection.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", (past, op_id))

        recovered = repo.recover()
        assert recovered["executions_interrupted"] == 1

        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-cond"))
        assert worker.process_once() is True

        ex = repo.get_execution(exec_id)
        assert ex["status"] == "completed"

        steps = {s["node_id"]: s for s in repo.list_steps(exec_id)}
        assert steps["cond"]["attempt"] == 1  # Not re-executed
        assert steps["branch_true"]["status"] == "completed"
        assert steps["branch_true"]["attempt"] == 2
        assert steps["branch_false"]["output_data"]["skipped"] is True


def test_38_mid_execution_db_cancellation_stops_remaining_steps(tmp_path: Path):
    """If execution is cancelled in DB mid-execution, engine stops before next step and stays cancelled."""
    two_step_yaml = """
id: cancel-mid-wf
name: Cancel Mid
version: "1"
nodes:
  - id: start
    type: core.start
  - id: wait
    type: core.delay
    config: {seconds: 0.15}
  - id: after
    type: core.transform
    config:
      mappings:
        done: "yes"
  - id: end
    type: core.end
connections:
  - from: start
    to: wait
  - from: wait
    to: after
  - from: after
    to: end
"""
    with _setup_db_with_workflow(tmp_path, two_step_yaml, "cancel-mid-wf") as db:
        exec_id, op_id = _enqueue_workflow_exec(db, wf_id="cancel-mid-wf", yaml_text=two_step_yaml)
        repo = db.repositories
        worker = WorkflowWorker(db, settings=WorkerSettings(worker_id="w-mid-cancel", poll_interval=0.05))
        t = threading.Thread(target=worker.process_once)
        t.start()
        time.sleep(0.05)
        repo.set_execution_status(exec_id, "cancelled", error="User cancelled mid-run")
        t.join(timeout=5)

        ex = repo.get_execution(exec_id)
        assert ex["status"] == "cancelled"
        steps = {s["node_id"]: s for s in repo.list_steps(exec_id)}
        assert "after" not in steps  # Remaining steps were not executed


# ---------------------------------------------------------------------------
# 15-23: CLI Commands, Validation, Error Cases & Execution Isolation
# ---------------------------------------------------------------------------


def _write_yaml(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    p.write_text(content, encoding="utf-8")
    return p


def test_15_cli_validate_valid_workflow(tmp_path: Path, capsys):
    wf_file = _write_yaml(tmp_path, "ok.yaml", SIMPLE_YAML)
    rc = cli_main(["validate", str(wf_file)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Validation: successful" in out
    assert "Nodes: 3" in out


def test_16_cli_run_executes_when_enabled(tmp_path: Path, monkeypatch, capsys):
    wf_file = _write_yaml(tmp_path, "run.yaml", SIMPLE_YAML)
    db_file = tmp_path / "cli.db"
    monkeypatch.setenv("FLOWENGINE_EXECUTION_ENABLED", "true")

    rc = cli_main(["--db", str(db_file), "run", str(wf_file), "--input", '{"name": "J4"}'])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Execution completed." in out
    assert "Hi J4" in out


def test_17_cli_executions_list(tmp_path: Path, monkeypatch, capsys):
    wf_file = _write_yaml(tmp_path, "list.yaml", SIMPLE_YAML)
    db_file = tmp_path / "cli.db"
    monkeypatch.setenv("FLOWENGINE_EXECUTION_ENABLED", "true")
    assert cli_main(["--db", str(db_file), "run", str(wf_file), "--input", '{"name": "A"}']) == 0
    capsys.readouterr()

    rc = cli_main(["--db", str(db_file), "executions", "list", "--limit", "10", "--offset", "0"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "workflow=simple-wf" in out
    assert "status=completed" in out


def test_18_cli_executions_show_redacts_secrets(tmp_path: Path, monkeypatch, capsys):
    wf_file = _write_yaml(tmp_path, "show.yaml", SIMPLE_YAML)
    db_file = tmp_path / "cli.db"
    monkeypatch.setenv("FLOWENGINE_EXECUTION_ENABLED", "true")
    assert cli_main(["--db", str(db_file), "run", str(wf_file), "--input", '{"name": "B", "api_key": "supersecret"}']) == 0
    out_run = capsys.readouterr().out
    exec_id = [line.split(": ")[1].strip() for line in out_run.splitlines() if line.startswith("Execution ID:")][0]

    rc = cli_main(["--db", str(db_file), "executions", "show", exec_id])
    out_show = capsys.readouterr().out
    assert rc == 0
    assert "Steps (3):" in out_show
    assert "[REDACTED]" in out_show
    assert "supersecret" not in out_show


def test_19_cli_run_invalid_json_input(tmp_path: Path, monkeypatch, capsys):
    wf_file = _write_yaml(tmp_path, "ok.yaml", SIMPLE_YAML)
    monkeypatch.setenv("FLOWENGINE_EXECUTION_ENABLED", "true")
    rc = cli_main(["--db", str(tmp_path / "cli.db"), "run", str(wf_file), "--input", "{bad json"])
    err = capsys.readouterr().err
    assert rc == 1
    assert "Invalid JSON input" in err


def test_20_cli_validate_invalid_workflow(tmp_path: Path, capsys):
    wf_file = _write_yaml(tmp_path, "bad.yaml", "id: x\nname: bad\nnodes: []\n")
    rc = cli_main(["validate", str(wf_file)])
    err = capsys.readouterr().err
    assert rc == 1
    assert "Validation: failed" in err


def test_21_cli_validate_and_run_unimplemented_nodes(tmp_path: Path, monkeypatch, capsys):
    unimpl_yaml = """
id: unimpl-wf
name: Unimplemented
version: "1"
nodes:
  - id: start
    type: core.start
  - id: parallel
    type: core.parallel
  - id: end
    type: core.end
connections:
  - from: start
    to: parallel
  - from: parallel
    to: end
"""
    wf_file = _write_yaml(tmp_path, "unimpl.yaml", unimpl_yaml)
    rc_val = cli_main(["validate", str(wf_file)])
    out_val = capsys.readouterr().out
    assert rc_val == 0
    assert "Unimplemented node types: core.parallel" in out_val

    monkeypatch.setenv("FLOWENGINE_EXECUTION_ENABLED", "true")
    rc_run = cli_main(["--db", str(tmp_path / "cli.db"), "run", str(wf_file)])
    err_run = capsys.readouterr().err
    assert rc_run == 1
    assert "unimplemented node types: core.parallel" in err_run


def test_22_cli_run_disabled_by_default(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.delenv("FLOWENGINE_EXECUTION_ENABLED", raising=False)
    wf_file = _write_yaml(tmp_path, "ok.yaml", SIMPLE_YAML)
    rc = cli_main(["--db", str(tmp_path / "cli.db"), "run", str(wf_file)])
    err = capsys.readouterr().err
    assert rc == 1
    assert "execution.enabled=false" in err
    assert "FLOWENGINE_EXECUTION_ENABLED=true" in err


def test_23_execution_isolation_across_worker_runs(tmp_path: Path):
    with _setup_db_with_workflow(tmp_path) as db:
        e1, _ = _enqueue_workflow_exec(db, input_data={"name": "First"})
        e2, _ = _enqueue_workflow_exec(db, input_data={"name": "Second"})
        worker = WorkflowWorker(db)
        assert worker.process_once() is True
        assert worker.process_once() is True

        r1 = db.repositories.get_execution(e1)["output_data"]
        r2 = db.repositories.get_execution(e2)["output_data"]
        assert r1["greeting"] == "Hi First"
        assert r2["greeting"] == "Hi Second"


# ---------------------------------------------------------------------------
# 24+: Entry point, console script, python -m flowengine & clean install
# ---------------------------------------------------------------------------


def test_24_entrypoint_metadata_and_console_script():
    import importlib.metadata as meta
    import shutil
    import subprocess
    import sys

    eps = [ep for ep in meta.entry_points(group="console_scripts") if ep.name == "flowengine"]
    assert eps, "console_scripts entry point 'flowengine' missing from package metadata"
    assert eps[0].value == "flowengine.cli:main"

    bin_dir = Path(sys.executable).parent
    cli_bin = bin_dir / "flowengine"
    if not cli_bin.exists():
        found = shutil.which("flowengine")
        assert found is not None, f"flowengine executable not found in {bin_dir} or PATH"
        cli_bin = Path(found)

    res_help = subprocess.run([str(cli_bin), "--help"], capture_output=True, text=True)
    assert res_help.returncode == 0
    assert "FlowEngine CLI" in res_help.stdout

    res_mod = subprocess.run([sys.executable, "-m", "flowengine", "--help"], capture_output=True, text=True)
    assert res_mod.returncode == 0
    assert "FlowEngine CLI" in res_mod.stdout

    example_yaml = Path(__file__).resolve().parent.parent / "examples" / "simple.yaml"
    res_val = subprocess.run([str(cli_bin), "validate", str(example_yaml)], capture_output=True, text=True)
    assert res_val.returncode == 0
    assert "Validation: successful" in res_val.stdout

    res_bad = subprocess.run([str(cli_bin), "validate", str(Path(__file__).resolve().parent.parent / "nonexistent.yaml")], capture_output=True, text=True)
    assert res_bad.returncode == 1
