from __future__ import annotations

from typing import Any

import pytest

from flowengine.nodes import NodeRegistry, get_node_registry, reset_node_registry
from flowengine.nodes.interface import NodeConfig, NodeExecutionResult, NodeInterface, NodeMetadata, NodeOutput
from flowengine.nodes.core_nodes import (
    StartNode,
    EndNode,
    TaskNode,
    ConditionNode,
    DelayNode,
    TransformNode,
    register_core_nodes,
)
from flowengine.workflow.models import get_valid_node_types


class TestNodeInterface(NodeInterface):
    """Test node implementation for registry tests."""

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="test.custom",
            name="Custom Test Node",
            description="A custom test node",
            version="1",
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        class Config(NodeConfig):
            value: str = "default"

        return Config

    @property
    def inputs(self) -> list[NodeInterface.__annotations__["inputs"]]:
        from flowengine.nodes.interface import NodeInput
        return [NodeInput(name="input_data", type="object", required=False)]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [NodeOutput(name="output_data", type="object")]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return self.config_schema(**config)

    def execute_sync(self, config: NodeConfig, inputs: dict[str, Any], context: Any) -> NodeExecutionResult:
        return NodeExecutionResult(status="completed", output_data={"output_data": inputs.get("input_data", {})})


@pytest.fixture(autouse=True)
def reset_registry():
    """Reset registry before and after each test."""
    reset_node_registry()
    yield
    reset_node_registry()


