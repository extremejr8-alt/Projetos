from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from flowengine.api import create_app
from flowengine.config import Settings
from flowengine.core import Application, LifecycleState
from flowengine.events.dispatcher import EventDispatcher
from flowengine.events.models import NormalizedEvent
from flowengine.events.repositories import EventRepositories
from flowengine.integrations.credentials import CredentialRef
from flowengine.runtime import WorkflowEngine
from flowengine.worker import WorkerSettings, WorkflowWorker

WAHA_SECRET = "test-waha-secret-1942"

SIMPLE_WORKFLOW_YAML = """
id: wf-alpha
name: Alpha Workflow
version: "1.0"
nodes:
  - id: start
    type: core.start
  - id: end
    type: core.end
connections:
  - from: start
    to: end
"""

SECOND_WORKFLOW_YAML = """
id: wf-beta
name: Beta Workflow
version: "1.0"
nodes:
  - id: start
    type: core.start
  - id: end
    type: core.end
connections:
  - from: start
    to: end
"""


@pytest.fixture(autouse=True)
def _credential_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLOWENGINE_CREDENTIALS_MASTER_KEY", "test-master-key-for-waha-event-dispatch-32bytes!")
    monkeypatch.setenv("FLOWENGINE_CREDENTIALS_TEST_MODE", "1")


def _sign_waha(body: bytes, secret: str = WAHA_SECRET) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha512).hexdigest()


def _write_config(
    tmp_path: Path,
    *,
    execution_enabled: bool = True,
    waha_enabled: bool = True,
    associations: dict[str, list[str]] | None = None,
) -> Path:
    cfg = {
        "project": {"name": "FlowEngineTest", "version": "0.1.0"},
        "api": {"host": "127.0.0.1", "port": 8000},
        "storage": {"sqlite_path": str(tmp_path / "test.db"), "wal_enabled": True},
        "logging": {"file_path": str(tmp_path / "logs" / "flowengine.log"), "level": "WARNING"},
        "execution": {
            "enabled": execution_enabled,
            "recovery_enabled": True,
            "retry": {"max_attempts": 3, "initial_delay_seconds": 1, "max_delay_seconds": 10},
        },
        "plugins": {"enabled": False},
        "events": {
            "waha": {
                "enabled": waha_enabled,
                "associations": associations or {},
            }
        },
    }
    cfg_path = tmp_path / "settings.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return cfg_path


def _store_waha_secret(app: Application, secret: str = WAHA_SECRET) -> None:
    assert app.credential_provider is not None
    app.credential_provider.create(
        CredentialRef(namespace="waha", name="webhook"),
        "api_key",
        {"secret": secret},
    )


def _create_workflow(app: Application, wf_id: str, yaml_text: str, *, enabled: bool = True) -> None:
    assert app.database is not None and app.database.repositories is not None
    app.database.repositories.create_workflow(
        name=wf_id,
        definition_yaml=yaml_text,
        workflow_id=wf_id,
        enabled=enabled,
    )


def _seed_workflows(
    base_dir: Path,
    cfg_path: Path,
    workflows: list[tuple[str, str, bool]],
    *,
    validate: bool = True,
) -> None:
    from flowengine.storage import DatabaseManager

    settings = Settings.load(cfg_path, base_dir=base_dir)
    db = DatabaseManager(
        settings.database_path,
        wal_enabled=settings.storage.wal_enabled,
        timeout_seconds=settings.storage.timeout_seconds,
    )
    db.initialize()
    try:
        assert db.repositories is not None
        for wf_id, yaml_text, enabled in workflows:
            db.repositories.create_workflow(
                name=wf_id,
                definition_yaml=yaml_text,
                workflow_id=wf_id,
                enabled=enabled,
                validate=validate,
            )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 1. YAML Config & Startup Validation
# ---------------------------------------------------------------------------


def test_waha_associations_valid_yaml(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        associations={"message.received": ["wf-alpha", "wf-beta"]},
    )
    settings = Settings.load(cfg_path, base_dir=tmp_path)
    assert settings.events.waha.enabled is True
    assert settings.events.waha.associations == {"message.received": ["wf-alpha", "wf-beta"]}


@pytest.mark.parametrize(
    "bad_associations",
    [
        {"*": ["wf-alpha"]},
        {"message.*": ["wf-alpha"]},
        {"all": ["wf-alpha"]},
        {"default": ["wf-alpha"]},
        {"": ["wf-alpha"]},
        {"message.received": ["*"]},
        {"message.received": [""]},
        {"message.received": ["wf-alpha", "wf-alpha"]},
    ],
)
def test_waha_associations_rejects_implicit_catchall_and_invalid(tmp_path: Path, bad_associations):
    cfg_path = _write_config(tmp_path, associations=bad_associations)
    with pytest.raises(ValueError):
        Settings.load(cfg_path, base_dir=tmp_path)


