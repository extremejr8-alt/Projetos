from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest

from flowengine.nodes import register_core_nodes
from flowengine.nodes.core_nodes import (
    StartNode,
    EndNode,
    TaskNode,
    ConditionNode,
    DelayNode,
    TransformNode,
)
from flowengine.nodes.interface import NodeExecutionResult
from flowengine.runtime.execution_context import ExecutionContext
from flowengine.workflow import load_workflow_from_content


VALID_WORKFLOW_YAML = """
id: test-workflow
name: Test Workflow
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: task1
    type: core.task
    config:
      action: noop
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: task1
  - from: task1
    to: end
"""


class TestStartNode:
    """Tests for core.start node."""

    def test_metadata(self):
        node = StartNode()
        assert node.metadata.type == "core.start"
        assert node.metadata.name == "Start"
        assert "entry" in node.metadata.tags

    def test_config_validation(self):
        node = StartNode()
        config = node.validate_config({})
        assert config is not None

    def test_inputs_outputs(self):
        node = StartNode()
        assert len(node.inputs) == 1
        assert node.inputs[0].name == "input_data"
        assert len(node.outputs) == 1
        assert node.outputs[0].name == "output_data"

    def test_execute_sync_passes_through_input(self):
        node = StartNode()
        config = node.validate_config({})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"workflow_input": "value"},
        )

        # Test with explicit input
        result = node.execute_sync(config, {"input_data": {"explicit": "input"}}, ctx)
        assert result.status == "completed"
        assert result.output_data["output_data"] == {"explicit": "input"}

        # Test with context input_data
        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert result.output_data["output_data"] == {"workflow_input": "value"}


class TestEndNode:
    """Tests for core.end node."""

    def test_metadata(self):
        node = EndNode()
        assert node.metadata.type == "core.end"
        assert node.metadata.name == "End"
        assert "exit" in node.metadata.tags

    def test_config_validation(self):
        node = EndNode()
        config = node.validate_config({})
        assert config is not None

    def test_execute_sync_sets_outputs(self):
        node = EndNode()
        config = node.validate_config({})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        result = node.execute_sync(config, {"input_data": {"final": "result"}}, ctx)
        assert result.status == "completed"
        assert result.output_data["output_data"] == {"final": "result"}

        # Check context outputs were set
        assert ctx.get_output("final") == "result"

    def test_execute_sync_empty_input(self):
        node = EndNode()
        config = node.validate_config({})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert result.output_data["output_data"] == {}