class TestNodeRegistry:
    """Tests for the NodeRegistry."""

    def test_register_and_get(self):
        """Test registering and retrieving a node."""
        registry = NodeRegistry()
        node = TestNodeInterface()

        registry.register(node)
        retrieved = registry.get("test.custom")

        assert retrieved is node
        assert retrieved.metadata.type == "test.custom"

    def test_register_duplicate_raises(self):
        """Test that registering duplicate type raises ValueError."""
        registry = NodeRegistry()
        node1 = TestNodeInterface()

        registry.register(node1)

        # Create another instance with same type
        node2 = TestNodeInterface()

        with pytest.raises(ValueError, match="already registered"):
            registry.register(node2)

    def test_register_replace(self):
        """Test that replace=True allows re-registration."""
        registry = NodeRegistry()
        node1 = TestNodeInterface()
        node2 = TestNodeInterface()

        registry.register(node1)
        registry.register(node2, replace=True)

        retrieved = registry.get("test.custom")
        assert retrieved is node2

    def test_unregister(self):
        """Test unregistering a node."""
        registry = NodeRegistry()
        node = TestNodeInterface()

        registry.register(node)
        assert registry.has_implementation("test.custom")

        result = registry.unregister("test.custom")
        assert result is True
        assert not registry.has_implementation("test.custom")
        assert registry.get("test.custom") is None

        # Unregister non-existent
        result = registry.unregister("test.custom")
        assert result is False

    def test_has_implementation(self):
        """Test checking if type has implementation."""
        registry = NodeRegistry()
        assert not registry.has_implementation("test.custom")

        registry.register(TestNodeInterface())
        assert registry.has_implementation("test.custom")

    def test_is_known_type(self):
        """Test checking if type is known (in schema)."""
        registry = NodeRegistry()

        # Core types should be known
        assert registry.is_known_type("core.start")
        assert registry.is_known_type("core.task")
        assert registry.is_known_type("core.end")

        # Unknown type
        assert not registry.is_known_type("unknown.type")

    def test_list_registered(self):
        """Test listing registered types."""
        registry = NodeRegistry()
        assert registry.list_registered() == []

        registry.register(TestNodeInterface())
        registry.register(StartNode())

        registered = registry.list_registered()
        assert "test.custom" in registered
        assert "core.start" in registered
        assert len(registered) == 2

    def test_list_known(self):
        """Test listing known types from schema."""
        registry = NodeRegistry()
        known = registry.list_known()

        assert "core.start" in known
        assert "core.task" in known
        assert "core.end" in known
        assert "core.condition" in known
        assert "core.delay" in known
        assert "core.transform" in known
        assert "core.parallel" in known
        assert "core.merge" in known
        assert "core.http" in known
        assert "core.subworkflow" in known
        assert len(known) == 10

    def test_list_available(self):
        """Test listing available (known + implemented) types."""
        registry = NodeRegistry()

        # Initially no implementations
        assert registry.list_available() == []

        registry.register(StartNode())
        registry.register(EndNode())

        available = registry.list_available()
        assert "core.start" in available
        assert "core.end" in available
        assert len(available) == 2

    def test_get_metadata(self):
        """Test getting metadata for registered type."""
        registry = NodeRegistry()
        node = TestNodeInterface()

        registry.register(node)
        metadata = registry.get_metadata("test.custom")

        assert metadata is not None
        assert metadata.type == "test.custom"
        assert metadata.name == "Custom Test Node"

        # Non-existent
        assert registry.get_metadata("nonexistent") is None

    def test_get_config_schema(self):
        """Test getting config schema for registered type."""
        registry = NodeRegistry()
        node = TestNodeInterface()

        registry.register(node)
        schema = registry.get_config_schema("test.custom")

        assert schema is not None
        assert schema.__name__ == "Config"

        # Non-existent
        assert registry.get_config_schema("nonexistent") is None

    def test_validate_config(self):
        """Test validating config against registered node."""
        registry = NodeRegistry()
        node = TestNodeInterface()

        registry.register(node)

        # Valid config
        config = registry.validate_config("test.custom", {"value": "custom"})
        assert config is not None
        assert config.value == "custom"

        # Invalid config
        with pytest.raises(Exception):
            registry.validate_config("test.custom", {"value": 123})

        # Non-existent type
        assert registry.validate_config("nonexistent", {}) is None

    def test_get_all_metadata(self):
        """Test getting metadata for all registered types."""
        registry = NodeRegistry()
        registry.register(StartNode())
        registry.register(EndNode())

        all_metadata = registry.get_all_metadata()

        assert "core.start" in all_metadata
        assert "core.end" in all_metadata
        assert all_metadata["core.start"].name == "Start"
        assert all_metadata["core.end"].name == "End"

    def test_check_workflow_compatibility_all_available(self):
        """Test workflow compatibility when all types are available."""
        registry = NodeRegistry()
        register_core_nodes(registry)

        result = registry.check_workflow_compatibility([
            "core.start",
            "core.task",
            "core.end",
        ])

        assert result["executable"] is True
        assert result["unknown_types"] == []
        assert result["missing_implementations"] == []
        assert set(result["available_types"]) == {"core.start", "core.task", "core.end"}

    def test_check_workflow_compatibility_missing_implementation(self):
        """Test workflow compatibility when some types lack implementation."""
        registry = NodeRegistry()
        # Only register start and end, not task
        registry.register(StartNode())
        registry.register(EndNode())

        result = registry.check_workflow_compatibility([
            "core.start",
            "core.task",
            "core.end",
        ])

        assert result["executable"] is False
        assert result["unknown_types"] == []
        assert "core.task" in result["missing_implementations"]
        assert "core.task" not in result["available_types"]

    def test_check_workflow_compatibility_unknown_type(self):
        """Test workflow compatibility with unknown type."""
        registry = NodeRegistry()
        registry.register(StartNode())

        result = registry.check_workflow_compatibility([
            "core.start",
            "unknown.type",
        ])

        assert result["executable"] is False
        assert "unknown.type" in result["unknown_types"]
        assert "unknown.type" not in result["known_types"]

    def test_check_workflow_compatibility_mixed(self):
        """Test workflow compatibility with mix of known/unknown/available."""
        registry = NodeRegistry()
        registry.register(StartNode())
        # core.task not registered, core.parallel not implemented

        result = registry.check_workflow_compatibility([
            "core.start",
            "core.task",
            "core.parallel",
            "unknown.type",
        ])

        assert result["executable"] is False
        assert "core.start" in result["available_types"]
        assert "core.task" in result["missing_implementations"]
        assert "core.parallel" in result["missing_implementations"]
        assert "unknown.type" in result["unknown_types"]

    def test_thread_safety(self):
        """Test registry thread safety."""
        import threading
        import time

        registry = NodeRegistry()
        errors = []

        def register_nodes(start_idx):
            try:
                for i in range(10):
                    # Use unique types per thread
                    class DynamicNode(NodeInterface):
                        @property
                        def metadata(self) -> NodeMetadata:
                            return NodeMetadata(type=f"test.dynamic{start_idx}_{i}", name=f"Node {i}")

                        @property
                        def config_schema(self) -> type[NodeConfig]:
                            class Config(NodeConfig):
                                pass
                            return Config

                        @property
                        def inputs(self):
                            from flowengine.nodes.interface import NodeInput
                            return []

                        @property
                        def outputs(self):
                            return []

                        def validate_config(self, config: dict[str, Any]) -> NodeConfig:
                            return self.config_schema(**config)

                        def execute_sync(self, config, inputs, context):
                            return NodeExecutionResult(status="completed", output_data={})

                    registry.register(DynamicNode(), replace=True)
                    time.sleep(0.001)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=register_nodes, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors


class TestGlobalRegistry:
    """Tests for the global registry singleton."""

    def test_get_node_registry_returns_singleton(self):
        """Test that get_node_registry returns the same instance."""
        reset_node_registry()
        reg1 = get_node_registry()
        reg2 = get_node_registry()
        assert reg1 is reg2

    def test_reset_node_registry(self):
        """Test that reset creates new registry."""
        reg1 = get_node_registry()
        reg1.register(StartNode())

        reset_node_registry()

        reg2 = get_node_registry()
        assert reg2 is not reg1
        assert not reg2.has_implementation("core.start")

    def test_core_nodes_registered_by_default(self):
        """Test that core nodes can be registered."""
        reset_node_registry()
        registry = get_node_registry()

        # Register core nodes
        register_core_nodes(registry)

        # All 7 core nodes should be available
        available = registry.list_available()
        assert "core.start" in available
        assert "core.end" in available
        assert "core.task" in available
        assert "core.condition" in available
        assert "core.delay" in available
        assert "core.transform" in available
        assert "core.http" in available
        assert len(available) == 7

        # But the other 3 schema types are still missing implementations
        known = registry.list_known()
        assert len(known) == 10
        missing = set(known) - set(available)
        assert missing == {"core.parallel", "core.merge", "core.subworkflow"}