def test_waha_associations_require_restart_for_yaml_changes(tmp_path: Path):
    cfg_path = _write_config(tmp_path, associations={"message.received": ["wf-alpha"]})
    _seed_workflows(
        tmp_path,
        cfg_path,
        [("wf-alpha", SIMPLE_WORKFLOW_YAML, True), ("wf-beta", SIMPLE_WORKFLOW_YAML, True)],
    )
    app = Application(cfg_path, base_dir=tmp_path)
    app.start()
    try:
        # Mutate YAML on disk while running: active dispatcher must NOT reload dynamically
        _write_config(tmp_path, associations={"message.received": ["wf-alpha", "wf-beta"]})
        assert app.settings is not None
        assert app.settings.events.waha.associations == {"message.received": ["wf-alpha"]}
    finally:
        app.stop()

    # Restart picks up updated YAML
    app2 = Application(cfg_path, base_dir=tmp_path)
    app2.start()
    try:
        assert app2.settings is not None
        assert app2.settings.events.waha.associations == {"message.received": ["wf-alpha", "wf-beta"]}
    finally:
        app2.stop()


# ---------------------------------------------------------------------------
# 2. EventDispatcher Singleton, Sync/Async Handlers & Failure Isolation
# ---------------------------------------------------------------------------


def test_application_single_dispatcher_lifecycle(tmp_path: Path):
    cfg_path = _write_config(tmp_path)
    app = Application(cfg_path, base_dir=tmp_path)
    assert app.event_dispatcher is None
    app.start()
    d1 = app.event_dispatcher
    assert isinstance(d1, EventDispatcher)
    app.start()  # idempotent
    assert app.event_dispatcher is d1
    app.stop()
    assert app.event_dispatcher is None


@pytest.mark.asyncio
async def test_application_astop_clears_dispatcher(tmp_path: Path):
    cfg_path = _write_config(tmp_path)
    app = Application(cfg_path, base_dir=tmp_path)
    app.start()
    assert app.event_dispatcher is not None
    await app.astop()
    assert app.event_dispatcher is None
    assert app.state is LifecycleState.STOPPED


def test_dispatcher_supports_sync_and_async_with_failure_isolation():
    dispatcher = EventDispatcher()
    calls: list[str] = []

    def bad_sync(ev: NormalizedEvent) -> None:
        calls.append("bad_sync")
        raise RuntimeError("boom sync")

    async def good_async(ev: NormalizedEvent) -> None:
        await asyncio.sleep(0.005)
        calls.append(f"async:{ev.event_id}")

    async def bad_async(ev: NormalizedEvent) -> None:
        await asyncio.sleep(0.001)
        calls.append("bad_async")
        raise RuntimeError("boom async")

    def good_sync(ev: NormalizedEvent) -> None:
        calls.append(f"sync:{ev.event_id}")

    dispatcher.register("message.received", "waha", bad_sync)
    dispatcher.register("message.received", "waha", good_async)
    dispatcher.register("message.received", "waha", bad_async)
    dispatcher.register("message.received", "waha", good_sync)

    ev = NormalizedEvent(
        event_id="evt-1",
        source="waha",
        event_type="message.received",
        received_at="2026-12-24T00:00:00.000Z",
        payload={"text": "hi"},
    )
    res = dispatcher.dispatch(ev)
    assert res["delivered"] == 2
    assert res["failed"] == 2
    assert calls == ["bad_sync", "async:evt-1", "bad_async", "sync:evt-1"]

    # Wrong source must not trigger (waha, message.received) pair handler
    other = NormalizedEvent(
        event_id="evt-2",
        source="other",
        event_type="message.received",
        received_at="2026-12-24T00:00:00.000Z",
        payload={},
    )
    res_other = dispatcher.dispatch(other)
    assert res_other["delivered"] == 0
    assert res_other["failed"] == 0


# ---------------------------------------------------------------------------
# 3. HTTP Webhook Isolation + End-to-End Durable Async Workflow Execution
# ---------------------------------------------------------------------------


