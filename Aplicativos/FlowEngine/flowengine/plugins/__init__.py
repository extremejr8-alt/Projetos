"""
Plugin system for FlowEngine.

Provides the foundation for extensible node plugins with metadata,
dependency management, and lifecycle states.
"""

from flowengine.plugins.interface import PluginInterface
from flowengine.plugins.manager import (
    PluginActivationResponse,
    PluginDeactivationResponse,
    PluginManager,
    PluginQueryResponse,
    PluginRecord,
)
from flowengine.plugins.models import (
    PluginDependency,
    PluginMetadata,
    PluginStatus,
    PluginValidationErrorItem,
    PluginValidationReport,
    PluginCompatibilityErrorItem,
    PluginCompatibilityReport,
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
    "PluginManager",
    "PluginRecord",
    "PluginQueryResponse",
    "PluginActivationResponse",
    "PluginDeactivationResponse",
    "PluginMetadata",
    "PluginDependency",
    "PluginStatus",
    "PluginValidationErrorItem",
    "PluginValidationReport",
    "PluginCompatibilityErrorItem",
    "PluginCompatibilityReport",
    "PluginError",
    "PluginValidationError",
    "PluginLoadError",
    "PluginDependencyError",
    "PluginConflictError",
]