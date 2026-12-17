from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True, slots=True)
class NodeInput:
    """Definition of an expected input for a node."""

    name: str
    type: str
    description: str = ""
    required: bool = False
    default: Any = None


@dataclass(frozen=True, slots=True)
class NodeOutput:
    """Definition of an output produced by a node."""

    name: str
    type: str
    description: str = ""


class NodeConfig(BaseModel):
    """
    Base configuration model for all nodes.

    Subclasses should extend this with node-specific configuration fields.
    """

    model_config = ConfigDict(extra="forbid")


class NodeMetadata(BaseModel):
    """
    Metadata for a node type registration.
    """

    model_config = ConfigDict(extra="forbid")

    type: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_.-]*$")
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    version: str = Field(default="1", pattern=r"^\d+(\.\d+)*$")
    category: str = Field(default="core", max_length=50)
    tags: list[str] = Field(default_factory=list)


class NodeExecutionResult(BaseModel):
    """
    Result of a node execution.
    """

    model_config = ConfigDict(extra="allow")

    status: str = Field(pattern=r"^(completed|failed|cancelled)$")
    output_data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    next_nodes: list[str] | None = None  # For conditional branching


class NodeInterface(ABC):
    """
    Abstract base class defining the contract for all workflow nodes.

    Each node implementation must:
    1. Define its metadata (type, name, description, version, etc.)
    2. Define its configuration schema (extend NodeConfig)
    3. Declare expected inputs and outputs
    4. Implement the execute method
    5. Handle errors appropriately

    The interface supports both synchronous and asynchronous execution.
    """

    @property
    @abstractmethod
    def metadata(self) -> NodeMetadata:
        """Return node type metadata."""
        ...

    @property
    @abstractmethod
    def config_schema(self) -> type[NodeConfig]:
        """Return the Pydantic model class for node configuration validation."""
        ...

    @property
    @abstractmethod
    def inputs(self) -> list[NodeInput]:
        """Return list of expected inputs."""
        ...

    @property
    @abstractmethod
    def outputs(self) -> list[NodeOutput]:
        """Return list of produced outputs."""
        ...

    @abstractmethod
    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        """
        Validate and parse node configuration.

        Args:
            config: Raw configuration dictionary.

        Returns:
            Validated configuration instance.

        Raises:
            ValidationError: If configuration is invalid.
        """
        ...

    def execute_sync(
        self,
        config: NodeConfig,
        inputs: dict[str, Any],
        context: Any,  # ExecutionContext - imported locally to avoid circular deps
    ) -> NodeExecutionResult:
        """
        Execute the node synchronously.

        Default implementation raises NotImplementedError.
        Subclasses should override either execute_sync or execute_async.

        Args:
            config: Validated node configuration.
            inputs: Input data for this node execution.
            context: Execution context for accessing variables, node results, etc.

        Returns:
            NodeExecutionResult with status, outputs, and optional error.
        """
        raise NotImplementedError(f"{self.__class__.__name__} does not implement synchronous execution")

    async def execute_async(
        self,
        config: NodeConfig,
        inputs: dict[str, Any],
        context: Any,  # ExecutionContext
    ) -> NodeExecutionResult:
        """
        Execute the node asynchronously.

        Default implementation delegates to execute_sync.
        Subclasses can override for true async behavior.

        Args:
            config: Validated node configuration.
            inputs: Input data for this node execution.
            context: Execution context for accessing variables, node results, etc.

        Returns:
            NodeExecutionResult with status, outputs, and optional error.
        """
        return self.execute_sync(config, inputs, context)

    def get_input_value(self, inputs: dict[str, Any], input_def: NodeInput) -> Any:
        """
        Get an input value with default handling.

        Args:
            inputs: Input dictionary.
            input_def: Input definition with default.

        Returns:
            Input value or default.

        Raises:
            ValueError: If required input is missing.
        """
        if input_def.name in inputs:
            return inputs[input_def.name]
        if input_def.required:
            raise ValueError(f"Required input '{input_def.name}' not provided")
        return input_def.default

    def validate_inputs(self, inputs: dict[str, Any]) -> dict[str, Any]:
        """
        Validate and normalize inputs against declared input definitions.

        Args:
            inputs: Raw input dictionary.

        Returns:
            Normalized input dictionary with defaults applied.
        """
        validated = {}
        for input_def in self.inputs:
            validated[input_def.name] = self.get_input_value(inputs, input_def)
        return validated

    def format_error(self, error: Exception, node_id: str) -> NodeExecutionResult:
        """
        Format an exception into a NodeExecutionResult.

        Args:
            error: The exception that occurred.
            node_id: ID of the node that failed.

        Returns:
            NodeExecutionResult with failed status and error message.
        """
        return NodeExecutionResult(
            status="failed",
            output_data={},
            error=f"Node '{node_id}' ({self.metadata.type}): {type(error).__name__}: {error}",
        )