def test_waha_webhook_enqueues_only_and_worker_executes_multiple_workflows(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=True,
        associations={"message.received": ["wf-alpha", "wf-beta"]},
    )
    _seed_workflows(
        tmp_path,
        cfg_path,
        [("wf-alpha", SIMPLE_WORKFLOW_YAML, True), ("wf-beta", SECOND_WORKFLOW_YAML, True)],
    )
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)

        body = json.dumps({
            "event": "message",
            "session": "sess-1",
            "payload": {"id": "msg-100", "body": "hello"},
        }).encode("utf-8")

        resp = client.post(
            "/api/v1/webhooks/waha",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Waha-Signature": _sign_waha(body),
            },
        )
        assert resp.status_code == 202
        assert resp.json()["event_id"] == "msg-100"

        repo = app.database.repositories
        assert repo is not None
        # HTTP cycle MUST NOT execute any workflow or dispatch synchronously
        assert repo.list_executions() == []
        ops = repo.list_operations(status="pending")
        assert len(ops) == 1
        assert ops[0]["operation_type"] == "dispatch_event"
        assert ops[0]["execution_id"] is None

        # Worker processes dispatch_event -> enqueues wf-alpha and wf-beta
        worker = WorkflowWorker(
            db=app.database,
            engine=WorkflowEngine(http_client=app.http, idempotency_manager=app.idempotency_manager),
            settings=WorkerSettings(worker_id="w-test", poll_interval=0.05),
            event_dispatcher=app.event_dispatcher,
            execution_enabled=app.settings.execution.enabled,
        )
        assert worker.process_once() is True  # dispatch_event
        assert len(repo.list_executions()) == 2

        # Worker executes both workflows
        assert worker.process_once() is True
        assert worker.process_once() is True
        assert worker.process_once() is False

        executions = repo.list_executions()
        assert {e["workflow_id"] for e in executions} == {"wf-alpha", "wf-beta"}
        assert all(e["status"] == "completed" for e in executions)

        event_repo = EventRepositories(app.database.connection)
        assert event_repo.get_status("msg-100", session="sess-1") == "processed"


def test_unmapped_waha_event_executes_zero_workflows(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=True,
        associations={"message.received": ["wf-alpha"]},
    )
    _seed_workflows(tmp_path, cfg_path, [("wf-alpha", SIMPLE_WORKFLOW_YAML, True)])
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)

        body = json.dumps({
            "event": "session.status",
            "session": "sess-1",
            "payload": {"status": "WORKING"},
        }).encode("utf-8")

        resp = client.post(
            "/api/v1/webhooks/waha",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Waha-Signature": _sign_waha(body),
            },
        )
        assert resp.status_code == 202

        worker = WorkflowWorker(
            db=app.database,
            engine=WorkflowEngine(),
            settings=WorkerSettings(worker_id="w-unmapped"),
            event_dispatcher=app.event_dispatcher,
            execution_enabled=True,
        )
        assert worker.process_once() is True  # dispatch_event completes
        assert worker.process_once() is False  # no execute_workflow enqueued
        assert app.database.repositories.list_executions() == []


# ---------------------------------------------------------------------------
# 4. Idempotency per (event identity, destination workflow) & Multi-Session
# ---------------------------------------------------------------------------


def test_duplicate_webhook_and_per_workflow_idempotency(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=True,
        associations={"message.received": ["wf-alpha", "wf-beta"]},
    )
    _seed_workflows(
        tmp_path,
        cfg_path,
        [("wf-alpha", SIMPLE_WORKFLOW_YAML, True), ("wf-beta", SECOND_WORKFLOW_YAML, True)],
    )
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)

        body = json.dumps({
            "event": "message",
            "session": "sess-dup",
            "payload": {"id": "msg-dup-1", "body": "hello"},
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)}

        assert client.post("/api/v1/webhooks/waha", content=body, headers=headers).status_code == 202
        assert client.post("/api/v1/webhooks/waha", content=body, headers=headers).status_code == 202

        repo = app.database.repositories
        assert len(repo.list_operations()) == 1  # only 1 dispatch_event

        worker = WorkflowWorker(
            db=app.database,
            engine=WorkflowEngine(),
            settings=WorkerSettings(worker_id="w-dup"),
            event_dispatcher=app.event_dispatcher,
            execution_enabled=True,
        )
        while worker.process_once():
            pass

        # Send same webhook again after completion -> still no duplicate execution
        assert client.post("/api/v1/webhooks/waha", content=body, headers=headers).status_code == 202
        assert worker.process_once() is False
        assert len(repo.list_executions()) == 2


