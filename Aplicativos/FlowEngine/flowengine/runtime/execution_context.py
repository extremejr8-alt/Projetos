from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, TYPE_CHECKING
from uuid import uuid4

from flowengine.workflow.models import WorkflowDefinition

if TYPE_CHECKING:
    from flowengine.integrations.http import HTTPClient
    from flowengine.integrations.idempotency import IdempotencyManager


@dataclass(slots=True)
class ExecutionContext:
    """
    Isolated execution context for a single workflow execution.

    Each workflow execution gets its own context instance, ensuring
    complete isolation between concurrent executions.
    """

    execution_id: str
    workflow_id: str
    workflow_version: int
    workflow_definition: WorkflowDefinition
    input_data: dict[str, Any]
    variables: dict[str, Any] = field(default_factory=dict)
    node_results: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    status: str = "pending"
    error: str | None = None
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="milliseconds"))
    finished_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    http_client: "HTTPClient | None" = field(default=None, repr=False, compare=False)
    idempotency_manager: "IdempotencyManager | None" = field(default=None, repr=False, compare=False)
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Initialize derived fields after creation."""
        if not self.execution_id:
            self.execution_id = str(uuid4())
        if not self.variables:
            self.variables = {}
        if not self.node_results:
            self.node_results = {}
        if not self.outputs:
            self.outputs = {}
        if not self.metadata:
            self.metadata = {}

    def set_variable(self, key: str, value: Any) -> None:
        """Set a variable in the execution context (thread-safe)."""
        with self._lock:
            self.variables[key] = value

    def get_variable(self, key: str, default: Any = None) -> Any:
        """Get a variable from the execution context (thread-safe)."""
        with self._lock:
            return self.variables.get(key, default)

    def get_variables(self) -> dict[str, Any]:
        """Get a copy of all variables (thread-safe)."""
        with self._lock:
            return dict(self.variables)

    def set_node_result(self, node_id: str, result: Any) -> None:
        """Store the result of a node execution (thread-safe)."""
        with self._lock:
            self.node_results[node_id] = result

    def get_node_result(self, node_id: str, default: Any = None) -> Any:
        """Get the result of a node execution (thread-safe)."""
        with self._lock:
            return self.node_results.get(node_id, default)

    def get_node_results(self) -> dict[str, Any]:
        """Get a copy of all node results (thread-safe)."""
        with self._lock:
            return dict(self.node_results)

    def set_output(self, key: str, value: Any) -> None:
        """Set an output value (thread-safe)."""
        with self._lock:
            self.outputs[key] = value

    def get_output(self, key: str, default: Any = None) -> Any:
        """Get an output value (thread-safe)."""
        with self._lock:
            return self.outputs.get(key, default)

    def get_outputs(self) -> dict[str, Any]:
        """Get a copy of all outputs (thread-safe)."""
        with self._lock:
            return dict(self.outputs)

    def set_status(self, status: str) -> None:
        """Update execution status (thread-safe)."""
        with self._lock:
            valid_statuses = {"pending", "queued", "running", "completed", "failed", "cancelled", "interrupted"}
            if status not in valid_statuses:
                raise ValueError(f"Invalid status: {status}. Must be one of {valid_statuses}")
            self.status = status
            if status in ("completed", "failed", "cancelled", "interrupted"):
                self.finished_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")

    def set_error(self, error: str) -> None:
        """Set execution error and mark as failed (thread-safe)."""
        with self._lock:
            self.error = error
            self.status = "failed"
            self.finished_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")

    def add_metadata(self, key: str, value: Any) -> None:
        """Add metadata to the execution context (thread-safe)."""
        with self._lock:
            self.metadata[key] = value

    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Get metadata from the execution context (thread-safe)."""
        with self._lock:
            return self.metadata.get(key, default)

    def set_http_client(self, client: "HTTPClient") -> None:
        """Set the HTTP client for this execution context (thread-safe)."""
        with self._lock:
            self.http_client = client

    def get_http_client(self) -> "HTTPClient | None":
        """Get the HTTP client from this execution context (thread-safe)."""
        with self._lock:
            return self.http_client

    def set_idempotency_manager(self, manager: "IdempotencyManager") -> None:
        """Set the idempotency manager for this execution context (thread-safe)."""
        with self._lock:
            self.idempotency_manager = manager

    def get_idempotency_manager(self) -> "IdempotencyManager | None":
        """Get the idempotency manager from this execution context (thread-safe)."""
        with self._lock:
            return self.idempotency_manager

    def to_dict(self) -> dict[str, Any]:
        """Serialize context to dictionary for persistence (thread-safe)."""
        with self._lock:
            return {
                "execution_id": self.execution_id,
                "workflow_id": self.workflow_id,
                "workflow_version": self.workflow_version,
                "input_data": self.input_data,
                "variables": self.variables,
                "node_results": self.node_results,
                "outputs": self.outputs,
                "status": self.status,
                "error": self.error,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "metadata": self.metadata,
            }

    @classmethod
    def from_dict(cls, data: dict[str, Any], workflow_definition: WorkflowDefinition) -> "ExecutionContext":
        """Deserialize context from dictionary."""
        return cls(
            execution_id=data["execution_id"],
            workflow_id=data["workflow_id"],
            workflow_version=data["workflow_version"],
            workflow_definition=workflow_definition,
            input_data=data.get("input_data", {}),
            variables=data.get("variables", {}),
            node_results=data.get("node_results", {}),
            outputs=data.get("outputs", {}),
            status=data.get("status", "pending"),
            error=data.get("error"),
            started_at=data.get("started_at", datetime.now(timezone.utc).isoformat(timespec="milliseconds")),
            finished_at=data.get("finished_at"),
            metadata=data.get("metadata", {}),
        )

    def to_json(self) -> str:
        """Serialize context to JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False)

    @classmethod
    def from_json(cls, json_str: str, workflow_definition: WorkflowDefinition) -> "ExecutionContext":
        """Deserialize context from JSON string."""
        return cls.from_dict(json.loads(json_str), workflow_definition)


def create_execution_context(
    workflow_definition: WorkflowDefinition,
    input_data: dict[str, Any],
    execution_id: str | None = None,
) -> ExecutionContext:
    """
    Factory function to create a new execution context.

    Args:
        workflow_definition: The workflow definition to execute.
        input_data: Input data for the workflow execution.
        execution_id: Optional execution ID (generated if not provided).

    Returns:
        A new ExecutionContext instance.
    """
    return ExecutionContext(
        execution_id=execution_id or str(uuid4()),
        workflow_id=workflow_definition.id,
        workflow_version=workflow_definition.format_version,
        workflow_definition=workflow_definition,
        input_data=input_data,
    )