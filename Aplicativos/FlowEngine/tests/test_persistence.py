from __future__ import annotations

import sqlite3
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flowengine.api import create_app
from flowengine.core import Application
from flowengine.storage import DatabaseManager
from flowengine.storage.migrations import apply, current_version
from flowengine.storage.repositories import Repositories


# Valid workflow definitions for testing (compatible with Phase 1.5.1 schema)
VALID_WORKFLOW_YAML = """
id: test-workflow
name: Test Workflow
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: task
    type: core.task
    config:
      command: echo hello
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: task
  - from: task
    to: end
"""

VALID_WORKFLOW_YAML_V2 = """
id: test-workflow
name: Test Workflow
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: task
    type: core.task
    config:
      command: echo world
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: task
  - from: task
    to: end
"""

MINIMAL_WORKFLOW_YAML = """
id: minimal
name: Minimal Workflow
version: "1"
nodes:
  - id: only
    type: core.start
    config: {}
"""


def test_database_migrations_idempotence_existing_db_and_rollback(tmp_path):
    path = tmp_path / "existing.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE retained(value TEXT)")
    connection.commit()
    db = DatabaseManager(path)
    db.initialize()
    assert db.connection.execute("SELECT name FROM sqlite_master WHERE name='retained'").fetchone()
    assert db.schema_version == 1
    assert apply(db.connection) == 1
    assert db.connection.execute("SELECT count(*) FROM schema_migrations").fetchone()[0] == 1
    db.close()

    broken = sqlite3.connect(":memory:")
    def fail(conn):
        conn.execute("CREATE TABLE rollback_probe(id INTEGER)")
        raise RuntimeError("migration failure")
    from flowengine.storage import migrations
    previous = migrations.MIGRATIONS
    migrations.MIGRATIONS = ((1, "broken", fail),)
    try:
        with pytest.raises(RuntimeError):
            migrations.apply(broken)
        assert not broken.execute("SELECT 1 FROM sqlite_master WHERE name='rollback_probe'").fetchone()
        assert current_version(broken) == 0
    finally:
        migrations.MIGRATIONS = previous
        broken.close()


def test_workflow_yaml_versions_execution_steps_and_events(tmp_path):
    with DatabaseManager(tmp_path / "flow.db") as db:
        repo = db.repositories
        workflow = repo.create_workflow("demo", VALID_WORKFLOW_YAML, workflow_id="wf")
        assert workflow["version"] == 1
        with pytest.raises(ValueError):
            repo.update_workflow("wf", definition_yaml="[invalid: yaml")
        assert repo.update_workflow("wf", definition_yaml=VALID_WORKFLOW_YAML_V2)["version"] == 2
        assert [row["version"] for row in repo.workflow_versions("wf")] == [1, 2]
        execution = repo.create_execution("wf", input_data={"x": 1}, execution_id="ex")
        assert execution["workflow_version"] == 2
        assert repo.set_execution_status("ex", "running")
        repo.create_step("ex", "a", "noop", input_data={"x": 1}, step_id="step")
        assert repo.finish_step("step", "completed", output_data={"y": 2})
        assert repo.list_steps("ex")[0]["output_data"] == {"y": 2}
        assert repo.set_execution_status("ex", "completed", output={"y": 2})
        assert len(repo.events("execution", "ex")) >= 3


def test_idempotency_claim_lease_retry_exhaustion_and_concurrency(tmp_path):
    with DatabaseManager(tmp_path / "ops.db") as db:
        repo = db.repositories
        repo.create_workflow("wf", MINIMAL_WORKFLOW_YAML, workflow_id="wf")
        repo.create_execution("wf", execution_id="ex")
        first = repo.enqueue("ex", "http", {"url": "local"}, idempotency_key="same", max_attempts=2)
        duplicate = repo.enqueue("ex", "http", {"url": "different"}, idempotency_key="same")
        assert first["id"] == duplicate["id"]
        with pytest.raises(ValueError):
            repo.enqueue("ex", "different-type", {}, idempotency_key="same")
        claimed = repo.claim_operation("worker-a", lease_seconds=30)
        assert claimed["attempts"] == 1
        assert repo.claim_operation("worker-b") is None
        with pytest.raises(ValueError):
            repo.claim_operation("invalid", lease_seconds=0)
        assert repo.finish_operation(claimed["id"], error="temporary", initial_delay=1)
        with db.transaction() as conn:
            conn.execute("UPDATE pending_operations SET next_retry_at=? WHERE id=?", ((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(), claimed["id"]))
        second = repo.claim_operation("worker-b")
        assert second["attempts"] == 2
        repo.finish_operation(second["id"], error="exhausted")
        assert repo.list_operations("failed")[0]["attempts"] == 2

        repo.enqueue("ex", "single", {}, idempotency_key="race")
        barrier = threading.Barrier(3)
        claims = []
        errors = []
        def worker(name):
            try:
                barrier.wait()
                result = repo.claim_operation(name)
                if result:
                    claims.append(result["id"])
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=worker, args=(f"w{i}",)) for i in range(2)]
        for thread in threads: thread.start()
        barrier.wait()
        for thread in threads: thread.join()
        assert not errors
        assert len(claims) == 1


