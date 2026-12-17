from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from flowengine.nodes.interface import NodeExecutionResult, NodeInterface
from flowengine.nodes.registry import NodeRegistry, get_node_registry
from flowengine.runtime.execution_context import ExecutionContext, create_execution_context
from flowengine.runtime.graph import WorkflowGraph
from flowengine.workflow.models import WorkflowDefinition, WorkflowNode
from flowengine.workflow.validator import WorkflowValidator


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass(slots=True)
class StepExecutionRecord:
    """Execution record for a single workflow node/step."""

    node_id: str
    node_type: str
    status: str = "pending"  # pending | running | completed | failed | skipped | cancelled
    input_data: dict[str, Any] = field(default_factory=dict)
    output_data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int = 0


@dataclass(slots=True)
class ExecutionResult:
    """Result of a complete workflow execution."""

    execution_id: str
    workflow_id: str
    status: str  # completed | failed | cancelled
    outputs: dict[str, Any]
    variables: dict[str, Any]
    steps: dict[str, StepExecutionRecord]
    execution_order: list[str]
    context: ExecutionContext
    error: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int = 0


class WorkflowEngine:
    """
    Modular workflow execution engine.

    Interprets WorkflowDefinition DAGs, resolves dependencies in topological order,
    executes registered nodes exclusively via NodeInterface and NodeRegistry,
    and transports data between steps through ExecutionContext.
    """

    def __init__(
        self,
        registry: NodeRegistry | None = None,
        validator: WorkflowValidator | None = None,
    ) -> None:
        self._registry = registry
        self._validator = validator

    @property
    def registry(self) -> NodeRegistry:
        return self._registry if self._registry is not None else get_node_registry()

    def _get_validator(self) -> WorkflowValidator:
        if self._validator is not None:
            return self._validator
        allowed = set(self.registry.list_known()) | set(self.registry.list_registered())
        return WorkflowValidator(allowed_node_types=allowed, check_implementations=False)

    def _preflight(
        self,
        workflow: WorkflowDefinition,
        context: ExecutionContext,
    ) -> tuple[WorkflowGraph | None, str | None]:
        """Validate workflow graph and node implementations before execution."""
        validation = self._get_validator().validate(workflow)
        if not validation.valid:
            return None, f"Workflow validation failed: {'; '.join(validation.errors)}"

        node_types = sorted({node.type for node in workflow.nodes})
        missing = [
            t
            for t in node_types
            if not self.registry.has_implementation(t) and self.registry.is_known_type(t)
        ]
        unknown = [
            t
            for t in node_types
            if not self.registry.has_implementation(t) and not self.registry.is_known_type(t)
        ]
        if unknown:
            return None, f"Unknown node type(s): {', '.join(unknown)}"
        if missing:
            return None, f"Unimplemented node type(s): {', '.join(missing)}"

        try:
            graph = WorkflowGraph(workflow)
        except Exception as exc:
            return None, f"Failed to build execution graph: {exc}"

        return graph, None

    def _resolve_node_inputs(
        self,
        node_id: str,
        graph: WorkflowGraph,
        active_edges: dict[tuple[str, str], dict[str, Any]],
        context: ExecutionContext,
    ) -> dict[str, Any]:
        """Build input dictionary for a node from active incoming edges or workflow input."""
        incoming = graph.incoming_edges(node_id)
        if not incoming:
            return {"input_data": dict(context.input_data)}

        merged: dict[str, Any] = {}
        has_dict_payload = False
        last_payload: Any = None

        for edge in incoming:
            key = (edge.from_node, edge.to_node)
            if key not in active_edges:
                continue
            payload = active_edges[key]
            if isinstance(payload, dict):
                merged.update(payload)
                has_dict_payload = True
            else:
                last_payload = payload

        if has_dict_payload:
            return {"input_data": merged}
        if last_payload is not None:
            return {"input_data": last_payload}
        return {"input_data": dict(context.input_data)}

    @staticmethod
    def _extract_edge_payload(
        result: NodeExecutionResult,
        node_inputs: dict[str, Any],
    ) -> Any:
        """Extract data payload to transport along outgoing edges."""
        if "output_data" in result.output_data:
            return result.output_data["output_data"]
        if "input_data" in node_inputs:
            return node_inputs["input_data"]
        return dict(result.output_data)

    @staticmethod
    def _activate_outgoing_edges(
        node_id: str,
        graph: WorkflowGraph,
        result: NodeExecutionResult,
        payload: Any,
        active_edges: dict[tuple[str, str], Any],
    ) -> None:
        """Activate outgoing edges based on node result and optional edge conditions."""
        next_branches = (
            {str(b).strip().lower() for b in result.next_nodes}
            if result.next_nodes is not None
            else None
        )
        for edge in graph.outgoing_edges(node_id):
            if edge.condition is None:
                active_edges[(edge.from_node, edge.to_node)] = payload
                continue

            cond_norm = edge.condition.strip().lower()
            if next_branches is not None:
                if cond_norm in next_branches:
                    active_edges[(edge.from_node, edge.to_node)] = payload
            else:
                branch_val = result.output_data.get("branch")
                if branch_val is not None and str(branch_val).strip().lower() == cond_norm:
                    active_edges[(edge.from_node, edge.to_node)] = payload

    @staticmethod
    def _has_active_incoming(
        node_id: str,
        graph: WorkflowGraph,
        active_edges: dict[tuple[str, str], Any],
    ) -> bool:
        """Return True if node is a start node or has at least one active incoming edge."""
        incoming = graph.incoming_edges(node_id)
        if not incoming:
            return True
        return any((edge.from_node, edge.to_node) in active_edges for edge in incoming)

    def _prepare_node(
        self,
        node: WorkflowNode,
    ) -> tuple[NodeInterface, Any]:
        """Resolve node implementation from registry and validate its config."""
        impl = self.registry.get(node.type)
        if impl is None:
            if self.registry.is_known_type(node.type):
                raise RuntimeError(
                    f"Node type '{node.type}' is known in schema but has no executable implementation"
                )
            raise RuntimeError(f"Node type '{node.type}' is not registered")
        raw_config = node.config.model_dump() if hasattr(node.config, "model_dump") else dict(node.config)
        validated_config = impl.validate_config(raw_config)
        return impl, validated_config

    def _finalize_result(
        self,
        context: ExecutionContext,
        steps: dict[str, StepExecutionRecord],
        order: list[str],
        start_mono: float,
    ) -> ExecutionResult:
        duration_ms = max(0, int((time.monotonic() - start_mono) * 1000))
        return ExecutionResult(
            execution_id=context.execution_id,
            workflow_id=context.workflow_id,
            status=context.status,
            outputs=context.get_outputs(),
            variables=context.get_variables(),
            steps=steps,
            execution_order=order,
            context=context,
            error=context.error,
            started_at=context.started_at,
            finished_at=context.finished_at,
            duration_ms=duration_ms,
        )

    def execute_sync(
        self,
        workflow: WorkflowDefinition,
        input_data: dict[str, Any] | None = None,
        *,
        context: ExecutionContext | None = None,
        execution_id: str | None = None,
        cancel_event: threading.Event | None = None,
    ) -> ExecutionResult:
        """Execute a workflow synchronously."""
        start_mono = time.monotonic()
        ctx = context or create_execution_context(
            workflow,
            dict(input_data or {}),
            execution_id=execution_id,
        )
        steps: dict[str, StepExecutionRecord] = {
            node.id: StepExecutionRecord(node_id=node.id, node_type=node.type)
            for node in workflow.nodes
        }

        graph, preflight_error = self._preflight(workflow, ctx)
        if preflight_error is not None or graph is None:
            ctx.set_error(preflight_error or "Preflight failed")
            return self._finalize_result(ctx, steps, [], start_mono)

        topo_order = graph.topological_order()
        executed_order: list[str] = []
        active_edges: dict[tuple[str, str], Any] = {}
        ctx.set_status("running")

        for idx, node_id in enumerate(topo_order):
            if cancel_event is not None and cancel_event.is_set():
                for rem_id in topo_order[idx:]:
                    if steps[rem_id].status == "pending":
                        steps[rem_id].status = "cancelled"
                ctx.set_status("cancelled")
                return self._finalize_result(ctx, steps, executed_order, start_mono)

            node = graph.get_node(node_id)
            step = steps[node_id]

            if not self._has_active_incoming(node_id, graph, active_edges):
                step.status = "skipped"
                step.started_at = _utc_now()
                step.finished_at = step.started_at
                executed_order.append(node_id)
                continue

            node_inputs = self._resolve_node_inputs(node_id, graph, active_edges, ctx)
            step.input_data = dict(node_inputs)
            step.status = "running"
            step.started_at = _utc_now()
            step_mono = time.monotonic()

            try:
                impl, validated_config = self._prepare_node(node)
                validated_inputs = impl.validate_inputs(node_inputs)
                node_result = impl.execute_sync(validated_config, validated_inputs, ctx)
            except Exception as exc:
                node_result = NodeExecutionResult(
                    status="failed",
                    output_data={},
                    error=f"Node '{node_id}' ({node.type}): {type(exc).__name__}: {exc}",
                )

            step.duration_ms = max(0, int((time.monotonic() - step_mono) * 1000))
            step.finished_at = _utc_now()

            if node_result.status == "cancelled":
                step.status = "cancelled"
                step.error = node_result.error
                for rem_id in topo_order[idx + 1 :]:
                    if steps[rem_id].status == "pending":
                        steps[rem_id].status = "cancelled"
                ctx.set_status("cancelled")
                return self._finalize_result(ctx, steps, executed_order, start_mono)

            if node_result.status == "failed":
                step.status = "failed"
                step.error = node_result.error or f"Node '{node_id}' failed"
                executed_order.append(node_id)
                if not workflow.execution.continue_on_error:
                    for rem_id in topo_order[idx + 1 :]:
                        if steps[rem_id].status == "pending":
                            steps[rem_id].status = "cancelled"
                    ctx.set_error(step.error)
                    return self._finalize_result(ctx, steps, executed_order, start_mono)
                payload = self._extract_edge_payload(node_result, node_inputs)
                self._activate_outgoing_edges(node_id, graph, node_result, payload, active_edges)
                continue

            step.status = "completed"
            step.output_data = dict(node_result.output_data)
            ctx.set_node_result(node_id, dict(node_result.output_data))
            executed_order.append(node_id)

            payload = self._extract_edge_payload(node_result, node_inputs)
            self._activate_outgoing_edges(node_id, graph, node_result, payload, active_edges)

        ctx.set_status("completed")
        return self._finalize_result(ctx, steps, executed_order, start_mono)

    async def execute_async(
        self,
        workflow: WorkflowDefinition,
        input_data: dict[str, Any] | None = None,
        *,
        context: ExecutionContext | None = None,
        execution_id: str | None = None,
        cancel_event: asyncio.Event | threading.Event | None = None,
    ) -> ExecutionResult:
        """Execute a workflow asynchronously."""
        start_mono = time.monotonic()
        ctx = context or create_execution_context(
            workflow,
            dict(input_data or {}),
            execution_id=execution_id,
        )
        steps: dict[str, StepExecutionRecord] = {
            node.id: StepExecutionRecord(node_id=node.id, node_type=node.type)
            for node in workflow.nodes
        }

        graph, preflight_error = self._preflight(workflow, ctx)
        if preflight_error is not None or graph is None:
            ctx.set_error(preflight_error or "Preflight failed")
            return self._finalize_result(ctx, steps, [], start_mono)

        topo_order = graph.topological_order()
        executed_order: list[str] = []
        active_edges: dict[tuple[str, str], Any] = {}
        ctx.set_status("running")

        for idx, node_id in enumerate(topo_order):
            if cancel_event is not None and cancel_event.is_set():
                for rem_id in topo_order[idx:]:
                    if steps[rem_id].status == "pending":
                        steps[rem_id].status = "cancelled"
                ctx.set_status("cancelled")
                return self._finalize_result(ctx, steps, executed_order, start_mono)

            node = graph.get_node(node_id)
            step = steps[node_id]

            if not self._has_active_incoming(node_id, graph, active_edges):
                step.status = "skipped"
                step.started_at = _utc_now()
                step.finished_at = step.started_at
                executed_order.append(node_id)
                continue

            node_inputs = self._resolve_node_inputs(node_id, graph, active_edges, ctx)
            step.input_data = dict(node_inputs)
            step.status = "running"
            step.started_at = _utc_now()
            step_mono = time.monotonic()

            try:
                impl, validated_config = self._prepare_node(node)
                validated_inputs = impl.validate_inputs(node_inputs)
                node_result = await impl.execute_async(validated_config, validated_inputs, ctx)
            except asyncio.CancelledError:
                step.duration_ms = max(0, int((time.monotonic() - step_mono) * 1000))
                step.finished_at = _utc_now()
                step.status = "cancelled"
                for rem_id in topo_order[idx + 1 :]:
                    if steps[rem_id].status == "pending":
                        steps[rem_id].status = "cancelled"
                ctx.set_status("cancelled")
                raise
            except Exception as exc:
                node_result = NodeExecutionResult(
                    status="failed",
                    output_data={},
                    error=f"Node '{node_id}' ({node.type}): {type(exc).__name__}: {exc}",
                )

            step.duration_ms = max(0, int((time.monotonic() - step_mono) * 1000))
            step.finished_at = _utc_now()

            if node_result.status == "cancelled":
                step.status = "cancelled"
                step.error = node_result.error
                for rem_id in topo_order[idx + 1 :]:
                    if steps[rem_id].status == "pending":
                        steps[rem_id].status = "cancelled"
                ctx.set_status("cancelled")
                return self._finalize_result(ctx, steps, executed_order, start_mono)

            if node_result.status == "failed":
                step.status = "failed"
                step.error = node_result.error or f"Node '{node_id}' failed"
                executed_order.append(node_id)
                if not workflow.execution.continue_on_error:
                    for rem_id in topo_order[idx + 1 :]:
                        if steps[rem_id].status == "pending":
                            steps[rem_id].status = "cancelled"
                    ctx.set_error(step.error)
                    return self._finalize_result(ctx, steps, executed_order, start_mono)
                payload = self._extract_edge_payload(node_result, node_inputs)
                self._activate_outgoing_edges(node_id, graph, node_result, payload, active_edges)
                continue

            step.status = "completed"
            step.output_data = dict(node_result.output_data)
            ctx.set_node_result(node_id, dict(node_result.output_data))
            executed_order.append(node_id)

            payload = self._extract_edge_payload(node_result, node_inputs)
            self._activate_outgoing_edges(node_id, graph, node_result, payload, active_edges)

        ctx.set_status("completed")
        return self._finalize_result(ctx, steps, executed_order, start_mono)
