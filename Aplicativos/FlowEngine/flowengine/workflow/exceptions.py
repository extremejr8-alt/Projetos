from __future__ import annotations

from typing import Any


class WorkflowError(Exception):
    """Base exception for workflow-related errors."""

    def __init__(self, message: str, *, location: str | None = None, details: Any = None):
        self.message = message
        self.location = location
        self.details = details
        super().__init__(self._format_message())

    def _format_message(self) -> str:
        parts = [self.message]
        if self.location:
            parts.append(f"at {self.location}")
        if self.details is not None:
            parts.append(f"details: {self.details}")
        return " ".join(parts)


class WorkflowLoadError(WorkflowError):
    """Error loading workflow from file or content."""


class WorkflowValidationError(WorkflowError):
    """Error validating workflow structure."""


class WorkflowSecurityError(WorkflowError):
    """Security-related error during workflow loading/validation."""


class WorkflowNotFoundError(WorkflowError):
    """Workflow file or content not found."""


class WorkflowFormatError(WorkflowError):
    """Workflow format is invalid (not a YAML mapping, etc.)."""


class WorkflowSchemaError(WorkflowError):
    """Workflow schema validation failed."""


class WorkflowNodeError(WorkflowError):
    """Node-specific validation error."""


class WorkflowConnectionError(WorkflowError):
    """Connection/dependency validation error."""


class WorkflowCycleError(WorkflowError):
    """Circular dependency detected in workflow connections."""