"""
Plugin system for FlowEngine.

Provides the foundation for extensible node plugins with metadata,
dependency management, and lifecycle states.
"""

from flowengine.plugins.interface import PluginInterface
from flowengine.plugins.models import (
    PluginDependency,
    PluginMetadata,
    PluginStatus,
)
from flowengine.plugins.exceptions import (
    PluginConflictError,
    PluginDependencyError,
    PluginError,
    PluginLoadError,
    PluginValidationError,
)

__all__ = [
    "PluginInterface",
    "PluginMetadata",
    "PluginDependency",
    "PluginStatus",
    "PluginError",
    "PluginValidationError",
    "PluginLoadError",
    "PluginDependencyError",
    "PluginConflictError",
]