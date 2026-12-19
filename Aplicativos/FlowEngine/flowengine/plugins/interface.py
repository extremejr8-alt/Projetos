"""
Plugin interface contract.

Defines the abstract base class that all FlowEngine plugins must implement.
Plugins are trusted Python code executing in the same process as the engine,
with no sandbox isolation. This is by design for performance and flexibility.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from flowengine.nodes.registry import NodeRegistry
from flowengine.plugins.models import PluginMetadata


class PluginInterface(ABC):
    """
    Abstract base class for FlowEngine plugins.

    A plugin encapsulates one or more node implementations and their
    registration logic. Plugins are loaded and managed by the plugin system.

    Security Note:
        Plugins are trusted Python code that executes in the same process
        as the FlowEngine application. There is no sandbox, no capability
        isolation, and no restriction on what a plugin can do. Plugins have
        full access to the process memory, filesystem, network, and all
        engine internals. Only install and load plugins from trusted sources.

    Lifecycle:
        1. Plugin class is instantiated
        2. metadata property is accessed for validation
        3. register(registry) is called to register node implementations
        4. Plugin becomes ACTIVE
        5. On shutdown, shutdown() is called for cleanup
    """

    @property
    @abstractmethod
    def metadata(self) -> PluginMetadata:
        """
        Return the plugin's metadata.

        This property must return a valid PluginMetadata instance with:
        - Unique id in format 'namespace/name'
        - Non-empty name
        - Valid semantic version
        - Valid dependencies (no self-dependency, no duplicates)

        The metadata is used for:
        - Dependency resolution
        - Conflict detection
        - Version compatibility checks
        - Display and debugging

        Returns:
            PluginMetadata instance describing this plugin.
        """
        ...

    @abstractmethod
    def register(self, registry: NodeRegistry) -> None:
        """
        Register this plugin's node implementations with the registry.

        This method is called exactly once during plugin activation.
        The plugin should register all its node types using the provided
        NodeRegistry instance.

        Args:
            registry: The global NodeRegistry instance to register with.

        Raises:
            PluginConflictError: If registration would conflict with
                existing node types (unless replace=True is used appropriately).
            PluginValidationError: If node implementations are invalid.
        """
        ...

    def shutdown(self) -> None:
        """
        Perform cleanup when the plugin is being unloaded or the engine shuts down.

        Default implementation does nothing. Override if the plugin holds
        resources that need explicit cleanup (connections, threads, files, etc.).

        This method is called:
        - When the plugin is explicitly disabled
        - During engine shutdown
        - If plugin activation fails after register() was called

        The implementation should be idempotent (safe to call multiple times).
        """
        pass

    def __repr__(self) -> str:
        """Return a string representation including plugin ID and version."""
        try:
            meta = self.metadata
            return f"<{self.__class__.__name__} id={meta.id} version={meta.version}>"
        except Exception:
            return f"<{self.__class__.__name__} (metadata unavailable)>"