def test_recovery_interruption_preserves_external_operation_and_metrics(tmp_path):
    with DatabaseManager(tmp_path / "recover.db") as db:
        repo = db.repositories
        repo.create_workflow("wf", MINIMAL_WORKFLOW_YAML, workflow_id="wf")
        repo.create_execution("wf", execution_id="ex")
        repo.set_execution_status("ex", "running")
        repo.create_step("ex", "node", "external", status="running", step_id="step")
        repo.enqueue("ex", "external", {"token": "must-not-be-logged"}, step_id="step", idempotency_key="external-op")
        op = repo.claim_operation("worker", lease_seconds=1)
        with db.transaction() as conn:
            conn.execute("UPDATE pending_operations SET lease_until=? WHERE id=?", ((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(), op["id"]))
        recovered = repo.recover()
        assert recovered == {"executions_interrupted": 1, "steps_interrupted": 1, "operations_retry": 1, "operations_failed": 0}
        assert repo.get_execution("ex")["status"] == "interrupted"
        assert repo.list_operations("retry")[0]["attempts"] == 1
        assert "must-not-be-logged" not in str(repo.events())
        assert repo.summary()["operations_pending"] == 1
        repo.event("test", "safe", "test.secret", {"api_token": "REDACTED", "message": "password=REDACTED"})
        event = repo.events("test", "safe")[-1]
        assert "private-value" not in str(event) and "hunter2" not in str(event)


def test_api_workflow_execution_pagination_and_metrics(tmp_path):
    config = tmp_path / "settings.yaml"
    config.write_text(f"storage:\n  sqlite_path: '{tmp_path / 'api.db'}'\nlogging:\n  file_path: '{tmp_path / 'app.log'}'\n", encoding="utf-8")
    with TestClient(create_app(Application(config, base_dir=tmp_path))) as client:
        response = client.post("/api/v1/workflows", json={"id":"wf","name":"demo","definition_yaml": MINIMAL_WORKFLOW_YAML})
        assert response.status_code == 201
        assert client.post("/api/v1/workflows", json={"name":"bad","definition_yaml":"[]"}).status_code == 422
        assert client.get("/api/v1/workflows?limit=1").json()[0]["id"] == "wf"
        assert client.get("/api/v1/workflows?limit=0").status_code == 422
        execution = client.post("/api/v1/executions", json={"workflow_id":"wf","input_data":{"a":1}})
        assert execution.status_code == 201
        eid = execution.json()["id"]
        assert client.get("/api/v1/executions?status=pending").json()[0]["id"] == eid
        assert client.get("/api/v1/executions?status=completed").json() == []
        assert client.get("/api/v1/executions?limit=1&offset=1").json() == []
        assert client.get("/api/v1/executions?limit=101").status_code == 422
        assert client.post(f"/api/v1/executions/{eid}/cancel").json()["status"] == "cancelled"
        assert client.post(f"/api/v1/executions/{eid}/cancel").status_code == 409
        metrics = client.get("/api/v1/system/metrics").json()
        assert metrics["workflows"] == 1 and metrics["schema_version"] == 1


def test_recovery_survives_process_restart(tmp_path):
    database = tmp_path / "subprocess.db"
    minimal_yaml = MINIMAL_WORKFLOW_YAML.replace('\n', ' ').replace('"', '\\"')
    script = f"""
from flowengine.storage import DatabaseManager
import sys
with DatabaseManager(sys.argv[1]) as db:
 r=db.repositories; r.create_workflow('wf',{repr(MINIMAL_WORKFLOW_YAML)},workflow_id='wf'); r.create_execution('wf',execution_id='ex'); r.set_execution_status('ex','running'); r.create_step('ex','n','external',status='running',step_id='s'); r.enqueue('ex','external',{{}},step_id='s',idempotency_key='key'); r.claim_operation('dead-worker',lease_seconds=1)
"""
    import os
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    subprocess.run([sys.executable, "-c", script, str(database)], check=True, env=env)
    import time
    time.sleep(1.1)
    with DatabaseManager(database) as db:
        recovered = db.repositories.recover()
        assert recovered == {"executions_interrupted": 1, "steps_interrupted": 1, "operations_retry": 1, "operations_failed": 0}
        assert db.repositories.get_execution("ex")["status"] == "interrupted"
        assert db.repositories.list_operations("retry")[0]["attempts"] == 1


def test_api_workflow_validate_endpoint(tmp_path):
    """Test the standalone workflow validation endpoint."""
    config = tmp_path / "settings.yaml"
    config.write_text(f"storage:\n  sqlite_path: '{tmp_path / 'api.db'}'\nlogging:\n  file_path: '{tmp_path / 'app.log'}'\n", encoding="utf-8")
    with TestClient(create_app(Application(config, base_dir=tmp_path))) as client:
        # Valid workflow
        response = client.post("/api/v1/workflows/validate", json={"definition_yaml": VALID_WORKFLOW_YAML})
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["errors"] == []
        assert data["node_count"] == 3
        assert data["connection_count"] == 2
        assert "core.start" in data["node_types"]
        assert "core.task" in data["node_types"]
        assert "core.end" in data["node_types"]

        # Invalid workflow (missing required fields)
        response = client.post("/api/v1/workflows/validate", json={"definition_yaml": "nodes: []"})
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is False
        assert len(data["errors"]) > 0

        # Invalid YAML syntax
        response = client.post("/api/v1/workflows/validate", json={"definition_yaml": "[invalid: yaml"})
        assert response.status_code == 422


def test_api_workflow_schema_endpoint(tmp_path):
    """Test the workflow schema endpoint."""
    config = tmp_path / "settings.yaml"
    config.write_text(f"storage:\n  sqlite_path: '{tmp_path / 'api.db'}'\nlogging:\n  file_path: '{tmp_path / 'app.log'}'\n", encoding="utf-8")
    with TestClient(create_app(Application(config, base_dir=tmp_path))) as client:
        response = client.get("/api/v1/workflows/schema")
        assert response.status_code == 200
        data = response.json()
        assert "schema" in data
        assert "node_types" in data
        assert isinstance(data["schema"], dict)
        assert "core.start" in data["node_types"]
        assert "core.task" in data["node_types"]
        assert "core.end" in data["node_types"]
        assert len(data["node_types"]) == 10


def test_api_workflow_delete_endpoint(tmp_path):
    """Test the workflow deletion endpoint."""
    config = tmp_path / "settings.yaml"
    config.write_text(f"storage:\n  sqlite_path: '{tmp_path / 'api.db'}'\nlogging:\n  file_path: '{tmp_path / 'app.log'}'\n", encoding="utf-8")
    with TestClient(create_app(Application(config, base_dir=tmp_path))) as client:
        # Create a workflow
        response = client.post("/api/v1/workflows", json={"id": "wf-delete", "name": "To Delete", "definition_yaml": VALID_WORKFLOW_YAML})
        assert response.status_code == 201

        # Delete the workflow
        response = client.delete("/api/v1/workflows/wf-delete")
        assert response.status_code == 204

        # Verify it's gone
        response = client.get("/api/v1/workflows/wf-delete")
        assert response.status_code == 404

        # Delete non-existent workflow
        response = client.delete("/api/v1/workflows/nonexistent")
        assert response.status_code == 404


def test_api_workflow_delete_with_executions_fails(tmp_path):
    """Test that workflow with executions cannot be deleted."""
    config = tmp_path / "settings.yaml"
    config.write_text(f"storage:\n  sqlite_path: '{tmp_path / 'api.db'}'\nlogging:\n  file_path: '{tmp_path / 'app.log'}'\n", encoding="utf-8")
    with TestClient(create_app(Application(config, base_dir=tmp_path))) as client:
        # Create a workflow
        response = client.post("/api/v1/workflows", json={"id": "wf-with-exec", "name": "With Execution", "definition_yaml": VALID_WORKFLOW_YAML})
        assert response.status_code == 201

        # Create an execution
        response = client.post("/api/v1/executions", json={"workflow_id": "wf-with-exec", "input_data": {"x": 1}})
        assert response.status_code == 201

        # Try to delete - should fail with 409
        response = client.delete("/api/v1/workflows/wf-with-exec")
        assert response.status_code == 409
        assert "executions" in response.json()["detail"].lower()