def test_same_event_id_different_sessions_execute_independently(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=True,
        associations={"message.received": ["wf-alpha"]},
    )
    _seed_workflows(tmp_path, cfg_path, [("wf-alpha", SIMPLE_WORKFLOW_YAML, True)])
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)

        for sess in ("sess-A", "sess-B"):
            body = json.dumps({
                "event": "message",
                "session": sess,
                "payload": {"id": "shared-msg-id", "body": sess},
            }).encode("utf-8")
            resp = client.post(
                "/api/v1/webhooks/waha",
                content=body,
                headers={"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)},
            )
            assert resp.status_code == 202

        worker = WorkflowWorker(
            db=app.database,
            engine=WorkflowEngine(),
            settings=WorkerSettings(worker_id="w-sess"),
            event_dispatcher=app.event_dispatcher,
            execution_enabled=True,
        )
        while worker.process_once():
            pass

        execs = app.database.repositories.list_executions()
        assert len(execs) == 2
        assert all(e["status"] == "completed" for e in execs)


# ---------------------------------------------------------------------------
# 5. Global Lock: execution.enabled: false & Loopback Bind
# ---------------------------------------------------------------------------


def test_execution_disabled_global_lock_blocks_workflow_execution(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=False,
        associations={"message.received": ["wf-alpha"]},
    )
    _seed_workflows(tmp_path, cfg_path, [("wf-alpha", SIMPLE_WORKFLOW_YAML, True)])
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)

        assert app.settings is not None
        assert app.settings.api.host == "127.0.0.1"

        body = json.dumps({
            "event": "message",
            "session": "sess-lock",
            "payload": {"id": "msg-lock-1", "body": "locked"},
        }).encode("utf-8")
        resp = client.post(
            "/api/v1/webhooks/waha",
            content=body,
            headers={"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)},
        )
        assert resp.status_code == 202

        # Internal non-workflow dispatcher handler still works
        internal_seen: list[str] = []
        app.event_dispatcher.register("internal.ping", "test", lambda e: internal_seen.append(e.event_id))
        ev_ping = NormalizedEvent(
            event_id="ping-1",
            source="test",
            event_type="internal.ping",
            received_at="2026-12-24T00:00:00.000Z",
        )
        assert app.event_dispatcher.dispatch(ev_ping)["delivered"] == 1
        assert internal_seen == ["ping-1"]

        # Worker with execution_enabled=False must NOT execute workflows or mark jobs completed
        worker = WorkflowWorker(
            db=app.database,
            engine=WorkflowEngine(),
            settings=WorkerSettings(worker_id="w-locked"),
            event_dispatcher=app.event_dispatcher,
            execution_enabled=False,
        )
        worker.process_once()

        repo = app.database.repositories
        assert repo.list_executions() == []
        ops = repo.list_operations()
        assert len(ops) == 1
        assert ops[0]["status"] != "completed"


# ---------------------------------------------------------------------------
# 6. Durability, Lease Expiration, Crash Recovery & Concurrency
# ---------------------------------------------------------------------------


def test_crash_recovery_expired_lease_and_stale_processing_event(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=True,
        associations={"message.received": ["wf-alpha"]},
    )
    _seed_workflows(tmp_path, cfg_path, [("wf-alpha", SIMPLE_WORKFLOW_YAML, True)])
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)

        body = json.dumps({
            "event": "message",
            "session": "sess-crash",
            "payload": {"id": "msg-crash-1", "body": "crash"},
        }).encode("utf-8")
        assert client.post(
            "/api/v1/webhooks/waha",
            content=body,
            headers={"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)},
        ).status_code == 202

        # Simulate crash: claim operation with expired lease and mark event processing
        repo = app.database.repositories
        claimed = repo.claim_operation("dead-worker", lease_seconds=1)
        assert claimed is not None
        with app.database.lock, app.database.connection:
            app.database.connection.execute(
                "UPDATE pending_operations SET lease_until='2020-01-01T00:00:00.000+00:00' WHERE id=?",
                (claimed["id"],),
            )
            EventRepositories(app.database.connection).mark_processing("msg-crash-1", session="sess-crash")

    # Restart Application -> recovery resets stale processing event and expired lease
    app2 = Application(cfg_path, base_dir=tmp_path)
    app2.start()
    try:
        ev_repo = EventRepositories(app2.database.connection)
        assert ev_repo.get_status("msg-crash-1", session="sess-crash") == "received"

        worker = WorkflowWorker(
            db=app2.database,
            engine=WorkflowEngine(),
            settings=WorkerSettings(worker_id="w-recovered"),
            event_dispatcher=app2.event_dispatcher,
            execution_enabled=True,
        )
        while worker.process_once():
            pass

        execs = app2.database.repositories.list_executions()
        assert len(execs) == 1
        assert execs[0]["status"] == "completed"
        assert ev_repo.get_status("msg-crash-1", session="sess-crash") == "processed"
    finally:
        app2.stop()


def test_concurrent_workers_no_duplicate_execution(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=True,
        associations={"message.received": ["wf-alpha", "wf-beta"]},
    )
    _seed_workflows(
        tmp_path,
        cfg_path,
        [("wf-alpha", SIMPLE_WORKFLOW_YAML, True), ("wf-beta", SECOND_WORKFLOW_YAML, True)],
    )
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)

        for idx in range(5):
            body = json.dumps({
                "event": "message",
                "session": "sess-conc",
                "payload": {"id": f"msg-conc-{idx}", "body": f"hi {idx}"},
            }).encode("utf-8")
            assert client.post(
                "/api/v1/webhooks/waha",
                content=body,
                headers={"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)},
            ).status_code == 202

        def _run_worker(wid: str) -> int:
            w = WorkflowWorker(
                db=app.database,
                engine=WorkflowEngine(),
                settings=WorkerSettings(worker_id=wid, poll_interval=0.05),
                event_dispatcher=app.event_dispatcher,
                execution_enabled=True,
            )
            count = 0
            while w.process_once():
                count += 1
            return count

        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(_run_worker, f"worker-{i}") for i in range(3)]
            total_ops = sum(f.result() for f in futures)

        # 5 events * (1 dispatch + 2 workflows) = 15 operations total
        assert total_ops == 15
        execs = app.database.repositories.list_executions(limit=50)
        assert len(execs) == 10
        assert all(e["status"] == "completed" for e in execs)


