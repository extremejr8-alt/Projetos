from __future__ import annotations

from typing import Any

from flowengine.workflow.exceptions import WorkflowValidationError
from flowengine.workflow.models import WorkflowDefinition, WorkflowNode, get_valid_node_types


def _get_node_registry():
    """Lazy import to avoid circular dependency."""
    from flowengine.nodes.registry import get_node_registry
    return get_node_registry()


class ValidationResult:
    """Result of workflow validation."""

    def __init__(self, valid: bool, errors: list[str] | None = None, warnings: list[str] | None = None):
        self.valid = valid
        self.errors = errors or []
        self.warnings = warnings or []

    def __bool__(self) -> bool:
        return self.valid

    def add_error(self, error: str) -> None:
        self.valid = False
        self.errors.append(error)

    def add_warning(self, warning: str) -> None:
        self.warnings.append(warning)

    def merge(self, other: "ValidationResult") -> None:
        if not other.valid:
            self.valid = False
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)


class WorkflowValidator:
    """
    Validates workflow definitions against a set of rules.

    This validator performs structural and semantic validation
    beyond what Pydantic models enforce.

    Integrates with NodeRegistry to distinguish between:
    - Declared types (in workflow schema/YAML)
    - Known types (registered in schema)
    - Available types (have executable implementation registered)
    """

    def __init__(
        self,
        *,
        allowed_node_types: set[str] | None = None,
        max_nodes: int = 1000,
        max_connections: int = 2000,
        max_depth: int = 100,
        check_implementations: bool = False,
    ):
        self.allowed_node_types = allowed_node_types or get_valid_node_types()
        self.max_nodes = max_nodes
        self.max_connections = max_connections
        self.max_depth = max_depth
        self.check_implementations = check_implementations
        self._node_registry = None  # Lazy initialization

    def validate(self, workflow: WorkflowDefinition) -> ValidationResult:
        """
        Validate a workflow definition.

        Args:
            workflow: The workflow definition to validate.

        Returns:
            ValidationResult with errors and warnings.
        """
        result = ValidationResult(valid=True)

        # Run all validation checks
        self._validate_node_count(workflow, result)
        self._validate_connection_count(workflow, result)
        self._validate_node_types(workflow, result)
        self._validate_node_implementations(workflow, result)
        self._validate_connection_references(workflow, result)
        self._validate_acyclic(workflow, result)
        self._validate_start_end_nodes(workflow, result)
        self._validate_graph_depth(workflow, result)
        self._validate_inputs_outputs(workflow, result)

        return result

    def _validate_node_count(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        if len(workflow.nodes) > self.max_nodes:
            result.add_error(f"Workflow exceeds maximum node count: {len(workflow.nodes)} > {self.max_nodes}")

    def _validate_connection_count(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        if len(workflow.connections) > self.max_connections:
            result.add_error(f"Workflow exceeds maximum connection count: {len(workflow.connections)} > {self.max_connections}")

    def _validate_node_types(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        """Validate that all node types are known (declared in schema)."""
        for node in workflow.nodes:
            if node.type not in self.allowed_node_types:
                result.add_error(f"Node '{node.id}' has unknown type '{node.type}'")

    def _validate_node_implementations(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        """
        Validate that all node types have executable implementations registered.

        This check is performed when check_implementations is True.
        Adds warnings for types that are known but not executable.
        """
        if not self.check_implementations:
            return

        registry = _get_node_registry()
        compatibility = registry.check_workflow_compatibility(
            [node.type for node in workflow.nodes]
        )

        # Errors for completely unknown types (not in schema)
        for unknown_type in compatibility["unknown_types"]:
            result.add_error(f"Unknown node type '{unknown_type}' (not declared in schema)")

        # Warnings for known types without implementations
        for missing_type in compatibility["missing_implementations"]:
            result.add_warning(
                f"Node type '{missing_type}' is declared in schema but has no executable implementation. "
                f"Workflow will not be executable until implementation is registered."
            )

        # Info about available types
        if compatibility["available_types"]:
            result.add_warning(
                f"Executable node types: {', '.join(sorted(compatibility['available_types']))}"
            )

    def _validate_connection_references(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        node_ids = {node.id for node in workflow.nodes}
        for conn in workflow.connections:
            if conn.from_node not in node_ids:
                result.add_error(f"Connection from '{conn.from_node}' references non-existent node")
            if conn.to_node not in node_ids:
                result.add_error(f"Connection to '{conn.to_node}' references non-existent node")

    def _validate_acyclic(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        """Check for cycles in the workflow graph."""
        node_ids = {node.id for node in workflow.nodes}
        adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
        for conn in workflow.connections:
            if conn.from_node in node_ids and conn.to_node in node_ids:
                adj[conn.from_node].append(conn.to_node)

        WHITE, GRAY, BLACK = 0, 1, 2
        color: dict[str, int] = {nid: WHITE for nid in node_ids}
        path: list[str] = []

        def dfs(node_id: str) -> str | None:
            color[node_id] = GRAY
            path.append(node_id)
            for neighbor in adj.get(node_id, []):
                if color[neighbor] == WHITE:
                    cycle_result = dfs(neighbor)
                    if cycle_result:
                        return cycle_result
                elif color[neighbor] == GRAY:
                    cycle_start = path.index(neighbor)
                    cycle = path[cycle_start:] + [neighbor]
                    return f"Circular dependency detected: {' -> '.join(cycle)}"
            color[node_id] = BLACK
            path.pop()
            return None

        for node_id in node_ids:
            if color[node_id] == WHITE:
                cycle_result = dfs(node_id)
                if cycle_result:
                    result.add_error(cycle_result)
                    return

    def _validate_start_end_nodes(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        """Validate that workflow has proper start/end structure."""
        node_ids = {node.id for node in workflow.nodes}
        has_incoming: set[str] = set()
        has_outgoing: set[str] = set()

        for conn in workflow.connections:
            if conn.to_node in node_ids:
                has_incoming.add(conn.to_node)
            if conn.from_node in node_ids:
                has_outgoing.add(conn.from_node)

        start_nodes = node_ids - has_incoming
        end_nodes = node_ids - has_outgoing

        if not start_nodes:
            result.add_warning("Workflow has no start nodes (nodes with no incoming connections)")

        if not end_nodes:
            result.add_warning("Workflow has no end nodes (nodes with no outgoing connections)")

        # Check for explicit start/end node types
        start_types = {n.id for n in workflow.nodes if n.type == "core.start"}
        end_types = {n.id for n in workflow.nodes if n.type == "core.end"}

        if start_types and not start_types.issubset(start_nodes):
            result.add_warning("core.start nodes should have no incoming connections")

        if end_types and not end_types.issubset(end_nodes):
            result.add_warning("core.end nodes should have no outgoing connections")

    def _validate_graph_depth(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        """Validate the maximum depth of the workflow graph."""
        node_ids = {node.id for node in workflow.nodes}
        adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
        for conn in workflow.connections:
            if conn.from_node in node_ids and conn.to_node in node_ids:
                adj[conn.from_node].append(conn.to_node)

        # Find start nodes (no incoming edges)
        has_incoming: set[str] = set()
        for conn in workflow.connections:
            if conn.to_node in node_ids:
                has_incoming.add(conn.to_node)
        start_nodes = node_ids - has_incoming

        if not start_nodes:
            # If no clear start, check from all nodes
            start_nodes = node_ids

        # BFS to find max depth
        max_depth = 0
        for start in start_nodes:
            from collections import deque
            queue = deque([(start, 0)])
            visited: dict[str, int] = {}

            while queue:
                current, depth = queue.popleft()
                if current in visited and visited[current] >= depth:
                    continue
                visited[current] = depth
                max_depth = max(max_depth, depth)
                if depth >= self.max_depth:
                    result.add_error(f"Workflow graph depth exceeds maximum: {depth} >= {self.max_depth}")
                    return
                for neighbor in adj.get(current, []):
                    queue.append((neighbor, depth + 1))

    def _validate_inputs_outputs(self, workflow: WorkflowDefinition, result: ValidationResult) -> None:
        """Validate inputs and outputs are well-formed."""
        input_names = {inp.name for inp in workflow.inputs}
        output_names = {out.name for out in workflow.outputs}

        # Check for overlapping names
        overlap = input_names & output_names
        if overlap:
            result.add_warning(f"Input and output names overlap: {', '.join(sorted(overlap))}")


def validate_workflow(workflow: WorkflowDefinition, **validator_kwargs: Any) -> ValidationResult:
    """
    Convenience function to validate a workflow.

    Args:
        workflow: The workflow definition to validate.
        **validator_kwargs: Additional arguments passed to WorkflowValidator.

    Returns:
        ValidationResult with errors and warnings.
    """
    validator = WorkflowValidator(**validator_kwargs)
    return validator.validate(workflow)


def validate_workflow_or_raise(workflow: WorkflowDefinition, **validator_kwargs: Any) -> None:
    """
    Validate a workflow and raise if invalid.

    Args:
        workflow: The workflow definition to validate.
        **validator_kwargs: Additional arguments passed to WorkflowValidator.

    Raises:
        WorkflowValidationError: If validation fails.
    """
    result = validate_workflow(workflow, **validator_kwargs)
    if not result.valid:
        raise WorkflowValidationError(
            "Workflow validation failed",
            details="; ".join(result.errors),
        )