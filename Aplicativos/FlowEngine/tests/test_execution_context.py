from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from flowengine.nodes import register_core_nodes
from flowengine.runtime.execution_context import ExecutionContext, create_execution_context
from flowengine.workflow import WorkflowDefinition, load_workflow_from_content
from flowengine.workflow.validator import WorkflowValidator, validate_workflow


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


def test_execution_context_creation():
    """Test basic execution context creation."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {"input": "value"}, execution_id="test-exec")

    assert ctx.execution_id == "test-exec"
    assert ctx.workflow_id == "test-workflow"
    assert ctx.workflow_version == "1"  # Stored as string in model
    assert ctx.input_data == {"input": "value"}
    assert ctx.status == "pending"
    assert ctx.error is None
    assert ctx.variables == {}
    assert ctx.node_results == {}
    assert ctx.outputs == {}


def test_execution_context_auto_generates_id():
    """Test that execution_id is auto-generated if not provided."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})

    assert ctx.execution_id is not None
    assert len(ctx.execution_id) > 0


def test_execution_context_isolation():
    """Test that multiple execution contexts are isolated."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)

    ctx1 = create_execution_context(workflow, {"data": "ctx1"})
    ctx2 = create_execution_context(workflow, {"data": "ctx2"})

    ctx1.set_variable("var", "value1")
    ctx2.set_variable("var", "value2")

    assert ctx1.get_variable("var") == "value1"
    assert ctx2.get_variable("var") == "value2"
    assert ctx1.get_variable("var") != ctx2.get_variable("var")


def test_execution_context_variables():
    """Test variable operations."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})

    ctx.set_variable("counter", 0)
    assert ctx.get_variable("counter") == 0
    assert ctx.get_variable("missing", "default") == "default"

    ctx.set_variable("counter", 1)
    assert ctx.get_variable("counter") == 1

    all_vars = ctx.get_variables()
    assert all_vars["counter"] == 1


def test_execution_context_node_results():
    """Test node result operations."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})

    ctx.set_node_result("task1", {"output": "result1"})
    assert ctx.get_node_result("task1") == {"output": "result1"}
    assert ctx.get_node_result("missing", "default") == "default"

    all_results = ctx.get_node_results()
    assert all_results["task1"] == {"output": "result1"}


def test_execution_context_outputs():
    """Test output operations."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})

    ctx.set_output("final_result", "done")
    assert ctx.get_output("final_result") == "done"
    assert ctx.get_output("missing", "default") == "default"

    all_outputs = ctx.get_outputs()
    assert all_outputs["final_result"] == "done"


def test_execution_context_status_transitions():
    """Test status transitions."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})

    assert ctx.status == "pending"

    ctx.set_status("running")
    assert ctx.status == "running"
    assert ctx.finished_at is None

    ctx.set_status("completed")
    assert ctx.status == "completed"
    assert ctx.finished_at is not None

    # Test error status
    ctx2 = create_execution_context(workflow, {})
    ctx2.set_error("Something failed")
    assert ctx2.status == "failed"
    assert ctx2.error == "Something failed"
    assert ctx2.finished_at is not None


def test_execution_context_invalid_status():
    """Test that invalid status raises ValueError."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})

    with pytest.raises(ValueError):
        ctx.set_status("invalid_status")


def test_execution_context_serialization():
    """Test serialization and deserialization."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {"input": "test"}, execution_id="exec-123")
    ctx.set_variable("var", "value")
    ctx.set_node_result("task1", {"result": "ok"})
    ctx.set_output("final", "done")
    ctx.set_status("running")

    # Test to_dict
    data = ctx.to_dict()
    assert data["execution_id"] == "exec-123"
    assert data["workflow_id"] == "test-workflow"
    assert data["input_data"] == {"input": "test"}
    assert data["variables"]["var"] == "value"
    assert data["node_results"]["task1"] == {"result": "ok"}
    assert data["outputs"]["final"] == "done"
    assert data["status"] == "running"

    # Test to_json
    json_str = ctx.to_json()
    assert isinstance(json_str, str)
    parsed = json.loads(json_str)
    assert parsed["execution_id"] == "exec-123"

    # Test from_json
    ctx2 = ExecutionContext.from_json(json_str, workflow)
    assert ctx2.execution_id == "exec-123"
    assert ctx2.get_variable("var") == "value"
    assert ctx2.get_node_result("task1") == {"result": "ok"}
    assert ctx2.get_output("final") == "done"
    assert ctx2.status == "running"


def test_execution_context_from_dict():
    """Test deserialization from dict."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    data = {
        "execution_id": "exec-456",
        "workflow_id": "test-workflow",
        "workflow_version": 1,
        "input_data": {"x": 1},
        "variables": {"y": 2},
        "node_results": {"task1": {"z": 3}},
        "outputs": {"result": 4},
        "status": "completed",
        "error": None,
        "started_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "metadata": {"source": "test"},
    }

    ctx = ExecutionContext.from_dict(data, workflow)
    assert ctx.execution_id == "exec-456"
    assert ctx.get_variable("y") == 2
    assert ctx.get_node_result("task1") == {"z": 3}
    assert ctx.get_output("result") == 4
    assert ctx.status == "completed"


def test_execution_context_thread_safety():
    """Test that execution context operations are thread-safe."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})
    errors = []

    def writer(thread_id):
        try:
            for i in range(100):
                ctx.set_variable(f"key_{thread_id}_{i}", i)
                ctx.set_node_result(f"node_{thread_id}_{i}", {"data": i})
                ctx.set_output(f"out_{thread_id}_{i}", i)
                time.sleep(0.0001)
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    # Verify all data was written
    for i in range(5):
        for j in range(100):
            assert ctx.get_variable(f"key_{i}_{j}") == j
            assert ctx.get_node_result(f"node_{i}_{j}") == {"data": j}
            assert ctx.get_output(f"out_{i}_{j}") == j


def test_execution_context_metadata():
    """Test metadata operations."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})

    ctx.add_metadata("correlation_id", "corr-123")
    ctx.add_metadata("retry_count", 0)

    assert ctx.get_metadata("correlation_id") == "corr-123"
    assert ctx.get_metadata("retry_count") == 0
    assert ctx.get_metadata("missing", "default") == "default"


def test_execution_context_workflow_definition_reference():
    """Test that workflow definition is properly referenced."""
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    ctx = create_execution_context(workflow, {})

    assert ctx.workflow_definition is workflow
    assert ctx.workflow_definition.id == "test-workflow"
    assert len(ctx.workflow_definition.nodes) == 3


class TestExecutionContextIntegration:
    """Integration tests for execution context with validator."""

    def test_validator_with_execution_context(self):
        """Test that validator can work with execution context."""
        workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
        validator = WorkflowValidator(check_implementations=True)
        result = validator.validate(workflow)

        assert result.valid is True

        # Create execution context
        ctx = create_execution_context(workflow, {"test": "input"})
        assert ctx.workflow_definition == workflow

    def test_execution_context_with_validator_warnings(self):
        """Test execution context with workflow that has warnings."""
        yaml_with_warning = """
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
        connections:
          - from: start
            to: task1
        """
        workflow = load_workflow_from_content(yaml_with_warning)
        validator = WorkflowValidator(check_implementations=True)
        result = validator.validate(workflow)

        # Should have warning about no end node or executable types
        assert len(result.warnings) > 0

        ctx = create_execution_context(workflow, {})
        assert ctx.workflow_definition == workflow