from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WorkflowMetadata(BaseModel):
    """Optional metadata for the workflow."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(default="", max_length=2000)
    tags: list[str] = Field(default_factory=list)
    author: str | None = Field(default=None, max_length=200)
    version: str = Field(default="1", pattern=r"^\d+(\.\d+)*$")


class WorkflowNodeConfig(BaseModel):
    """Configuration for a workflow node."""

    model_config = ConfigDict(extra="allow")

    pass


class WorkflowNode(BaseModel):
    """A single node in the workflow graph."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_-]*$")
    type: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_.-]*$")
    config: WorkflowNodeConfig = Field(default_factory=WorkflowNodeConfig)
    description: str = Field(default="", max_length=1000)


class WorkflowConnection(BaseModel):
    """A directed connection between two nodes."""

    model_config = ConfigDict(extra="forbid")

    from_node: str = Field(alias="from", min_length=1, max_length=100)
    to_node: str = Field(alias="to", min_length=1, max_length=100)
    condition: str | None = Field(default=None, max_length=500)

    @field_validator("from_node", "to_node", mode="before")
    @classmethod
    def _validate_node_ref(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Node reference cannot be empty")
        return v.strip()


class WorkflowInputOutput(BaseModel):
    """Input or output definition for the workflow."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_-]*$")
    type: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    required: bool = False
    default: Any = None


class WorkflowExecutionConfig(BaseModel):
    """Execution configuration for the workflow."""

    model_config = ConfigDict(extra="forbid")

    timeout_seconds: int = Field(default=300, ge=1, le=86400)
    max_retries: int = Field(default=3, ge=0, le=10)
    retry_delay_seconds: int = Field(default=5, ge=1, le=300)
    continue_on_error: bool = False


class WorkflowDefinition(BaseModel):
    """Complete workflow definition loaded from YAML."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_-]*$")
    name: str = Field(min_length=1, max_length=200)
    format_version: str = Field(default="1", pattern=r"^\d+(\.\d+)*$", alias="version")
    metadata: WorkflowMetadata = Field(default_factory=WorkflowMetadata)
    nodes: list[WorkflowNode] = Field(default_factory=list, min_length=1)
    connections: list[WorkflowConnection] = Field(default_factory=list)
    inputs: list[WorkflowInputOutput] = Field(default_factory=list)
    outputs: list[WorkflowInputOutput] = Field(default_factory=list)
    execution: WorkflowExecutionConfig = Field(default_factory=WorkflowExecutionConfig)

    @field_validator("nodes", mode="after")
    @classmethod
    def _validate_unique_node_ids(cls, nodes: list[WorkflowNode]) -> list[WorkflowNode]:
        seen: set[str] = set()
        for node in nodes:
            if node.id in seen:
                raise ValueError(f"Duplicate node id: {node.id}")
            seen.add(node.id)
        return nodes

    @field_validator("inputs", mode="after")
    @classmethod
    def _validate_unique_input_names(cls, inputs: list[WorkflowInputOutput]) -> list[WorkflowInputOutput]:
        seen: set[str] = set()
        for inp in inputs:
            if inp.name in seen:
                raise ValueError(f"Duplicate input name: {inp.name}")
            seen.add(inp.name)
        return inputs

    @field_validator("outputs", mode="after")
    @classmethod
    def _validate_unique_output_names(cls, outputs: list[WorkflowInputOutput]) -> list[WorkflowInputOutput]:
        seen: set[str] = set()
        for out in outputs:
            if out.name in seen:
                raise ValueError(f"Duplicate output name: {out.name}")
            seen.add(out.name)
        return outputs


VALID_NODE_TYPES: frozenset[str] = frozenset({
    "core.start",
    "core.end",
    "core.task",
    "core.condition",
    "core.parallel",
    "core.merge",
    "core.delay",
    "core.http",
    "core.transform",
    "core.subworkflow",
})


def is_valid_node_type(node_type: str) -> bool:
    """Check if a node type is known/supported."""
    return node_type in VALID_NODE_TYPES


def get_valid_node_types() -> frozenset[str]:
    """Return the set of valid node types."""
    return VALID_NODE_TYPES