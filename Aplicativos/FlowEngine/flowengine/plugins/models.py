"""
Plugin metadata and status models.

Defines the data structures for plugin identification, dependencies,
versioning, and lifecycle states.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PluginDependency(BaseModel):
    """
    Dependency on another plugin.

    Attributes:
        plugin_id: Unique identifier of the required plugin (namespace/name).
        min_version: Minimum required version (semantic version X.Y.Z).
            If not specified, any version satisfies the dependency.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    plugin_id: str = Field(
        min_length=1,
        max_length=200,
        pattern=r"^[a-zA-Z_][a-zA-Z0-9_.-]+/[a-zA-Z_][a-zA-Z0-9_.-]*$",
        description="Plugin identifier in format 'namespace/name'",
    )
    min_version: str | None = Field(
        default=None,
        pattern=r"^\d+(\.\d+)*$",
        description="Minimum required version (semantic versioning)",
    )

    @field_validator("plugin_id")
    @classmethod
    def _validate_plugin_id(cls, v: str) -> str:
        if v.count("/") != 1:
            raise ValueError("plugin_id must be in format 'namespace/name'")
        namespace, name = v.split("/")
        if not namespace or not name:
            raise ValueError("namespace and name must be non-empty")
        return v


class PluginMetadata(BaseModel):
    """
    Immutable metadata for a plugin.

    All fields are validated on creation. The model is frozen (immutable)
    and rejects unknown fields.

    Attributes:
        id: Unique plugin identifier in format 'namespace/name'.
        name: Human-readable plugin name.
        description: Plugin description.
        version: Semantic version (X.Y.Z format).
        min_engine_version: Minimum FlowEngine version required.
        author: Plugin author.
        dependencies: List of plugin dependencies.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(
        min_length=3,
        max_length=200,
        pattern=r"^[a-zA-Z_][a-zA-Z0-9_.-]+/[a-zA-Z_][a-zA-Z0-9_.-]*$",
        description="Unique plugin identifier in format 'namespace/name'",
    )
    name: str = Field(min_length=1, max_length=200, description="Human-readable plugin name")
    description: str = Field(default="", max_length=5000, description="Plugin description")
    version: str = Field(
        pattern=r"^\d+(\.\d+)*$",
        description="Semantic version (X.Y.Z or similar)",
    )
    min_engine_version: str = Field(
        default="1.0.0",
        pattern=r"^\d+(\.\d+)*$",
        description="Minimum FlowEngine version required",
    )
    author: str = Field(default="", max_length=200, description="Plugin author")
    dependencies: list[PluginDependency] = Field(
        default_factory=list,
        description="List of plugin dependencies",
    )

    @field_validator("id")
    @classmethod
    def _validate_id(cls, v: str) -> str:
        if v.count("/") != 1:
            raise ValueError("id must be in format 'namespace/name'")
        namespace, name = v.split("/")
        if not namespace or not name:
            raise ValueError("namespace and name must be non-empty")
        return v

    @field_validator("name")
    @classmethod
    def _validate_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name cannot be empty or whitespace")
        return v.strip()

    @field_validator("dependencies")
    @classmethod
    def _validate_dependencies(cls, v: list[PluginDependency]) -> list[PluginDependency]:
        # Check for duplicate dependencies (by plugin_id)
        seen = set()
        for dep in v:
            if dep.plugin_id in seen:
                raise ValueError(f"Duplicate dependency: {dep.plugin_id}")
            seen.add(dep.plugin_id)
        return v


# PluginStatus as a class with constants (not a frozen dataclass instance)
class PluginStatus:
    """
    Plugin lifecycle state.

    Attributes:
        DISCOVERED: Plugin metadata found but not yet validated.
        VALIDATED: Metadata validated, dependencies resolvable.
        LOADED: Plugin module loaded, register() executed.
        ACTIVE: Plugin fully initialized and available for use.
        DISABLED: Plugin explicitly disabled (not loaded).
        FAILED: Plugin failed to load or validate.
    """

    DISCOVERED = "DISCOVERED"
    VALIDATED = "VALIDATED"
    LOADED = "LOADED"
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"
    FAILED = "FAILED"

    # Valid states for easy checking
    VALID_STATES: frozenset[str] = frozenset(
        {
            "DISCOVERED",
            "VALIDATED",
            "LOADED",
            "ACTIVE",
            "DISABLED",
            "FAILED",
        }
    )

    @classmethod
    def is_valid(cls, state: str) -> bool:
        """Check if a state string is a valid plugin status."""
        return state in cls.VALID_STATES

    @classmethod
    def is_terminal(cls, state: str) -> bool:
        """Check if a state is terminal (ACTIVE, DISABLED, FAILED)."""
        return state in {"ACTIVE", "DISABLED", "FAILED"}


@dataclass(frozen=True)
class PluginValidationErrorItem:
    """Single validation error with identification, description and severity."""
    code: str
    message: str
    severity: Literal["error", "warning", "info"] = "error"
    location: str | None = None  # e.g. "manifest.id", "manifest.dependencies[0]"


@dataclass(frozen=True)
class PluginValidationReport:
    """Immutable report from structural validation of a plugin directory.

    Contains errors/warnings found without executing any Python code.
    Safe for concurrent inspection; all fields are immutable (frozen dataclass).
    """
    plugin_id: str
    status: str  # "valid", "invalid", "unverifiable"
    errors: tuple[PluginValidationErrorItem, ...]
    warnings: tuple[PluginValidationErrorItem, ...]
    structural_ok: bool  # manifest found, path authorized, no path traversal
    needs_full_load: bool  # may still need load_plugin() for full check


@dataclass(frozen=True)
class PluginCompatibilityErrorItem:
    """Single compatibility error with identification and description."""
    code: str
    message: str
    severity: Literal["error", "warning"] = "error"


@dataclass(frozen=True)
class PluginCompatibilityReport:
    """Immutable compatibility report after metadata validation.

    Contains compatibility checks between plugin metadata and current engine.
    Safe for concurrent inspection; all fields are immutable (frozen dataclass).
    """
    plugin_id: str
    status: str  # "compatible", "incompatible", "partial"
    errors: tuple[PluginCompatibilityErrorItem, ...]
    warnings: tuple[PluginCompatibilityErrorItem, ...]
    compatible: bool  # True if no blocking errors


# Re-export for convenience in __init__.py
__all__: list[str] = [
    "PluginDependency",
    "PluginMetadata",
    "PluginStatus",
    "PluginValidationErrorItem",
    "PluginValidationReport",
    "PluginCompatibilityErrorItem",
    "PluginCompatibilityReport",
]