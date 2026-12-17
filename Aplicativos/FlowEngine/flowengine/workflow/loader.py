from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from flowengine.workflow.exceptions import (
    WorkflowError,
    WorkflowFormatError,
    WorkflowLoadError,
    WorkflowNotFoundError,
    WorkflowSecurityError,
    WorkflowValidationError,
)
from flowengine.workflow.models import WorkflowDefinition


DEFAULT_MAX_FILE_SIZE = 1024 * 1024  # 1 MiB
DEFAULT_MAX_CONTENT_SIZE = 1024 * 1024  # 1 MiB


def _safe_load_yaml(content: str, source: str) -> dict[str, Any]:
    """Safely load YAML content using safe_load."""
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise WorkflowFormatError(
            f"Invalid YAML syntax: {exc}",
            location=source,
            details=str(exc),
        ) from exc
    except Exception as exc:
        raise WorkflowFormatError(
            f"Failed to parse YAML: {exc}",
            location=source,
            details=str(exc),
        ) from exc

    if data is None:
        raise WorkflowFormatError(
            "Workflow file is empty or contains only comments",
            location=source,
        )

    if not isinstance(data, dict):
        raise WorkflowFormatError(
            "Workflow definition must be a YAML mapping (dictionary)",
            location=source,
            details=f"Got {type(data).__name__}",
        )

    return data


def _validate_file_path(path: Path, *, base_dir: Path | None = None, max_size: int = DEFAULT_MAX_FILE_SIZE) -> Path:
    """Validate and resolve a workflow file path."""
    resolved = path.resolve()

    if base_dir is not None:
        try:
            base_resolved = base_dir.resolve()
            resolved.relative_to(base_resolved)
        except ValueError:
            raise WorkflowSecurityError(
                "Workflow file path escapes the allowed base directory",
                location=str(path),
                details=f"base_dir={base_dir}",
            )

    if not resolved.exists():
        raise WorkflowNotFoundError(
            "Workflow file not found",
            location=str(path),
        )

    if not resolved.is_file():
        raise WorkflowLoadError(
            "Workflow path is not a file",
            location=str(path),
        )

    try:
        stat = resolved.stat()
    except OSError as exc:
        raise WorkflowLoadError(
            f"Cannot access workflow file: {exc}",
            location=str(path),
            details=str(exc),
        ) from exc

    if stat.st_size > max_size:
        raise WorkflowLoadError(
            f"Workflow file exceeds maximum size of {max_size} bytes",
            location=str(path),
            details=f"file_size={stat.st_size}",
        )

    if stat.st_size == 0:
        raise WorkflowLoadError(
            "Workflow file is empty",
            location=str(path),
        )

    return resolved


def load_workflow_from_file(
    path: str | Path,
    *,
    base_dir: str | Path | None = None,
    max_file_size: int = DEFAULT_MAX_FILE_SIZE,
    encoding: str = "utf-8",
    validate_semantics: bool = True,
) -> WorkflowDefinition:
    """
    Load a workflow from a YAML file.

    Args:
        path: Path to the workflow YAML file.
        base_dir: Optional base directory to restrict file access.
        max_file_size: Maximum allowed file size in bytes.
        encoding: File encoding (default: utf-8).
        validate_semantics: If True, perform semantic validation (cycles, references, etc.).

    Returns:
        Validated WorkflowDefinition object.

    Raises:
        WorkflowNotFoundError: If the file doesn't exist.
        WorkflowLoadError: If the file cannot be read or is too large.
        WorkflowFormatError: If the YAML is invalid or not a mapping.
        WorkflowSecurityError: If the path escapes the base directory.
        WorkflowValidationError: If the workflow structure is invalid.
    """
    file_path = Path(path).expanduser()
    resolved_path = _validate_file_path(file_path, base_dir=Path(base_dir) if base_dir else None, max_size=max_file_size)

    try:
        content = resolved_path.read_text(encoding=encoding)
    except UnicodeDecodeError as exc:
        raise WorkflowLoadError(
            f"Workflow file encoding error: {exc}",
            location=str(resolved_path),
            details=f"encoding={encoding}",
        ) from exc
    except OSError as exc:
        raise WorkflowLoadError(
            f"Failed to read workflow file: {exc}",
            location=str(resolved_path),
            details=str(exc),
        ) from exc

    if len(content.encode(encoding)) > max_file_size:
        raise WorkflowLoadError(
            f"Workflow content exceeds maximum size of {max_file_size} bytes",
            location=str(resolved_path),
        )

    data = _safe_load_yaml(content, str(resolved_path))
    return validate_workflow_dict(data, source=str(resolved_path), validate_semantics=validate_semantics)


