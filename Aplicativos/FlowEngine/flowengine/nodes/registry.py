from __future__ import annotations

import threading
from typing import Any

from flowengine.nodes.interface import NodeInterface, NodeMetadata, NodeConfig
from flowengine.workflow.models import get_valid_node_types


class NodeRegistry:
    """
    Centralized registry for node type implementations.

    Provides thread-safe registration, lookup, and validation of node types.
    Distinguishes between:
    - Declared types (in workflow schema/YAML)
    - Known types (registered in schema)
    - Available types (have executable implementation registered)
    """

    def __init__(self) -> None:
        self._implementations: dict[str, NodeInterface] = {}
        self._active_usage: dict[str, int] = {}
        self._lock = threading.RLock()
        self._known_types: set[str] = set(get_valid_node_types())

    def acquire_nodes(self, node_types: list[str] | set[str] | tuple[str, ...]) -> None:
        """Mark node types as actively in use by an executing workflow."""
        with self._lock:
            for nt in node_types:
                self._active_usage[nt] = self._active_usage.get(nt, 0) + 1

    def release_nodes(self, node_types: list[str] | set[str] | tuple[str, ...]) -> None:
        """Release active usage count for node types when workflow execution finishes."""
        with self._lock:
            for nt in node_types:
                count = self._active_usage.get(nt, 0)
                if count <= 1:
                    self._active_usage.pop(nt, None)
                else:
                    self._active_usage[nt] = count - 1

    def get_active_node_types(self) -> frozenset[str]:
        """Return immutable set of node types currently in use by running workflows."""
        with self._lock:
            return frozenset(self._active_usage.keys())

    def register(self, implementation: NodeInterface, *, replace: bool = False) -> None:
        """
        Register a node implementation.

        Args:
            implementation: NodeInterface instance to register.
            replace: If True, replace existing registration (for testing).

        Raises:
            ValueError: If a node type is already registered and replace=False.
            TypeError: If implementation is not a NodeInterface.
        """
        if not isinstance(implementation, NodeInterface):
            raise TypeError(f"Expected NodeInterface, got {type(implementation).__name__}")

        node_type = implementation.metadata.type

        with self._lock:
            if node_type in self._implementations:
                if replace:
                    self._implementations[node_type] = implementation
                    return
                existing = self._implementations[node_type]
                raise ValueError(
                    f"Node type '{node_type}' already registered: "
                    f"{existing.__class__.__name__} vs {implementation.__class__.__name__}"
                )
            self._implementations[node_type] = implementation

    def unregister(self, node_type: str) -> bool:
        """
        Unregister a node implementation.

        Args:
            node_type: Type identifier to unregister.

        Returns:
            True if the type was registered and removed, False otherwise.
        """
        with self._lock:
            return self._implementations.pop(node_type, None) is not None

    def get(self, node_type: str) -> NodeInterface | None:
        """
        Get a node implementation by type.

        Args:
            node_type: Type identifier to look up.

        Returns:
            NodeInterface instance or None if not registered.
        """
        with self._lock:
            return self._implementations.get(node_type)

    def has_implementation(self, node_type: str) -> bool:
        """
        Check if a node type has an executable implementation registered.

        Args:
            node_type: Type identifier to check.

        Returns:
            True if implementation exists, False otherwise.
        """
        with self._lock:
            return node_type in self._implementations

    def is_known_type(self, node_type: str) -> bool:
        """
        Check if a node type is known (declared in schema).

        Args:
            node_type: Type identifier to check.

        Returns:
            True if type is in the known types set.
        """
        return node_type in self._known_types

    def list_registered(self) -> list[str]:
        """
        List all registered (executable) node types.

        Returns:
            Sorted list of registered node type identifiers.
        """
        with self._lock:
            return sorted(self._implementations.keys())

    def list_known(self) -> list[str]:
        """
        List all known (schema-declared) node types.

        Returns:
            Sorted list of known node type identifiers.
        """
        return sorted(self._known_types)

    def list_available(self) -> list[str]:
        """
        List node types that are both known and have implementations.

        Returns:
            Sorted list of available node type identifiers.
        """
        with self._lock:
            return sorted(self._known_types & set(self._implementations.keys()))

    def get_metadata(self, node_type: str) -> NodeMetadata | None:
        """
        Get metadata for a registered node type.

        Args:
            node_type: Type identifier to look up.

        Returns:
            NodeMetadata or None if not registered.
        """
        with self._lock:
            impl = self._implementations.get(node_type)
            return impl.metadata if impl else None

    def get_config_schema(self, node_type: str) -> type[NodeConfig] | None:
        """
        Get configuration schema for a registered node type.

        Args:
            node_type: Type identifier to look up.

        Returns:
            NodeConfig subclass or None if not registered.
        """
        with self._lock:
            impl = self._implementations.get(node_type)
            return impl.config_schema if impl else None

    def validate_config(self, node_type: str, config: dict[str, Any]) -> NodeConfig | None:
        """
        Validate configuration against a registered node's schema.

        Args:
            node_type: Type identifier.
            config: Raw configuration dictionary.

        Returns:
            Validated NodeConfig instance or None if type not registered.
        """
        with self._lock:
            impl = self._implementations.get(node_type)
            if impl is None:
                return None
            return impl.validate_config(config)

    def get_all_metadata(self) -> dict[str, NodeMetadata]:
        """
        Get metadata for all registered node types.

        Returns:
            Dictionary mapping type identifiers to NodeMetadata.
        """
        with self._lock:
            return {node_type: impl.metadata for node_type, impl in self._implementations.items()}

    def check_workflow_compatibility(self, workflow_node_types: list[str]) -> dict[str, Any]:
        """
        Check a workflow's node types against registry.

        Args:
            workflow_node_types: List of node types used in a workflow.

        Returns:
            Dictionary with compatibility information:
            - known_types: Types recognized in schema
            - unknown_types: Types not in schema
            - available_types: Types with implementations
            - missing_implementations: Known types without implementations
            - executable: Whether all types have implementations
        """
        unknown = [t for t in workflow_node_types if t not in self._known_types]
        known = [t for t in workflow_node_types if t in self._known_types]
        available = [t for t in known if self.has_implementation(t)]
        missing = [t for t in known if not self.has_implementation(t)]

        return {
            "known_types": known,
            "unknown_types": unknown,
            "available_types": available,
            "missing_implementations": missing,
            "executable": len(missing) == 0 and len(unknown) == 0,
        }


# Global registry instance
_registry: NodeRegistry | None = None
_registry_lock = threading.Lock()


def get_node_registry() -> NodeRegistry:
    """Get the global node registry instance (thread-safe singleton)."""
    global _registry
    if _registry is None:
        with _registry_lock:
            if _registry is None:
                _registry = NodeRegistry()
    return _registry


def reset_node_registry() -> None:
    """Reset the global node registry (primarily for testing)."""
    global _registry
    with _registry_lock:
        _registry = None