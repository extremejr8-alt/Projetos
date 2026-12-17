from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from flowengine.nodes.interface import (
    NodeConfig,
    NodeExecutionResult,
    NodeInput,
    NodeInterface,
    NodeMetadata,
    NodeOutput,
)


class ValidTestNode(NodeInterface):
    """A valid test node implementation."""

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="test.valid",
            name="Valid Test Node",
            description="A valid test node",
            version="1",
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        class Config(NodeConfig):
            param1: str = "default"
            param2: int = 42

        return Config

    @property
    def inputs(self) -> list[NodeInput]:
        return [
            NodeInput(name="input1", type="string", required=True),
            NodeInput(name="input2", type="integer", required=False, default=0),
        ]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [
            NodeOutput(name="output1", type="string"),
            NodeOutput(name="output2", type="integer"),
        ]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return self.config_schema(**config)

    def execute_sync(self, config: NodeConfig, inputs: dict[str, Any], context: Any) -> NodeExecutionResult:
        return NodeExecutionResult(
            status="completed",
            output_data={"output1": f"processed_{inputs['input1']}", "output2": inputs["input2"] * 2},
        )


class InvalidTestNode:
    """An invalid node (missing NodeInterface inheritance)."""

    pass


class TestNodeInterface:
    """Tests for the NodeInterface contract."""

    def test_valid_node_implementation(self):
        """Test that a valid node implementation works."""
        node = ValidTestNode()

        assert node.metadata.type == "test.valid"
        assert node.metadata.name == "Valid Test Node"
        assert node.metadata.version == "1"

        assert node.config_schema is not None
        assert len(node.inputs) == 2
        assert len(node.outputs) == 2

    def test_validate_config_valid(self):
        """Test config validation with valid config."""
        node = ValidTestNode()
        config = node.validate_config({"param1": "custom", "param2": 100})

        assert config.param1 == "custom"
        assert config.param2 == 100

    def test_validate_config_defaults(self):
        """Test config validation with defaults."""
        node = ValidTestNode()
        config = node.validate_config({})

        assert config.param1 == "default"
        assert config.param2 == 42

    def test_validate_config_invalid(self):
        """Test config validation rejects invalid config."""
        node = ValidTestNode()

        with pytest.raises(ValidationError):
            node.validate_config({"param1": 123})  # Wrong type

        with pytest.raises(ValidationError):
            node.validate_config({"param3": "extra"})  # Extra field (extra="forbid")

    def test_validate_inputs(self):
        """Test input validation and normalization."""
        node = ValidTestNode()

        # Valid inputs
        inputs = node.validate_inputs({"input1": "hello", "input2": 5})
        assert inputs == {"input1": "hello", "input2": 5}

        # Missing optional input uses default
        inputs = node.validate_inputs({"input1": "hello"})
        assert inputs == {"input1": "hello", "input2": 0}

        # Missing required input raises
        with pytest.raises(ValueError, match="Required input 'input1' not provided"):
            node.validate_inputs({"input2": 5})

    def test_get_input_value(self):
        """Test get_input_value helper."""
        node = ValidTestNode()
        input_def = NodeInput(name="test", type="string", required=False, default="default")

        assert node.get_input_value({"test": "value"}, input_def) == "value"
        assert node.get_input_value({}, input_def) == "default"

        required_def = NodeInput(name="req", type="string", required=True)
        with pytest.raises(ValueError):
            node.get_input_value({}, required_def)

    def test_format_error(self):
        """Test error formatting."""
        node = ValidTestNode()
        error = ValueError("Test error")

        result = node.format_error(error, "node-123")

        assert result.status == "failed"
        assert result.error is not None
        assert "node-123" in result.error
        assert "ValueError" in result.error
        assert "Test error" in result.error

    def test_execute_sync(self):
        """Test synchronous execution."""
        node = ValidTestNode()
        config = node.validate_config({})
        inputs = {"input1": "data", "input2": 10}

        class MockContext:
            pass

        result = node.execute_sync(config, inputs, MockContext())

        assert result.status == "completed"
        assert result.output_data["output1"] == "processed_data"
        assert result.output_data["output2"] == 20
        assert result.error is None

    def test_execute_async_delegates_to_sync(self):
        """Test that async execution delegates to sync by default."""
        import asyncio

        node = ValidTestNode()
        config = node.validate_config({})
        inputs = {"input1": "async", "input2": 7}

        class MockContext:
            pass

        async def run():
            return await node.execute_async(config, inputs, MockContext())

        result = asyncio.run(run())

        assert result.status == "completed"
        assert result.output_data["output1"] == "processed_async"
        assert result.output_data["output2"] == 14


class TestNodeMetadata:
    """Tests for NodeMetadata model."""

    def test_metadata_validation(self):
        """Test metadata validation."""
        metadata = NodeMetadata(
            type="core.test",
            name="Test Node",
            description="A test node",
            version="1.0.0",
            category="core",
            tags=["test", "example"],
        )

        assert metadata.type == "core.test"
        assert metadata.name == "Test Node"
        assert metadata.version == "1.0.0"
        assert metadata.category == "core"
        assert metadata.tags == ["test", "example"]

    def test_metadata_defaults(self):
        """Test metadata defaults."""
        metadata = NodeMetadata(
            type="core.test",
            name="Test Node",
        )

        assert metadata.description == ""
        assert metadata.version == "1"
        assert metadata.category == "core"
        assert metadata.tags == []

    def test_metadata_invalid_type(self):
        """Test metadata rejects invalid type format."""
        with pytest.raises(ValidationError):
            NodeMetadata(type="invalid type", name="Test")

    def test_metadata_invalid_version(self):
        """Test metadata rejects invalid version format."""
        with pytest.raises(ValidationError):
            NodeMetadata(type="core.test", name="Test", version="abc")


class TestNodeConfig:
    """Tests for NodeConfig model."""

    def test_config_extra_forbid(self):
        """Test that NodeConfig forbids extra fields."""
        class TestConfig(NodeConfig):
            field1: str = "default"

        with pytest.raises(ValidationError):
            TestConfig(field1="ok", field2="extra")


class TestNodeExecutionResult:
    """Tests for NodeExecutionResult model."""

    def test_result_creation(self):
        """Test result creation."""
        result = NodeExecutionResult(
            status="completed",
            output_data={"key": "value"},
            error=None,
            next_nodes=["node1", "node2"],
        )

        assert result.status == "completed"
        assert result.output_data == {"key": "value"}
        assert result.error is None
        assert result.next_nodes == ["node1", "node2"]

    def test_result_status_validation(self):
        """Test result status validation."""
        with pytest.raises(ValidationError):
            NodeExecutionResult(status="invalid", output_data={})

    def test_result_extra_fields_allowed(self):
        """Test that extra fields are allowed in output_data."""
        result = NodeExecutionResult(
            status="completed",
            output_data={"custom_field": "allowed"},
        )
        assert result.output_data["custom_field"] == "allowed"