class TestTaskNode:
    """Tests for core.task node."""

    def test_metadata(self):
        node = TaskNode()
        assert node.metadata.type == "core.task"
        assert node.metadata.name == "Task"
        assert "task" in node.metadata.tags

    def test_allowed_actions(self):
        node = TaskNode()
        assert "set_variable" in node.ALLOWED_ACTIONS
        assert "increment" in node.ALLOWED_ACTIONS
        assert "decrement" in node.ALLOWED_ACTIONS
        assert "append" in node.ALLOWED_ACTIONS
        assert "merge_dict" in node.ALLOWED_ACTIONS
        assert "noop" in node.ALLOWED_ACTIONS

    def test_config_validation_valid(self):
        node = TaskNode()
        config = node.validate_config({"action": "set_variable", "parameters": {"name": "test", "value": "data"}})
        assert config.action == "set_variable"
        assert config.parameters["name"] == "test"

    def test_config_validation_defaults(self):
        node = TaskNode()
        config = node.validate_config({})
        assert config.action == ""
        assert config.parameters == {}

    def test_config_validation_invalid_action(self):
        node = TaskNode()
        with pytest.raises(ValueError, match="Invalid action"):
            node.validate_config({"action": "invalid_action"})

    def test_execute_noop(self):
        node = TaskNode()
        config = node.validate_config({"action": "noop"})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"input": "data"},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert result.output_data["output_data"] == {"input": "data"}
        assert result.output_data["result"] == {"input": "data"}

    def test_execute_set_variable(self):
        node = TaskNode()
        config = node.validate_config({"action": "set_variable", "parameters": {"name": "my_var", "value": "my_value"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert ctx.get_variable("my_var") == "my_value"
        assert result.output_data["result"] == "my_value"

    def test_execute_increment(self):
        node = TaskNode()
        config = node.validate_config({"action": "increment", "parameters": {"name": "counter"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        # First increment (from default 0)
        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert ctx.get_variable("counter") == 1
        assert result.output_data["result"] == 1

        # Second increment
        result = node.execute_sync(config, {}, ctx)
        assert ctx.get_variable("counter") == 2

    def test_execute_decrement(self):
        node = TaskNode()
        config = node.validate_config({"action": "decrement", "parameters": {"name": "counter"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert ctx.get_variable("counter") == -1

    def test_execute_append(self):
        node = TaskNode()
        config = node.validate_config({"action": "append", "parameters": {"name": "items", "item": "new_item"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert ctx.get_variable("items") == ["new_item"]
        assert result.output_data["result"] == ["new_item"]

        # Append again
        result = node.execute_sync(config, {}, ctx)
        assert ctx.get_variable("items") == ["new_item", "new_item"]

    def test_execute_merge_dict(self):
        node = TaskNode()
        config = node.validate_config({
            "action": "merge_dict",
            "parameters": {"name": "merged", "dict1": {"a": 1}, "dict2": {"b": 2}}
        })

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert ctx.get_variable("merged") == {"a": 1, "b": 2}
        assert result.output_data["result"] == {"a": 1, "b": 2}


class TestConditionNode:
    """Tests for core.condition node."""

    def test_metadata(self):
        node = ConditionNode()
        assert node.metadata.type == "core.condition"
        assert node.metadata.name == "Condition"
        assert "condition" in node.metadata.tags

    def test_operators(self):
        node = ConditionNode()
        assert "==" in node.OPERATORS
        assert "!=" in node.OPERATORS
        assert ">" in node.OPERATORS
        assert "<" in node.OPERATORS
        assert "in" in node.OPERATORS
        assert "contains" in node.OPERATORS
        assert "is_true" in node.OPERATORS
        assert "is_none" in node.OPERATORS

    def test_config_validation_simple(self):
        node = ConditionNode()
        config = node.validate_config({"variable": "input.value", "operator": "==", "value": "test"})
        assert config.variable == "input.value"
        assert config.operator == "=="
        assert config.value == "test"

    def test_config_validation_expression(self):
        node = ConditionNode()
        config = node.validate_config({"expression": "{{ input.value }} == 'test'"})
        assert config.expression == "{{ input.value }} == 'test'"

    def test_config_validation_invalid_operator(self):
        node = ConditionNode()
        with pytest.raises(ValueError, match="Invalid operator"):
            node.validate_config({"variable": "x", "operator": "invalid_op"})

    def test_config_validation_missing_variable(self):
        node = ConditionNode()
        with pytest.raises(ValueError, match="Variable name is required"):
            node.validate_config({"operator": "==", "value": "test"})

    def test_execute_simple_condition_true(self):
        node = ConditionNode()
        config = node.validate_config({"variable": "input.value", "operator": "==", "value": "test"})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"value": "test"},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert result.output_data["result"] is True
        assert result.output_data["branch"] == "true"
        assert result.next_nodes == ["true"]

    def test_execute_simple_condition_false(self):
        node = ConditionNode()
        config = node.validate_config({"variable": "input.value", "operator": "==", "value": "test"})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"value": "other"},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert result.output_data["result"] is False
        assert result.output_data["branch"] == "false"
        assert result.next_nodes == ["false"]

    def test_execute_operators(self):
        node = ConditionNode()
        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)

        # Test >
        ctx = ExecutionContext("exec-1", "test-workflow", 1, workflow, {"num": 10})
        config = node.validate_config({"variable": "input.num", "operator": ">", "value": 5})
        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["result"] is True

        # Test in (variable value in config value)
        ctx = ExecutionContext("exec-2", "test-workflow", 1, workflow, {"value": 2})
        config = node.validate_config({"variable": "input.value", "operator": "in", "value": [1, 2, 3]})
        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["result"] is True

        # Test contains
        ctx = ExecutionContext("exec-3", "test-workflow", 1, workflow, {"string": "hello world"})
        config = node.validate_config({"variable": "input.string", "operator": "contains", "value": "world"})
        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["result"] is True

        # Test is_true
        ctx = ExecutionContext("exec-4", "test-workflow", 1, workflow, {"flag": True})
        config = node.validate_config({"variable": "input.flag", "operator": "is_true"})
        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["result"] is True

        # Test is_none
        ctx = ExecutionContext("exec-5", "test-workflow", 1, workflow, {"value": None})
        config = node.validate_config({"variable": "input.value", "operator": "is_none"})
        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["result"] is True

    def test_execute_expression(self):
        node = ConditionNode()
        config = node.validate_config({"expression": "{{ input.value }} > 5 and {{ input.flag }} == true"})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"value": 10, "flag": True},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert result.output_data["result"] is True
        assert result.output_data["branch"] == "true"

    def test_execute_expression_false(self):
        node = ConditionNode()
        config = node.validate_config({"expression": "{{ input.value }} > 5"})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"value": 3},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert result.output_data["result"] is False
        assert result.output_data["branch"] == "false"

    def test_execute_variable_from_context(self):
        """Test condition can access context variables."""
        node = ConditionNode()
        config = node.validate_config({"variable": "variables.counter", "operator": ">", "value": 5})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )
        ctx.set_variable("counter", 10)

        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["result"] is True


class TestDelayNode:
    """Tests for core.delay node."""

    def test_metadata(self):
        node = DelayNode()
        assert node.metadata.type == "core.delay"
        assert node.metadata.name == "Delay"
        assert "delay" in node.metadata.tags

    def test_config_validation(self):
        node = DelayNode()
        config = node.validate_config({"seconds": 2.5})
        assert config.seconds == 2.5

    def test_config_validation_default(self):
        node = DelayNode()
        config = node.validate_config({})
        assert config.seconds == 1.0

    def test_config_validation_max_limit(self):
        node = DelayNode()
        with pytest.raises(Exception, match="less_than_equal|3600|exceeds maximum"):
            node.validate_config({"seconds": 4000})  # > 3600

    def test_config_validation_negative(self):
        node = DelayNode()
        with pytest.raises(Exception):  # Pydantic validation error
            node.validate_config({"seconds": -1})

    def test_execute_sync(self):
        node = DelayNode()
        config = node.validate_config({"seconds": 0.1})  # 100ms

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"data": "test"},
        )

        start = time.time()
        result = node.execute_sync(config, {}, ctx)
        elapsed = time.time() - start

        assert result.status == "completed"
        assert result.output_data["delayed_seconds"] == 0.1
        assert result.output_data["output_data"] == {"data": "test"}
        assert elapsed >= 0.09  # Allow some tolerance

    def test_execute_async(self):
        """Test async execution using asyncio.run."""
        import asyncio

        node = DelayNode()
        config = node.validate_config({"seconds": 0.1})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"data": "test"},
        )

        async def run():
            start = time.time()
            result = await node.execute_async(config, {}, ctx)
            elapsed = time.time() - start
            return result, elapsed

        result, elapsed = asyncio.run(run())

        assert result.status == "completed"
        assert result.output_data["delayed_seconds"] == 0.1
        assert elapsed >= 0.09


class TestTransformNode:
    """Tests for core.transform node."""

    def test_metadata(self):
        node = TransformNode()
        assert node.metadata.type == "core.transform"
        assert node.metadata.name == "Transform"
        assert "transform" in node.metadata.tags

    def test_config_validation(self):
        node = TransformNode()
        config = node.validate_config({"mappings": {"output1": "{{ input.value }}", "output2": "static"}})
        assert config.mappings["output1"] == "{{ input.value }}"
        assert config.mappings["output2"] == "static"

    def test_execute_simple_substitution(self):
        node = TransformNode()
        config = node.validate_config({"mappings": {"greeting": "Hello, {{ input.name }}!"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"name": "World"},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.status == "completed"
        assert result.output_data["transformed"]["greeting"] == "Hello, World!"
        assert result.output_data["output_data"]["greeting"] == "Hello, World!"
        assert result.output_data["output_data"]["name"] == "World"  # Pass-through

    def test_execute_context_variable_substitution(self):
        node = TransformNode()
        config = node.validate_config({"mappings": {"counter": "Count: {{ variables.count }}"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )
        ctx.set_variable("count", 42)

        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["transformed"]["counter"] == "Count: 42"

    def test_execute_node_result_substitution(self):
        node = TransformNode()
        config = node.validate_config({"mappings": {"prev_result": "Result: {{ results.task1 }}"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )
        ctx.set_node_result("task1", "success")

        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["transformed"]["prev_result"] == "Result: success"

    def test_execute_nested_access(self):
        node = TransformNode()
        config = node.validate_config({"mappings": {"deep": "Value: {{ input.config.nested.value }}"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={"config": {"nested": {"value": "deep_value"}}},
        )

        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["transformed"]["deep"] == "Value: deep_value"

    def test_execute_non_string_template(self):
        """Test that non-string values in mappings are passed through as-is."""
        node = TransformNode()
        # Config requires string values, but execute_sync handles non-strings in mappings
        config = node.validate_config({"mappings": {"direct": "42", "list": "[1, 2, 3]"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        # The _resolve_value method will return the template as-is if it's not a string
        # Actually, the config validation enforces strings, so this tests the fallback
        result = node.execute_sync(config, {}, ctx)
        assert result.output_data["transformed"]["direct"] == "42"
        assert result.output_data["transformed"]["list"] == "[1, 2, 3]"

    def test_execute_unresolved_template(self):
        """Test that unresolved templates return 'null'."""
        node = TransformNode()
        config = node.validate_config({"mappings": {"unresolved": "{{ variables.missing }}"}})

        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        ctx = ExecutionContext(
            execution_id="exec-1",
            workflow_id="test-workflow",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )

        result = node.execute_sync(config, {}, ctx)
        # Unresolved variables return "null"
        assert result.output_data["transformed"]["unresolved"] == "null"


class TestCoreNodesIntegration:
    """Integration tests for core nodes working together."""

    def test_all_core_nodes_registered(self):
        """Test that all 7 core nodes can be registered."""
        from flowengine.nodes.registry import NodeRegistry

        registry = NodeRegistry()
        register_core_nodes(registry)

        available = registry.list_available()
        assert len(available) == 7
        assert "core.start" in available
        assert "core.end" in available
        assert "core.task" in available
        assert "core.condition" in available
        assert "core.delay" in available
        assert "core.transform" in available
        assert "core.http" in available

    def test_workflow_with_all_core_nodes(self):
        """Test a workflow using all core node types."""
        yaml = """
        id: full-workflow
        name: Full Workflow
        version: "1"
        nodes:
          - id: start
            type: core.start
            config: {}
          - id: task
            type: core.task
            config:
              action: set_variable
              parameters:
                name: processed
                value: "done"
          - id: condition
            type: core.condition
            config:
              variable: variables.processed
              operator: "=="
              value: "done"
          - id: delay
            type: core.delay
            config:
              seconds: 0.01
          - id: transform
            type: core.transform
            config:
              mappings:
                result: "Processed: {{ variables.processed }}"
          - id: http
            type: core.http
            config:
              method: GET
              url: "https://example.com"
          - id: end
            type: core.end
            config: {}
        connections:
          - from: start
            to: task
          - from: task
            to: condition
          - from: condition
            to: delay
          - from: delay
            to: transform
          - from: transform
            to: http
          - from: http
            to: end
        """
        workflow = load_workflow_from_content(yaml)

        from flowengine.nodes.registry import get_node_registry
        register_core_nodes()

        registry = get_node_registry()
        compatibility = registry.check_workflow_compatibility([n.type for n in workflow.nodes])

        assert compatibility["executable"] is True
        assert len(compatibility["available_types"]) == 7

    def test_core_nodes_schema_types_not_implemented(self):
        """Test that the 3 schema-only types are known but not implemented."""
        from flowengine.nodes.registry import get_node_registry

        register_core_nodes()
        registry = get_node_registry()

        assert registry.is_known_type("core.parallel")
        assert registry.is_known_type("core.merge")
        assert registry.is_known_type("core.subworkflow")

        assert not registry.has_implementation("core.parallel")
        assert not registry.has_implementation("core.merge")
        assert not registry.has_implementation("core.subworkflow")

        # core.http is now implemented
        assert registry.is_known_type("core.http")
        assert registry.has_implementation("core.http")