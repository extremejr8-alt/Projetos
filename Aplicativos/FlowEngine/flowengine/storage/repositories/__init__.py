from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import yaml

from flowengine.monitoring import redact
from flowengine.workflow import (
    validate_workflow_dict,
    WorkflowValidationError,
)


def safe_event(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): ("[REDACTED]" if any(secret in str(key).lower() for secret in ("password", "token", "secret", "api_key", "api-key")) else safe_event(item)) for key, item in value.items()}
    if isinstance(value, list):
        return [safe_event(item) for item in value]
    if isinstance(value, str):
        return redact(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return redact(value)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def load(value: str | None) -> Any:
    return json.loads(value) if value is not None else None


def row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    result = dict(row)
    for key in ("trigger_data", "input_data", "output_data", "details", "payload"):
        if key in result and isinstance(result[key], str):
            result[key] = load(result[key])
    return result


class Repositories:
    """Small synchronous SQLite repositories; use from sync API routes or worker threads."""

    def __init__(self, connection: sqlite3.Connection, lock: threading.RLock | None = None):
        connection.row_factory = sqlite3.Row
        self.db = connection
        self.lock = lock or threading.RLock()

    def event(self, entity_type: str, entity_id: str, event_type: str, details: Any = None) -> None:
        self.db.execute("INSERT INTO event_log(entity_type,entity_id,event_type,details,created_at) VALUES(?,?,?,?,?)", (entity_type, entity_id, event_type, dump(safe_event(details)) if details is not None else None, now()))

    def create_workflow(self, name: str, definition_yaml: str, description: str = "", workflow_id: str | None = None, enabled: bool = True, *, validate: bool = True) -> dict[str, Any]:
        workflow_id = workflow_id or str(uuid4())
        if validate:
            try:
                workflow_def = validate_workflow_dict(
                    yaml.safe_load(definition_yaml),
                    source=f"workflow:{workflow_id}",
                    validate_semantics=True,
                )
            except yaml.YAMLError as exc:
                raise ValueError("Invalid workflow YAML") from exc
            except WorkflowValidationError as exc:
                raise ValueError(str(exc)) from exc
        else:
            try:
                parsed = yaml.safe_load(definition_yaml)
            except yaml.YAMLError as exc:
                raise ValueError("Invalid workflow YAML") from exc
            if not isinstance(parsed, dict):
                raise ValueError("Workflow definition must be a YAML mapping")
        timestamp = now()
        with self.lock, self.db:
            self.db.execute("INSERT INTO workflows VALUES(?,?,?,?,?,?,?,?)", (workflow_id, name, description, 1, definition_yaml, int(enabled), timestamp, timestamp))
            self.db.execute("INSERT INTO workflow_versions VALUES(?,?,?,?)", (workflow_id, 1, definition_yaml, timestamp))
            self.event("workflow", workflow_id, "workflow.created", {"version": 1, "name": name})
        return self.get_workflow(workflow_id)  # type: ignore[return-value]

    def get_workflow(self, workflow_id: str) -> dict[str, Any] | None:
        with self.lock:
            return row_dict(self.db.execute("SELECT * FROM workflows WHERE id=?", (workflow_id,)).fetchone())

    def list_workflows(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        if limit < 1 or offset < 0:
            raise ValueError("limit must be >= 1 and offset must be >= 0")
        with self.lock:
            rows = self.db.execute("SELECT * FROM workflows ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
            return [dict(row) for row in rows]

    def update_workflow(self, workflow_id: str, *, name: str | None = None, description: str | None = None, definition_yaml: str | None = None, enabled: bool | None = None, validate: bool = True) -> dict[str, Any] | None:
        with self.lock:
            current = self.get_workflow(workflow_id)
            if current is None:
                return None
            new_definition = definition_yaml if definition_yaml is not None else current["definition_yaml"]
            if validate:
                try:
                    workflow_def = validate_workflow_dict(
                        yaml.safe_load(new_definition),
                        source=f"workflow:{workflow_id}",
                        validate_semantics=True,
                    )
                except yaml.YAMLError as exc:
                    raise ValueError("Invalid workflow YAML") from exc
                except WorkflowValidationError as exc:
                    raise ValueError(str(exc)) from exc
            else:
                try:
                    parsed = yaml.safe_load(new_definition)
                except yaml.YAMLError as exc:
                    raise ValueError("Invalid workflow YAML") from exc
                if not isinstance(parsed, dict):
                    raise ValueError("Workflow definition must be a YAML mapping")
            version = current["version"] + (new_definition != current["definition_yaml"])
            with self.db:
                timestamp = now()
                self.db.execute("UPDATE workflows SET name=?,description=?,definition_yaml=?,version=?,enabled=?,updated_at=? WHERE id=?", (name if name is not None else current["name"], description if description is not None else current["description"], new_definition, version, int(enabled if enabled is not None else current["enabled"]), timestamp, workflow_id))
                if version != current["version"]:
                    self.db.execute("INSERT INTO workflow_versions VALUES(?,?,?,?)", (workflow_id, version, new_definition, timestamp))
                self.event("workflow", workflow_id, "workflow.updated", {"version": version})
            return self.get_workflow(workflow_id)

    def workflow_versions(self, workflow_id: str) -> list[dict[str, Any]]:
        with self.lock:
            return [dict(row) for row in self.db.execute("SELECT * FROM workflow_versions WHERE workflow_id=? ORDER BY version", (workflow_id,))]

    def validate_workflow_definition(self, definition_yaml: str) -> dict[str, Any]:
        """Validate a workflow definition without persisting it."""
        try:
            parsed = yaml.safe_load(definition_yaml)
        except yaml.YAMLError as exc:
            raise ValueError("Invalid workflow YAML") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Workflow definition must be a YAML mapping")

        try:
            workflow_def = validate_workflow_dict(parsed, source="<validation>", validate_semantics=True)
        except WorkflowValidationError as exc:
            return {"valid": False, "errors": [str(exc)], "warnings": []}

        # Get warnings from validator
        from flowengine.workflow import WorkflowValidator
        validator = WorkflowValidator()
        result = validator.validate(workflow_def)

        return {
            "valid": result.valid,
            "errors": result.errors,
            "warnings": result.warnings,
            "node_count": len(workflow_def.nodes),
            "connection_count": len(workflow_def.connections),
            "node_types": sorted({n.type for n in workflow_def.nodes}),
        }

    def delete_workflow(self, workflow_id: str) -> bool:
        """Delete a workflow and its versions."""
        with self.lock:
            current = self.get_workflow(workflow_id)
            if current is None:
                return False
            # Check if workflow has any executions
            executions = self.db.execute("SELECT 1 FROM executions WHERE workflow_id=?", (workflow_id,)).fetchone()
            if executions:
                raise ValueError("Cannot delete workflow with existing executions")
            with self.db:
                self.db.execute("DELETE FROM workflow_versions WHERE workflow_id=?", (workflow_id,))
                self.db.execute("DELETE FROM workflows WHERE id=?", (workflow_id,))
                self.event("workflow", workflow_id, "workflow.deleted", {"name": current["name"]})
        return True

    def create_execution(self, workflow_id: str, *, trigger_type: str = "manual", trigger_data: Any = None, input_data: Any = None, execution_id: str | None = None) -> dict[str, Any]:
        execution_id = execution_id or str(uuid4())
        with self.lock:
            workflow = self.get_workflow(workflow_id)
            if workflow is None:
                raise KeyError("workflow not found")
            if not workflow["enabled"]:
                raise ValueError("workflow is disabled")
            timestamp = now()
            with self.db:
                self.db.execute("INSERT INTO executions(id,workflow_id,workflow_version,status,trigger_type,trigger_data,input_data,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)", (execution_id, workflow_id, workflow["version"], "pending", trigger_type, dump(trigger_data) if trigger_data is not None else None, dump(input_data) if input_data is not None else None, timestamp, timestamp))
                self.event("execution", execution_id, "execution.created", {"workflow_id": workflow_id, "workflow_version": workflow["version"]})
            return self.get_execution(execution_id)  # type: ignore[return-value]

    def create_execution_with_operation(
        self,
        workflow_id: str,
        *,
        trigger_type: str = "manual",
        trigger_data: Any = None,
        input_data: Any = None,
        execution_id: str | None = None,
        idempotency_key: str | None = None,
        max_attempts: int = 5,
    ) -> dict[str, Any]:
        """Atomically create a queued execution and its worker operation."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if idempotency_key is not None:
            idempotency_key = idempotency_key.strip()
            if not idempotency_key or len(idempotency_key) > 255:
                raise ValueError("idempotency_key must contain 1 to 255 characters")

        payload = {
            "workflow_id": workflow_id,
            "trigger_type": trigger_type,
            "trigger_data": trigger_data,
            "input_data": input_data if input_data is not None else {},
        }

        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                workflow = self.db.execute(
                    "SELECT * FROM workflows WHERE id=?", (workflow_id,)
                ).fetchone()
                if workflow is None:
                    raise KeyError("workflow not found")
                if idempotency_key:
                    existing_key = self.db.execute(
                        "SELECT operation_type, execution_id FROM idempotency_keys "
                        "WHERE idempotency_key=?",
                        (idempotency_key,),
                    ).fetchone()

                    if existing_key:
                        if existing_key["operation_type"] != "execute_workflow":
                            raise ValueError(
                                "idempotency key already belongs to a different operation"
                            )

                        existing_execution = self.db.execute(
                            "SELECT * FROM executions WHERE id=?",
                            (existing_key["execution_id"],),
                        ).fetchone()
                        existing_operation = self.db.execute(
                            "SELECT * FROM pending_operations "
                            "WHERE idempotency_key=?",
                            (idempotency_key,),
                        ).fetchone()

                        if (
                            existing_execution is None
                            or existing_operation is None
                            or existing_execution["workflow_id"] != workflow_id
                            or (
                                execution_id is not None
                                and existing_execution["id"] != execution_id
                            )
                            or load(existing_operation["payload"]) != payload
                        ):
                            raise ValueError(
                                "idempotency key already belongs to a different request"
                            )

                        if existing_operation["status"] not in {
                            "pending", "retry", "processing"
                        }:
                            raise ValueError(
                                "idempotency key already finalized; reconcile before reuse"
                            )

                        self.db.commit()
                        return {
                            "execution": row_dict(existing_execution),
                            "operation": dict(existing_operation),
                        }

                if not workflow["enabled"]:
                    raise ValueError("workflow is disabled")

                new_execution_id = execution_id or str(uuid4())
                operation_id = str(uuid4())
                timestamp = now()

                self.db.execute(
                    "INSERT INTO executions "
                    "(id,workflow_id,workflow_version,status,trigger_type,"
                    "trigger_data,input_data,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        new_execution_id,
                        workflow_id,
                        workflow["version"],
                        "queued",
                        trigger_type,
                        dump(trigger_data) if trigger_data is not None else None,
                        dump(input_data) if input_data is not None else None,
                        timestamp,
                        timestamp,
                    ),
                )

                if idempotency_key:
                    self.db.execute(
                        "INSERT INTO idempotency_keys "
                        "(idempotency_key,operation_type,execution_id,step_id,"
                        "status,created_at,updated_at) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (
                            idempotency_key,
                            "execute_workflow",
                            new_execution_id,
                            None,
                            "pending",
                            timestamp,
                            timestamp,
                        ),
                    )

                self.db.execute(
                    "INSERT INTO pending_operations "
                    "(id,execution_id,step_id,operation_type,payload,status,"
                    "max_attempts,next_retry_at,idempotency_key,created_at,updated_at) "
                    "VALUES(?,?,NULL,?,?,'pending',?,?,?,?,?)",
                    (
                        operation_id,
                        new_execution_id,
                        "execute_workflow",
                        dump(payload),
                        max_attempts,
                        timestamp,
                        idempotency_key,
                        timestamp,
                        timestamp,
                    ),
                )

                self.event(
                    "execution",
                    new_execution_id,
                    "execution.created",
                    {"workflow_id": workflow_id, "workflow_version": workflow["version"]},
                )
                self.event(
                    "execution",
                    new_execution_id,
                    "execution.queued",
                    {"operation_id": operation_id},
                )
                self.event(
                    "operation",
                    operation_id,
                    "operation.queued",
                    {"type": "execute_workflow"},
                )

                execution = self.db.execute(
                    "SELECT * FROM executions WHERE id=?", (new_execution_id,)
                ).fetchone()
                operation = self.db.execute(
                    "SELECT * FROM pending_operations WHERE id=?", (operation_id,)
                ).fetchone()

                self.db.commit()
                return {
                    "execution": row_dict(execution),
                    "operation": dict(operation),
                }

            except Exception:
                self.db.rollback()
                raise

    def get_execution(self, execution_id: str) -> dict[str, Any] | None:
        with self.lock:
            return row_dict(self.db.execute("SELECT * FROM executions WHERE id=?", (execution_id,)).fetchone())

    def list_executions(self, status: str | None = None, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        if limit < 1 or offset < 0:
            raise ValueError("limit must be >= 1 and offset must be >= 0")
        query, params = "SELECT * FROM executions", []
        if status:
            query += " WHERE status=?"
            params.append(status)
        query += " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?"
        params.extend((limit, offset))
        with self.lock:
            return [row_dict(row) for row in self.db.execute(query, params).fetchall()]  # type: ignore[misc]

    def set_execution_status(self, execution_id: str, status: str, *, error: str | None = None, output: Any = None) -> bool:
        if status not in {"pending", "queued", "running", "completed", "failed", "cancelled", "interrupted"}:
            raise ValueError("invalid execution status")
        timestamp = now()
        with self.lock, self.db:
            result = self.db.execute("UPDATE executions SET status=?,error=?,output_data=?,started_at=CASE WHEN ?='running' THEN COALESCE(started_at,?) ELSE started_at END,finished_at=CASE WHEN ? IN ('completed','failed','cancelled','interrupted') THEN ? ELSE finished_at END,updated_at=? WHERE id=? AND (status NOT IN ('completed','failed','cancelled','interrupted') OR status=?)", (status, error, dump(output) if output is not None else None, status, timestamp, status, timestamp, timestamp, execution_id, status))
            if result.rowcount:
                self.event("execution", execution_id, f"execution.{status}", {"error": error} if error else None)
        return result.rowcount == 1

    def resume_execution(self, execution_id: str) -> bool:
        """Resume an interrupted execution back to running state.

        This is a controlled transition allowed only for executions that were
        interrupted due to process crash/restart and whose operation is being retried.
        """
        timestamp = now()
        with self.lock, self.db:
            # Only allow transition from 'interrupted' to 'running'
            result = self.db.execute("UPDATE executions SET status='running', error=NULL, finished_at=NULL, updated_at=? WHERE id=? AND status='interrupted'", (timestamp, execution_id))
            if result.rowcount:
                self.event("execution", execution_id, "execution.resumed", None)
        return result.rowcount == 1

    def create_step(self, execution_id: str, node_id: str, node_type: str, *, status: str = "pending", input_data: Any = None, attempt: int = 1, step_id: str | None = None) -> dict[str, Any]:
        step_id = step_id or str(uuid4())
        with self.lock, self.db:
            timestamp = now() if status == "running" else None
            self.db.execute("INSERT INTO execution_steps(id,execution_id,node_id,node_type,status,input_data,attempt,started_at) VALUES(?,?,?,?,?,?,?,?)", (step_id, execution_id, node_id, node_type, status, dump(input_data) if input_data is not None else None, attempt, timestamp))
            self.event("step", step_id, "step.started" if status == "running" else "step.created", {"execution_id": execution_id, "attempt": attempt})
            row = self.db.execute("SELECT * FROM execution_steps WHERE id=?", (step_id,)).fetchone()
            return row_dict(row)  # type: ignore[return-value]

    def finish_step(self, step_id: str, status: str, *, output_data: Any = None, error: str | None = None) -> bool:
        if status not in {"pending", "running", "completed", "failed", "cancelled", "interrupted"}:
            raise ValueError("invalid step status")
        with self.lock, self.db:
            row = self.db.execute("SELECT started_at, finished_at FROM execution_steps WHERE id=?", (step_id,)).fetchone()
            if row is None or row["finished_at"] is not None:
                return False
            if status == "pending" and row["started_at"] is not None:
                return False
            if status == "running" and row["started_at"] is not None:
                return False
            timestamp = now()
            started = row["started_at"] or timestamp
            duration = max(0, int((datetime.fromisoformat(timestamp) - datetime.fromisoformat(started)).total_seconds() * 1000))
            changed = self.db.execute("UPDATE execution_steps SET status=?,output_data=?,error=?,finished_at=?,duration_ms=? WHERE id=? AND finished_at IS NULL", (status, dump(output_data) if output_data is not None else None, error, timestamp, duration, step_id))
            if changed.rowcount:
                self.event("step", step_id, "step.failed" if error else "step.completed", {"error": error} if error else None)
            return changed.rowcount == 1

    def list_steps(self, execution_id: str) -> list[dict[str, Any]]:
        with self.lock:
            return [row_dict(row) for row in self.db.execute("SELECT * FROM execution_steps WHERE execution_id=? ORDER BY rowid", (execution_id,)).fetchall()]  # type: ignore[misc]

    def enqueue(self, execution_id: str | None, operation_type: str, payload: Any, *, step_id: str | None = None, idempotency_key: str | None = None, max_attempts: int = 5) -> dict[str, Any]:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if step_id is not None and execution_id is None:
            raise ValueError("step_id requires execution_id")
        timestamp, op_id = now(), str(uuid4())
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if step_id is not None and not self.db.execute("SELECT 1 FROM execution_steps WHERE id=? AND execution_id=?", (step_id, execution_id)).fetchone():
                raise ValueError("step does not belong to execution")
            if idempotency_key:
                existing_key = self.db.execute("SELECT operation_type,execution_id,step_id FROM idempotency_keys WHERE idempotency_key=?", (idempotency_key,)).fetchone()
                if existing_key and (existing_key["operation_type"], existing_key["execution_id"], existing_key["step_id"]) != (operation_type, execution_id, step_id):
                    raise ValueError("idempotency key already belongs to a different operation")
                existing = self.db.execute("SELECT * FROM pending_operations WHERE idempotency_key=?", (idempotency_key,)).fetchone()
                if existing and existing["status"] in {"pending", "retry", "processing"}:
                    return dict(existing)
                if existing:
                    raise ValueError("idempotency key already finalized; reconcile before reuse")
                if existing_key:
                    raise ValueError("idempotency key already finalized; reconcile before reuse")
                self.db.execute("INSERT INTO idempotency_keys(idempotency_key,operation_type,execution_id,step_id,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)", (idempotency_key, operation_type, execution_id, step_id, "pending", timestamp, timestamp))
            self.db.execute("INSERT INTO pending_operations(id,execution_id,step_id,operation_type,payload,status,max_attempts,next_retry_at,idempotency_key,created_at,updated_at) VALUES(?,?,?,?,?,'pending',?,?,?,?,?)", (op_id, execution_id, step_id, operation_type, dump(payload), max_attempts, timestamp, idempotency_key, timestamp, timestamp))
            self.event("operation", op_id, "operation.queued", {"type": operation_type})
            return dict(self.db.execute("SELECT * FROM pending_operations WHERE id=?", (op_id,)).fetchone())

    def get_idempotency_key(self, idempotency_key: str) -> dict[str, Any] | None:
        """Return idempotency key record if present."""
        with self.lock:
            row = self.db.execute(
                "SELECT * FROM idempotency_keys WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            return dict(row) if row is not None else None

    @staticmethod
    def event_dispatch_idempotency_key(source: str, session: str, event_id: str) -> str:
        """Compute deterministic evtdsp-<sha256> idempotency key for event dispatch."""
        raw = f"{source}:{session}:{event_id}"
        return "evtdsp-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:48]

    def persist_event_with_operation(
        self,
        event: Any,
        *,
        session: str = "",
        deduplicate: bool = True,
        max_attempts: int = 5,
    ) -> dict[str, Any]:
        """Atomically persist an event, its dedup record, idempotency key, and dispatch_event operation.

        Uses a single BEGIN IMMEDIATE transaction under the shared DatabaseManager lock.
        On duplicate (source, session, event_id), returns the existing event and operation
        without creating duplicates or reopening finalized operations.
        """
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")

        # Ensure event tables exist before entering BEGIN IMMEDIATE (no DDL/commit inside tx)
        from flowengine.events.repositories import EventRepositories

        with self.lock:
            EventRepositories(self.db).initialize()
            self.db.execute("BEGIN IMMEDIATE")
            try:
                if deduplicate:
                    existing_dedup = self.db.execute(
                        "SELECT event_id FROM events_dedup WHERE source=? AND session=? AND event_id=?",
                        (event.source, session, event.event_id),
                    ).fetchone()
                    if existing_dedup is not None:
                        persisted_id = existing_dedup["event_id"]
                        idem_key = self.event_dispatch_idempotency_key(event.source, session, persisted_id)
                        existing_event = self.db.execute(
                            "SELECT * FROM events WHERE event_id=? AND session=?",
                            (persisted_id, session),
                        ).fetchone()
                        existing_op = self.db.execute(
                            "SELECT * FROM pending_operations WHERE idempotency_key=?",
                            (idem_key,),
                        ).fetchone()
                        self.db.commit()
                        return {
                            "event": dict(existing_event) if existing_event is not None else {"event_id": persisted_id, "session": session},
                            "operation": dict(existing_op) if existing_op is not None else None,
                            "deduplicated": True,
                        }

                timestamp = now()
                payload_json = (
                    json.dumps(event.payload, ensure_ascii=False, sort_keys=True)
                    if event.payload is not None
                    else None
                )
                metadata_json = (
                    json.dumps(event.metadata, ensure_ascii=False, sort_keys=True)
                    if event.metadata is not None
                    else None
                )

                self.db.execute(
                    "INSERT INTO events "
                    "(event_id, source, event_type, received_at, payload, metadata, correlation_id, status, created_at, session) "
                    "VALUES (?,?,?,?,?,?,?,'received',?,?)",
                    (
                        event.event_id,
                        event.source,
                        event.event_type,
                        event.received_at,
                        payload_json,
                        metadata_json,
                        event.correlation_id,
                        timestamp,
                        session,
                    ),
                )

                if deduplicate:
                    self.db.execute(
                        "INSERT INTO events_dedup (source, session, event_id, received_at) VALUES (?,?,?,?)",
                        (event.source, session, event.event_id, event.received_at),
                    )

                idem_key = self.event_dispatch_idempotency_key(event.source, session, event.event_id)
                existing_key = self.db.execute(
                    "SELECT operation_type, execution_id, step_id FROM idempotency_keys WHERE idempotency_key=?",
                    (idem_key,),
                ).fetchone()
                if existing_key is not None:
                    raise ValueError("idempotency key already exists for event dispatch")

                existing_op = self.db.execute(
                    "SELECT id FROM pending_operations WHERE idempotency_key=?",
                    (idem_key,),
                ).fetchone()
                if existing_op is not None:
                    raise ValueError("pending operation already exists for event dispatch")

                self.db.execute(
                    "INSERT INTO idempotency_keys "
                    "(idempotency_key, operation_type, execution_id, step_id, status, created_at, updated_at) "
                    "VALUES (?, 'dispatch_event', NULL, NULL, 'pending', ?, ?)",
                    (idem_key, timestamp, timestamp),
                )

                op_id = str(uuid4())
                op_payload = {
                    "event_id": event.event_id,
                    "source": event.source,
                    "session": session,
                    "event_type": event.event_type,
                }
                self.db.execute(
                    "INSERT INTO pending_operations "
                    "(id, execution_id, step_id, operation_type, payload, status, max_attempts, next_retry_at, idempotency_key, created_at, updated_at) "
                    "VALUES (?, NULL, NULL, 'dispatch_event', ?, 'pending', ?, ?, ?, ?, ?)",
                    (op_id, dump(op_payload), max_attempts, timestamp, idem_key, timestamp, timestamp),
                )

                self.event(
                    "operation",
                    op_id,
                    "operation.queued",
                    {
                        "type": "dispatch_event",
                        "event_id": event.event_id,
                        "source": event.source,
                        "session": session,
                    },
                )

                persisted_event = self.db.execute(
                    "SELECT * FROM events WHERE event_id=? AND session=?",
                    (event.event_id, session),
                ).fetchone()
                created_op = self.db.execute(
                    "SELECT * FROM pending_operations WHERE id=?",
                    (op_id,),
                ).fetchone()

                self.db.commit()
                return {
                    "event": dict(persisted_event),
                    "operation": dict(created_op),
                    "deduplicated": False,
                }
            except Exception:
                self.db.rollback()
                raise

    def reconcile_orphan_events(
        self,
        *,
        source: str = "waha",
        batch_size: int = 100,
        max_attempts: int = 5,
    ) -> dict[str, int]:
        """Reconcile events in 'received' or 'processing' that lack a dispatch_event operation.

        Runs in bounded batches under the shared DatabaseManager lock using BEGIN IMMEDIATE.
        Never reopens completed or permanently failed operations or processed events.
        """
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")

        log = logging.getLogger("flowengine.recovery")
        recovered = 0
        skipped = 0
        inconsistencies = 0

        from flowengine.events.repositories import EventRepositories

        with self.lock:
            EventRepositories(self.db).initialize()
            last_rowid = 0
            while True:
                self.db.execute("BEGIN IMMEDIATE")
                try:
                    rows = self.db.execute(
                        "SELECT rowid, event_id, source, event_type, session, status "
                        "FROM events "
                        "WHERE source=? AND status IN ('received', 'processing') AND rowid > ? "
                        "ORDER BY rowid ASC LIMIT ?",
                        (source, last_rowid, batch_size),
                    ).fetchall()
                    if not rows:
                        self.db.commit()
                        break

                    for row in rows:
                        last_rowid = row["rowid"]
                        event_id = row["event_id"]
                        ev_source = row["source"]
                        ev_session = row["session"] or ""
                        ev_type = row["event_type"]
                        idem_key = self.event_dispatch_idempotency_key(ev_source, ev_session, event_id)

                        op_row = self.db.execute(
                            "SELECT id, status, operation_type FROM pending_operations WHERE idempotency_key=?",
                            (idem_key,),
                        ).fetchone()
                        key_row = self.db.execute(
                            "SELECT operation_type, execution_id, step_id, status FROM idempotency_keys WHERE idempotency_key=?",
                            (idem_key,),
                        ).fetchone()

                        if op_row is not None:
                            if op_row["operation_type"] != "dispatch_event":
                                inconsistencies += 1
                                log.error(
                                    "Inconsistência na reconciliação de evento '%s' (session=%s): "
                                    "operação '%s' tem tipo inesperado '%s'",
                                    event_id,
                                    ev_session,
                                    op_row["id"],
                                    op_row["operation_type"],
                                )
                            elif op_row["status"] in {"pending", "retry", "processing"}:
                                skipped += 1
                            else:
                                # Operação já finalizada ('completed' ou 'failed'): não reabrir
                                inconsistencies += 1
                                log.warning(
                                    "Evento '%s' (session=%s, status=%s) possui operação '%s' já finalizada (%s); "
                                    "não será reaberta",
                                    event_id,
                                    ev_session,
                                    row["status"],
                                    op_row["id"],
                                    op_row["status"],
                                )
                            continue

                        if key_row is not None:
                            inconsistencies += 1
                            log.error(
                                "Inconsistência na reconciliação de evento '%s' (session=%s): "
                                "idempotency_key '%s' (status=%s) existe sem operação correspondente",
                                event_id,
                                ev_session,
                                idem_key,
                                key_row["status"],
                            )
                            continue

                        timestamp = now()
                        op_id = str(uuid4())
                        op_payload = {
                            "event_id": event_id,
                            "source": ev_source,
                            "session": ev_session,
                            "event_type": ev_type,
                        }
                        self.db.execute(
                            "INSERT INTO idempotency_keys "
                            "(idempotency_key, operation_type, execution_id, step_id, status, created_at, updated_at) "
                            "VALUES (?, 'dispatch_event', NULL, NULL, 'pending', ?, ?)",
                            (idem_key, timestamp, timestamp),
                        )
                        self.db.execute(
                            "INSERT INTO pending_operations "
                            "(id, execution_id, step_id, operation_type, payload, status, max_attempts, next_retry_at, idempotency_key, created_at, updated_at) "
                            "VALUES (?, NULL, NULL, 'dispatch_event', ?, 'pending', ?, ?, ?, ?, ?)",
                            (op_id, dump(op_payload), max_attempts, timestamp, idem_key, timestamp, timestamp),
                        )
                        self.event(
                            "operation",
                            op_id,
                            "operation.recovered",
                            {
                                "type": "dispatch_event",
                                "event_id": event_id,
                                "source": ev_source,
                                "session": ev_session,
                            },
                        )
                        recovered += 1

                    self.db.commit()
                except Exception:
                    self.db.rollback()
                    raise

        if recovered or inconsistencies:
            log.info(
                "Reconciliação de eventos órfãos (%s): recovered=%d, skipped=%d, inconsistencies=%d",
                source,
                recovered,
                skipped,
                inconsistencies,
            )
        return {"recovered": recovered, "skipped": skipped, "inconsistencies": inconsistencies}

    def claim_operation(self, worker_id: str, *, lease_seconds: int = 60) -> dict[str, Any] | None:
        timestamp = datetime.now(timezone.utc)
        if lease_seconds < 1:
            raise ValueError("lease_seconds must be >= 1")
        now_text = timestamp.isoformat(timespec="milliseconds")
        lease = (timestamp + timedelta(seconds=lease_seconds)).isoformat(timespec="milliseconds")
        with self.lock, self.db:
            row = self.db.execute("SELECT * FROM pending_operations WHERE attempts < max_attempts AND next_retry_at <= ? AND (status IN ('pending','retry') OR (status='processing' AND lease_until <= ?)) ORDER BY next_retry_at,created_at LIMIT 1", (now_text, now_text)).fetchone()
            if row is None:
                return None
            updated = self.db.execute("UPDATE pending_operations SET status='processing',attempts=attempts+1,lease_until=?,lease_owner=?,updated_at=? WHERE id=? AND (status IN ('pending','retry') OR lease_until<=?)", (lease, worker_id, now_text, row["id"], now_text))
            if updated.rowcount != 1:
                return None
            self.event("operation", row["id"], "operation.claimed", {"worker": worker_id, "attempt": row["attempts"] + 1})
            return dict(self.db.execute("SELECT * FROM pending_operations WHERE id=?", (row["id"],)).fetchone())

    def finish_operation(self, operation_id: str, *, error: str | None = None, initial_delay: int = 2, max_delay: int = 300, backoff_multiplier: int = 2, non_retryable: bool = False) -> str:
        """Finalize an operation and return its new status ('completed', 'retry', or 'failed')."""
        if initial_delay < 1 or max_delay < 1 or backoff_multiplier < 1:
            raise ValueError("retry delays and multiplier must be >= 1")
        with self.lock:
            row = self.db.execute("SELECT * FROM pending_operations WHERE id=?", (operation_id,)).fetchone()
            if row is None or row["status"] != "processing" or row["lease_until"] is None:
                return "not_found"
            timestamp = now()
            if error and not non_retryable and row["attempts"] < row["max_attempts"]:
                delay = min(max_delay, initial_delay * (backoff_multiplier ** max(0, row["attempts"] - 1)))
                status, retry_at = "retry", (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat(timespec="milliseconds")
            else:
                status, retry_at = ("failed" if error else "completed"), timestamp
            with self.db:
                changed = self.db.execute("UPDATE pending_operations SET status=?,next_retry_at=?,lease_until=NULL,lease_owner=NULL,last_error=?,updated_at=? WHERE id=? AND status='processing' AND lease_owner=? AND lease_until=?", (status, retry_at, error, timestamp, operation_id, row["lease_owner"], row["lease_until"]))
                if changed.rowcount != 1:
                    return "not_found"
                if row["idempotency_key"]:
                    self.db.execute("UPDATE idempotency_keys SET status=?,result_reference=?,updated_at=? WHERE idempotency_key=?", (status, operation_id if status == "completed" else None, timestamp, row["idempotency_key"]))
                self.event("operation", operation_id, "operation.retry" if status == "retry" else f"operation.{status}", {"attempt": row["attempts"], "error": error} if error else {"attempt": row["attempts"]})
            return status

    def release_lease(self, operation_id: str, worker_id: str | None = None) -> bool:
        """Release a processing lease back to pending/retry without counting as a failure."""
        timestamp = now()
        with self.lock, self.db:
            query = "UPDATE pending_operations SET status='retry',lease_until=NULL,lease_owner=NULL,next_retry_at=?,updated_at=? WHERE id=? AND status='processing'"
            params: list[Any] = [timestamp, timestamp, operation_id]
            if worker_id is not None:
                query += " AND lease_owner=?"
                params.append(worker_id)
            changed = self.db.execute(query, params)
            if changed.rowcount:
                self.event("operation", operation_id, "operation.lease_released", {"worker": worker_id} if worker_id else None)
            return changed.rowcount == 1

    def list_operations(self, status: str | None = None, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        if limit < 1 or offset < 0:
            raise ValueError("limit must be >= 1 and offset must be >= 0")
        query, params = "SELECT * FROM pending_operations", []
        if status:
            query += " WHERE status=?"
            params.append(status)
        query += " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?"
        params.extend((limit, offset))
        with self.lock:
            return [dict(row) for row in self.db.execute(query, params).fetchall()]

    def events(self, entity_type: str | None = None, entity_id: str | None = None) -> list[dict[str, Any]]:
        query, params = "SELECT * FROM event_log", []
        clauses = []
        if entity_type:
            clauses.append("entity_type=?"); params.append(entity_type)
        if entity_id:
            clauses.append("entity_id=?"); params.append(entity_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        with self.lock:
            return [row_dict(row) for row in self.db.execute(query + " ORDER BY id", params).fetchall()]  # type: ignore[misc]

    def recover(self, *, force: bool = False) -> dict[str, int]:
        """Recover running execution records and operations with expired leases only."""
        timestamp = now()
        with self.lock, self.db:
            executions = self.db.execute("UPDATE executions SET status='interrupted',error=COALESCE(error,'Process restarted while running'),finished_at=?,updated_at=? WHERE status='running'", (timestamp, timestamp)).rowcount
            steps = self.db.execute("UPDATE execution_steps SET status='interrupted',error=COALESCE(error,'Process restarted while running'),finished_at=? WHERE status='running'", (timestamp,)).rowcount
            leases = self.db.execute("UPDATE pending_operations SET status='retry',lease_until=NULL,lease_owner=NULL,next_retry_at=?,updated_at=? WHERE status='processing' AND (lease_until<=? OR (?=1 AND lease_owner IS NOT NULL)) AND attempts < max_attempts", (timestamp, timestamp, timestamp, int(force))).rowcount
            failed = self.db.execute("UPDATE pending_operations SET status='failed',lease_until=NULL,lease_owner=NULL,last_error=COALESCE(last_error,'Attempt limit reached during recovery'),updated_at=? WHERE status='processing' AND (lease_until<=? OR (?=1 AND lease_owner IS NOT NULL)) AND attempts >= max_attempts", (timestamp, timestamp, int(force))).rowcount
            # Synchronize execution status: operations set to "failed" during recovery
            # should also set corresponding executions to "failed"
            if failed > 0:
                exec_ids = [row[0] for row in self.db.execute("SELECT DISTINCT execution_id FROM pending_operations WHERE execution_id IS NOT NULL AND status='failed' AND attempts >= max_attempts").fetchall()]
                for eid in exec_ids:
                    try:
                        self.set_execution_status(eid, "failed", error="Attempt limit reached during recovery")
                    except Exception:
                        pass
            if executions or steps or leases or failed:
                self.event("system", "recovery", "recovery.completed", {"executions": executions, "steps": steps, "operations_retry": leases, "operations_failed": failed})
            return {"executions_interrupted": executions, "steps_interrupted": steps, "operations_retry": leases, "operations_failed": failed}

    def summary(self) -> dict[str, int]:
        with self.lock:
            return {
                "workflows": self.db.execute("SELECT count(*) FROM workflows").fetchone()[0],
                "executions": self.db.execute("SELECT count(*) FROM executions").fetchone()[0],
                "running": self.db.execute("SELECT count(*) FROM executions WHERE status='running'").fetchone()[0],
                "completed": self.db.execute("SELECT count(*) FROM executions WHERE status='completed'").fetchone()[0],
                "failed": self.db.execute("SELECT count(*) FROM executions WHERE status='failed'").fetchone()[0],
                "operations_pending": self.db.execute("SELECT count(*) FROM pending_operations WHERE status IN ('pending','retry')").fetchone()[0],
                "operations_processing": self.db.execute("SELECT count(*) FROM pending_operations WHERE status='processing'").fetchone()[0],
            }