def load_workflow_from_content(
    content: str,
    *,
    source: str = "<memory>",
    max_content_size: int = DEFAULT_MAX_CONTENT_SIZE,
    encoding: str = "utf-8",
    validate_semantics: bool = True,
) -> WorkflowDefinition:
    """
    Load a workflow from a YAML string content.

    Args:
        content: YAML content as string.
        source: Identifier for the source (used in error messages).
        max_content_size: Maximum allowed content size in bytes.
        encoding: Expected encoding (used for size calculation).
        validate_semantics: If True, perform semantic validation (cycles, references, etc.).

    Returns:
        Validated WorkflowDefinition object.

    Raises:
        WorkflowLoadError: If content is too large.
        WorkflowFormatError: If the YAML is invalid or not a mapping.
        WorkflowValidationError: If the workflow structure is invalid.
    """
    if len(content.encode(encoding)) > max_content_size:
        raise WorkflowLoadError(
            f"Workflow content exceeds maximum size of {max_content_size} bytes",
            location=source,
        )

    if not content.strip():
        raise WorkflowFormatError(
            "Workflow content is empty",
            location=source,
        )

    data = _safe_load_yaml(content, source)
    return validate_workflow_dict(data, source=source, validate_semantics=validate_semantics)


def validate_workflow_dict(data: dict[str, Any], source: str = "<dict>", validate_semantics: bool = False) -> WorkflowDefinition:
    """
    Validate a workflow dictionary and return a WorkflowDefinition.

    Args:
        data: Parsed YAML dictionary.
        source: Source identifier for error messages.
        validate_semantics: If True, perform semantic validation (cycles, references, etc.).

    Returns:
        Validated WorkflowDefinition object.

    Raises:
        WorkflowValidationError: If the workflow structure is invalid.
    """
    try:
        workflow = WorkflowDefinition.model_validate(data)
    except Exception as exc:
        raise WorkflowValidationError(
            f"Workflow validation failed: {exc}",
            location=source,
            details=str(exc),
        ) from exc

    # Additional semantic validation (optional)
    if validate_semantics:
        validation_errors = _validate_workflow_semantics(workflow)
        if validation_errors:
            raise WorkflowValidationError(
                "Workflow semantic validation failed",
                location=source,
                details="; ".join(validation_errors),
            )

    return workflow


def _validate_workflow_semantics(workflow: WorkflowDefinition) -> list[str]:
    """Perform semantic validation on the workflow definition."""
    errors: list[str] = []
    node_ids = {node.id for node in workflow.nodes}

    # Validate connections reference existing nodes
    for conn in workflow.connections:
        if conn.from_node not in node_ids:
            errors.append(f"Connection references unknown node '{conn.from_node}' (from)")
        if conn.to_node not in node_ids:
            errors.append(f"Connection references unknown node '{conn.to_node}' (to)")

    # Check for cycles in the connection graph
    cycle_error = _detect_cycles(workflow.nodes, workflow.connections)
    if cycle_error:
        errors.append(cycle_error)

    # Identify unreachable nodes (optional warning, not error for now)
    unreachable = _find_unreachable_nodes(workflow.nodes, workflow.connections)
    # We don't error on unreachable nodes, but could log a warning

    # Validate node types
    from flowengine.workflow.models import is_valid_node_type
    for node in workflow.nodes:
        if not is_valid_node_type(node.type):
            errors.append(f"Node '{node.id}' has unknown type '{node.type}'")

    return errors


def _detect_cycles(nodes: list[WorkflowDefinition], connections: list[WorkflowDefinition]) -> str | None:
    """Detect cycles in the workflow graph using DFS."""
    # Build adjacency list
    node_ids = {node.id for node in nodes}
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for conn in connections:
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
                result = dfs(neighbor)
                if result:
                    return result
            elif color[neighbor] == GRAY:
                # Found a cycle
                cycle_start = path.index(neighbor)
                cycle = path[cycle_start:] + [neighbor]
                return f"Circular dependency detected: {' -> '.join(cycle)}"
        color[node_id] = BLACK
        path.pop()
        return None

    for node_id in node_ids:
        if color[node_id] == WHITE:
            result = dfs(node_id)
            if result:
                return result
    return None


def _find_unreachable_nodes(nodes: list[WorkflowDefinition], connections: list[WorkflowDefinition]) -> list[str]:
    """Find nodes that are not reachable from any start node (no incoming connections)."""
    node_ids = {node.id for node in nodes}
    has_incoming: set[str] = set()

    for conn in connections:
        if conn.to_node in node_ids:
            has_incoming.add(conn.to_node)

    # Nodes with no incoming connections (potential start nodes)
    start_nodes = node_ids - has_incoming

    # BFS from start nodes to find all reachable nodes
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for conn in connections:
        if conn.from_node in node_ids and conn.to_node in node_ids:
            adj[conn.from_node].append(conn.to_node)

    reachable: set[str] = set()
    from collections import deque
    queue = deque(start_nodes)
    while queue:
        current = queue.popleft()
        if current in reachable:
            continue
        reachable.add(current)
        for neighbor in adj.get(current, []):
            if neighbor not in reachable:
                queue.append(neighbor)

    unreachable = node_ids - reachable
    return sorted(unreachable)