def test_plugin_failure_isolation_and_cannot_bypass_execution_lock(tmp_path: Path):
    from flowengine.nodes.core_nodes import StartNode
    from flowengine.nodes.interface import NodeConfig, NodeExecutionResult, NodeMetadata
    from flowengine.nodes.registry import get_node_registry

    class _FailingPluginNode(StartNode):
        @property
        def metadata(self) -> NodeMetadata:
            return NodeMetadata(
                type="test.failing_plugin_node",
                name="Failing Plugin Node",
                description="Test failing plugin node",
                category="test",
            )

        def execute_sync(self, config: NodeConfig, inputs: dict, context) -> NodeExecutionResult:
            raise RuntimeError("simulated plugin crash")

    registry = get_node_registry()
    registry.register(_FailingPluginNode(), replace=True)

    failing_wf_yaml = """
id: wf-plugin-fail
name: Plugin Fail Workflow
version: "1.0"
nodes:
  - id: start
    type: core.start
  - id: plug
    type: test.failing_plugin_node
  - id: end
    type: core.end
connections:
  - from: start
    to: plug
  - from: plug
    to: end
"""

    # 1) With execution_enabled=False, plugin workflow cannot bypass lock
    locked_dir = tmp_path / "locked"
    locked_dir.mkdir()
    cfg_locked = _write_config(
        locked_dir,
        execution_enabled=False,
        associations={"message.received": ["wf-plugin-fail", "wf-alpha"]},
    )
    _seed_workflows(
        locked_dir,
        cfg_locked,
        [("wf-plugin-fail", failing_wf_yaml, True), ("wf-alpha", SIMPLE_WORKFLOW_YAML, True)],
        validate=False,
    )
    app_locked = Application(cfg_locked, base_dir=locked_dir)
    api_locked = create_app(app_locked)

    with TestClient(api_locked) as client:
        _store_waha_secret(app_locked)

        body = json.dumps({
            "event": "message",
            "session": "sess-plug",
            "payload": {"id": "msg-plug-1", "body": "plug"},
        }).encode("utf-8")
        assert client.post(
            "/api/v1/webhooks/waha",
            content=body,
            headers={"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)},
        ).status_code == 202

        locked_worker = WorkflowWorker(
            db=app_locked.database,
            engine=WorkflowEngine(),
            settings=WorkerSettings(worker_id="w-plug-locked"),
            event_dispatcher=app_locked.event_dispatcher,
            execution_enabled=False,
        )
        locked_worker.process_once()
        assert app_locked.database.repositories.list_executions() == []

    # 2) With execution_enabled=True, failing plugin workflow fails without blocking wf-alpha
    active_dir = tmp_path / "active"
    active_dir.mkdir()
    cfg_active = _write_config(
        active_dir,
        execution_enabled=True,
        associations={"message.received": ["wf-plugin-fail", "wf-alpha"]},
    )
    _seed_workflows(
        active_dir,
        cfg_active,
        [("wf-plugin-fail", failing_wf_yaml, True), ("wf-alpha", SIMPLE_WORKFLOW_YAML, True)],
        validate=False,
    )
    app = Application(cfg_active, base_dir=active_dir)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)

        body = json.dumps({
            "event": "message",
            "session": "sess-plug",
            "payload": {"id": "msg-plug-2", "body": "plug"},
        }).encode("utf-8")
        assert client.post(
            "/api/v1/webhooks/waha",
            content=body,
            headers={"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)},
        ).status_code == 202

        active_worker = WorkflowWorker(
            db=app.database,
            engine=WorkflowEngine(),
            settings=WorkerSettings(worker_id="w-plug-active", initial_delay=1, max_delay=1),
            event_dispatcher=app.event_dispatcher,
            execution_enabled=True,
        )
        assert active_worker.process_once() is True  # dispatch_event
        assert active_worker.process_once() is True  # wf-plugin-fail attempt 1
        assert active_worker.process_once() is True  # wf-alpha completes

        execs = {e["workflow_id"]: e["status"] for e in app.database.repositories.list_executions()}
        assert execs["wf-alpha"] == "completed"
        assert execs["wf-plugin-fail"] != "completed"


# ---------------------------------------------------------------------------
# 7. Atomicity, Startup Validation & Orphan Event Reconciliation (1.9.4.2 Fix)
# ---------------------------------------------------------------------------


def _db_counts(conn) -> dict[str, int]:
    return {
        "events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
        "events_dedup": conn.execute("SELECT COUNT(*) FROM events_dedup").fetchone()[0],
        "idempotency_keys": conn.execute("SELECT COUNT(*) FROM idempotency_keys").fetchone()[0],
        "pending_operations": conn.execute("SELECT COUNT(*) FROM pending_operations").fetchone()[0],
    }


def _assert_sqlite_integrity(conn) -> None:
    row = conn.execute("PRAGMA integrity_check").fetchone()
    assert row is not None and row[0] == "ok"


def test_atomic_persist_event_with_operation_success_and_integrity(tmp_path: Path):
    cfg_path = _write_config(tmp_path, execution_enabled=False, associations={})
    app = Application(cfg_path, base_dir=tmp_path)
    app.start()
    try:
        assert app.database is not None and app.database.repositories is not None
        repo = app.database.repositories
        ev = NormalizedEvent(
            event_id="msg-atomic-1",
            source="waha",
            event_type="message.received",
            received_at="2026-12-24T12:00:00.000Z",
            payload={"id": "msg-atomic-1", "body": "ok"},
            metadata={"waha_session": "s1"},
            correlation_id="s1",
        )
        res = repo.persist_event_with_operation(ev, session="s1", deduplicate=True, max_attempts=3)
        assert res["deduplicated"] is False
        assert res["event"]["event_id"] == "msg-atomic-1"
        assert res["operation"]["operation_type"] == "dispatch_event"
        assert res["operation"]["status"] == "pending"

        conn = app.database.connection
        assert _db_counts(conn) == {
            "events": 1,
            "events_dedup": 1,
            "idempotency_keys": 1,
            "pending_operations": 1,
        }
        audit = conn.execute(
            "SELECT event_type FROM event_log WHERE entity_type='operation' AND entity_id=?",
            (res["operation"]["id"],),
        ).fetchone()
        assert audit is not None and audit[0] == "operation.queued"
        _assert_sqlite_integrity(conn)
    finally:
        app.stop()


@pytest.mark.parametrize("fail_stage", ["events", "idempotency_keys", "pending_operations"])
def test_atomic_persist_event_with_operation_rollback_on_failures(tmp_path: Path, fail_stage: str):
    cfg_path = _write_config(tmp_path, execution_enabled=False, associations={})
    app = Application(cfg_path, base_dir=tmp_path)
    app.start()
    try:
        assert app.database is not None and app.database.repositories is not None
        conn = app.database.connection
        repo = app.database.repositories

        with app.database.lock:
            conn.execute(
                f"CREATE TRIGGER fail_{fail_stage} BEFORE INSERT ON {fail_stage} "
                f"BEGIN SELECT RAISE(ABORT, 'simulated failure in {fail_stage}'); END;"
            )
            conn.commit()

        ev = NormalizedEvent(
            event_id=f"msg-fail-{fail_stage}",
            source="waha",
            event_type="message.received",
            received_at="2026-12-24T12:00:00.000Z",
            payload={"id": f"msg-fail-{fail_stage}"},
            metadata={"waha_session": "s-fail"},
            correlation_id="s-fail",
        )
        with pytest.raises(Exception, match="simulated failure"):
            repo.persist_event_with_operation(ev, session="s-fail", deduplicate=True)

        # Complete rollback: zero partial records in any table
        assert _db_counts(conn) == {
            "events": 0,
            "events_dedup": 0,
            "idempotency_keys": 0,
            "pending_operations": 0,
        }
        _assert_sqlite_integrity(conn)
    finally:
        app.stop()


def test_atomic_duplicate_webhook_preserves_processing_and_completed_operations(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=True,
        associations={"message.received": ["wf-alpha"]},
    )
    _seed_workflows(tmp_path, cfg_path, [("wf-alpha", SIMPLE_WORKFLOW_YAML, True)])
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)
        body = json.dumps({
            "event": "message",
            "session": "sess-dup",
            "payload": {"id": "msg-dup-preserve-1", "body": "hi"},
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)}

        r1 = client.post("/api/v1/webhooks/waha", content=body, headers=headers)
        assert r1.status_code == 202
        conn = app.database.connection
        op_id = conn.execute("SELECT id FROM pending_operations").fetchone()[0]

        # Move operation to processing and resend webhook -> preserved
        with app.database.lock:
            conn.execute("UPDATE pending_operations SET status='processing' WHERE id=?", (op_id,))
            conn.commit()
        r2 = client.post("/api/v1/webhooks/waha", content=body, headers=headers)
        assert r2.status_code == 202
        assert r2.json()["event_id"] == "msg-dup-preserve-1"
        assert conn.execute("SELECT status FROM pending_operations WHERE id=?", (op_id,)).fetchone()[0] == "processing"

        # Move operation to completed and resend webhook -> preserved, NOT reopened
        with app.database.lock:
            conn.execute("UPDATE pending_operations SET status='completed' WHERE id=?", (op_id,))
            conn.execute("UPDATE idempotency_keys SET status='completed'")
            conn.commit()
        r3 = client.post("/api/v1/webhooks/waha", content=body, headers=headers)
        assert r3.status_code == 202
        assert r3.json()["event_id"] == "msg-dup-preserve-1"
        assert _db_counts(conn) == {
            "events": 1,
            "events_dedup": 1,
            "idempotency_keys": 1,
            "pending_operations": 1,
        }
        assert conn.execute("SELECT status FROM pending_operations WHERE id=?", (op_id,)).fetchone()[0] == "completed"
        _assert_sqlite_integrity(conn)


