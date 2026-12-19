"""
Plugin system exceptions.

All plugin-related errors inherit from PluginError for easy catching.
"""


class PluginError(Exception):
    """Base exception for all plugin-related errors."""

    pass


class PluginValidationError(PluginError):
    """Raised when plugin metadata or configuration fails validation."""

    pass


class PluginLoadError(PluginError):
    """Raised when a plugin fails to load (import error, missing interface, etc.)."""

    pass


class PluginDependencyError(PluginError):
    """Raised when plugin dependencies cannot be satisfied.

    Includes: missing dependencies, version conflicts, circular dependencies.
    """

    pass


class PluginConflictError(PluginError):
    """Raised when a plugin conflicts with an already loaded plugin.

    Examples: duplicate node types, duplicate plugin IDs, namespace collisions.
    """

    pass