def test_concurrent_duplicate_webhooks_atomic(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=False,
        associations={"message.received": ["wf-alpha"]},
    )
    _seed_workflows(tmp_path, cfg_path, [("wf-alpha", SIMPLE_WORKFLOW_YAML, True)])
    app = Application(cfg_path, base_dir=tmp_path)
    api = create_app(app)

    with TestClient(api) as client:
        _store_waha_secret(app)
        body = json.dumps({
            "event": "message",
            "session": "sess-race",
            "payload": {"id": "msg-race-1", "body": "race"},
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "X-Waha-Signature": _sign_waha(body)}

        barrier = threading.Barrier(2)
        responses: list[tuple[int, str]] = []
        lock = threading.Lock()

        def _send():
            barrier.wait(timeout=5)
            resp = client.post("/api/v1/webhooks/waha", content=body, headers=headers)
            with lock:
                responses.append((resp.status_code, resp.json()["event_id"]))

        t1 = threading.Thread(target=_send)
        t2 = threading.Thread(target=_send)
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        assert responses == [(202, "msg-race-1"), (202, "msg-race-1")]
        assert _db_counts(app.database.connection) == {
            "events": 1,
            "events_dedup": 1,
            "idempotency_keys": 1,
            "pending_operations": 1,
        }
        _assert_sqlite_integrity(app.database.connection)


def test_startup_rejects_nonexistent_workflow_in_association(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        associations={"message.received": ["wf-missing"]},
    )
    app = Application(cfg_path, base_dir=tmp_path)
    with pytest.raises(ValueError) as exc_info:
        app.start()
    msg = str(exc_info.value)
    assert "message.received" in msg
    assert "wf-missing" in msg
    assert "inexistente" in msg
    assert app.event_dispatcher is None


def test_startup_rejects_disabled_workflow_in_association(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        associations={"message.received": ["wf-disabled"]},
    )
    _seed_workflows(tmp_path, cfg_path, [("wf-disabled", SIMPLE_WORKFLOW_YAML, False)])
    app = Application(cfg_path, base_dir=tmp_path)
    with pytest.raises(ValueError) as exc_info:
        app.start()
    msg = str(exc_info.value)
    assert "message.received" in msg
    assert "wf-disabled" in msg
    assert "desabilitado" in msg
    assert app.event_dispatcher is None


def test_startup_no_partial_handler_registration_when_one_association_invalid(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        associations={
            "message.received": ["wf-alpha"],
            "message.ack": ["wf-beta"],
            "session.status": ["wf-alpha", "wf-missing"],
        },
    )
    _seed_workflows(
        tmp_path,
        cfg_path,
        [("wf-alpha", SIMPLE_WORKFLOW_YAML, True), ("wf-beta", SECOND_WORKFLOW_YAML, True)],
    )
    app = Application(cfg_path, base_dir=tmp_path)
    with pytest.raises(ValueError) as exc_info:
        app.start()
    assert "session.status" in str(exc_info.value)
    assert "wf-missing" in str(exc_info.value)
    assert app.event_dispatcher is None


def test_reconcile_orphan_events_covers_all_states(tmp_path: Path):
    cfg_path = _write_config(tmp_path, execution_enabled=False, associations={})
    app = Application(cfg_path, base_dir=tmp_path)
    app.start()
    try:
        assert app.database is not None and app.database.repositories is not None
        conn = app.database.connection
        repo = app.database.repositories

        from flowengine.events.repositories import EventRepositories

        with app.database.lock:
            ev_repo = EventRepositories(conn)
            ev_repo.initialize()
            # 1) Orphan 'received' without op -> must recover
            ev_repo.persist(
                NormalizedEvent(
                    event_id="ev-orphan-rec",
                    source="waha",
                    event_type="message.received",
                    received_at="2026-12-24T12:00:00.000Z",
                    payload={"id": "ev-orphan-rec"},
                    metadata={"waha_session": "s1"},
                ),
                session="s1",
            )
            # 2) Orphan 'processing' without op -> must recover
            ev_repo.persist(
                NormalizedEvent(
                    event_id="ev-orphan-proc",
                    source="waha",
                    event_type="message.received",
                    received_at="2026-12-24T12:00:00.000Z",
                    payload={"id": "ev-orphan-proc"},
                    metadata={"waha_session": "s1"},
                ),
                session="s1",
            )
            conn.execute("UPDATE events SET status='processing' WHERE event_id='ev-orphan-proc'")
            # 3) Processed without op -> untouched
            ev_repo.persist(
                NormalizedEvent(
                    event_id="ev-processed",
                    source="waha",
                    event_type="message.received",
                    received_at="2026-12-24T12:00:00.000Z",
                    payload={"id": "ev-processed"},
                    metadata={"waha_session": "s1"},
                ),
                session="s1",
            )
            conn.execute("UPDATE events SET status='processed' WHERE event_id='ev-processed'")
            conn.commit()

        # 4) Event with pending op -> skipped
        repo.persist_event_with_operation(
            NormalizedEvent(
                event_id="ev-has-pending",
                source="waha",
                event_type="message.received",
                received_at="2026-12-24T12:00:00.000Z",
                payload={"id": "ev-has-pending"},
                metadata={"waha_session": "s1"},
            ),
            session="s1",
        )
        # 5) Event with retry op -> skipped
        res_retry = repo.persist_event_with_operation(
            NormalizedEvent(
                event_id="ev-has-retry",
                source="waha",
                event_type="message.received",
                received_at="2026-12-24T12:00:00.000Z",
                payload={"id": "ev-has-retry"},
                metadata={"waha_session": "s1"},
            ),
            session="s1",
        )
        # 6) Event with processing op -> skipped
        res_proc = repo.persist_event_with_operation(
            NormalizedEvent(
                event_id="ev-has-proc",
                source="waha",
                event_type="message.received",
                received_at="2026-12-24T12:00:00.000Z",
                payload={"id": "ev-has-proc"},
                metadata={"waha_session": "s1"},
            ),
            session="s1",
        )
        # 7) Event with completed op -> not reopened (inconsistency logged)
        res_done = repo.persist_event_with_operation(
            NormalizedEvent(
                event_id="ev-has-done",
                source="waha",
                event_type="message.received",
                received_at="2026-12-24T12:00:00.000Z",
                payload={"id": "ev-has-done"},
                metadata={"waha_session": "s1"},
            ),
            session="s1",
        )
        with app.database.lock:
            conn.execute("UPDATE pending_operations SET status='retry' WHERE id=?", (res_retry["operation"]["id"],))
            conn.execute("UPDATE pending_operations SET status='processing' WHERE id=?", (res_proc["operation"]["id"],))
            conn.execute("UPDATE pending_operations SET status='completed' WHERE id=?", (res_done["operation"]["id"],))
            conn.commit()

        summary1 = repo.reconcile_orphan_events(source="waha", batch_size=2)
        assert summary1 == {"recovered": 2, "skipped": 3, "inconsistencies": 1}

        # Idempotent on second run
        summary2 = repo.reconcile_orphan_events(source="waha", batch_size=2)
        assert summary2 == {"recovered": 0, "skipped": 5, "inconsistencies": 1}

        # Completed operation was NOT reopened; processed event has no op
        assert conn.execute("SELECT status FROM pending_operations WHERE id=?", (res_done["operation"]["id"],)).fetchone()[0] == "completed"
        done_key = repo.event_dispatch_idempotency_key("waha", "s1", "ev-processed")
        assert repo.get_idempotency_key(done_key) is None
        _assert_sqlite_integrity(conn)
    finally:
        app.stop()


def test_reconcile_multiple_orphan_events_batched_and_session_scoped(tmp_path: Path):
    cfg_path = _write_config(
        tmp_path,
        execution_enabled=False,
        associations={"message.received": ["wf-alpha"]},
    )
    _seed_workflows(tmp_path, cfg_path, [("wf-alpha", SIMPLE_WORKFLOW_YAML, True)])

    # Seed 5 orphan events (including identical event_id across 2 sessions) before startup
    from flowengine.events.repositories import EventRepositories
    from flowengine.storage import DatabaseManager

    settings = Settings.load(cfg_path, base_dir=tmp_path)
    db = DatabaseManager(
        settings.database_path,
        wal_enabled=settings.storage.wal_enabled,
        timeout_seconds=settings.storage.timeout_seconds,
    )
    db.initialize()
    try:
        ev_repo = EventRepositories(db.connection)
        ev_repo.initialize()
        pairs = [
            ("ev-multi-1", "sess-a"),
            ("ev-multi-1", "sess-b"),
            ("ev-multi-2", "sess-a"),
            ("ev-multi-3", "sess-b"),
            ("ev-multi-4", "sess-a"),
        ]
        for eid, sess in pairs:
            ev_repo.persist(
                NormalizedEvent(
                    event_id=eid,
                    source="waha",
                    event_type="message.received",
                    received_at="2026-12-24T12:00:00.000Z",
                    payload={"id": eid},
                    metadata={"waha_session": sess},
                ),
                session=sess,
            )
    finally:
        db.close()

    # Startup triggers automatic orphan reconciliation
    app = Application(cfg_path, base_dir=tmp_path)
    app.start()
    try:
        conn = app.database.connection
        assert _db_counts(conn) == {
            "events": 5,
            "events_dedup": 5,
            "idempotency_keys": 5,
            "pending_operations": 5,
        }
        _assert_sqlite_integrity(conn)
    finally:
        app.stop()
