from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from flowengine.workflow import (
    WorkflowDefinition,
    WorkflowLoadError,
    WorkflowValidationError,
    WorkflowFormatError,
    WorkflowNotFoundError,
    WorkflowSecurityError,
    load_workflow_from_file,
    load_workflow_from_content,
    validate_workflow_dict,
    validate_workflow,
    validate_workflow_or_raise,
    ValidationResult,
    WorkflowValidator,
    is_valid_node_type,
    get_valid_node_types,
)


VALID_WORKFLOW_YAML = """
id: test-workflow
name: Test Workflow
version: "1"
metadata:
  description: A test workflow
  tags: [test, demo]
  author: Test Author
nodes:
  - id: start
    type: core.start
    config: {}
  - id: task1
    type: core.task
    config:
      command: echo hello
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: task1
  - from: task1
    to: end
inputs:
  - name: input1
    type: string
    required: true
outputs:
  - name: output1
    type: string
execution:
  timeout_seconds: 60
  max_retries: 2
"""


MINIMAL_WORKFLOW_YAML = """
id: minimal
name: Minimal Workflow
version: "1"
nodes:
  - id: only
    type: core.start
    config: {}
"""


def test_load_valid_workflow_from_content():
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    assert isinstance(workflow, WorkflowDefinition)
    assert workflow.id == "test-workflow"
    assert workflow.name == "Test Workflow"
    assert workflow.format_version == "1"
    assert len(workflow.nodes) == 3
    assert len(workflow.connections) == 2
    assert len(workflow.inputs) == 1
    assert len(workflow.outputs) == 1


def test_load_valid_workflow_from_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(VALID_WORKFLOW_YAML)
        temp_path = Path(f.name)

    try:
        workflow = load_workflow_from_file(temp_path)
        assert workflow.id == "test-workflow"
        assert len(workflow.nodes) == 3
    finally:
        temp_path.unlink()


def test_load_minimal_workflow():
    workflow = load_workflow_from_content(MINIMAL_WORKFLOW_YAML)
    assert workflow.id == "minimal"
    assert len(workflow.nodes) == 1
    assert workflow.nodes[0].type == "core.start"


def test_reject_invalid_yaml():
    with pytest.raises(WorkflowFormatError) as exc_info:
        load_workflow_from_content("invalid: yaml: [")
    assert "Invalid YAML syntax" in str(exc_info.value)


def test_reject_empty_content():
    with pytest.raises(WorkflowFormatError) as exc_info:
        load_workflow_from_content("")
    assert "empty" in str(exc_info.value).lower()

    with pytest.raises(WorkflowFormatError):
        load_workflow_from_content("   \n  \n")


def test_reject_non_mapping_yaml():
    with pytest.raises(WorkflowFormatError) as exc_info:
        load_workflow_from_content("- item1\n- item2")
    assert "mapping" in str(exc_info.value).lower()


def test_reject_nonexistent_file():
    with pytest.raises(WorkflowNotFoundError):
        load_workflow_from_file("/nonexistent/path/workflow.yaml")


def test_reject_empty_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        temp_path = Path(f.name)

    try:
        with pytest.raises(WorkflowLoadError) as exc_info:
            load_workflow_from_file(temp_path)
        assert "empty" in str(exc_info.value).lower()
    finally:
        temp_path.unlink()


def test_reject_large_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write("x" * 2000000)  # 2MB
        temp_path = Path(f.name)

    try:
        with pytest.raises(WorkflowLoadError) as exc_info:
            load_workflow_from_file(temp_path, max_file_size=1024)
        assert "exceeds maximum size" in str(exc_info.value)
    finally:
        temp_path.unlink()


def test_reject_large_content():
    large_content = "x" * 2000000
    with pytest.raises(WorkflowLoadError) as exc_info:
        load_workflow_from_content(large_content, max_content_size=1024)
    assert "exceeds maximum size" in str(exc_info.value)


def test_reject_duplicate_node_ids():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: core.start
    config: {}
  - id: node1
    type: core.end
    config: {}
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)
    assert "Duplicate node id" in str(exc_info.value)


def test_reject_unknown_node_type():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: unknown.type
    config: {}
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)
    assert "unknown type" in str(exc_info.value).lower()


def test_reject_invalid_node_id_format():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: "123invalid"
    type: core.start
    config: {}
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)


def test_reject_invalid_node_type_format():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: "123invalid"
    config: {}
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)


def test_reject_unknown_connection_reference():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: core.start
    config: {}
connections:
  - from: node1
    to: nonexistent
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)
    assert "unknown node" in str(exc_info.value).lower()


def test_reject_circular_dependency():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: core.task
    config: {}
  - id: node2
    type: core.task
    config: {}
connections:
  - from: node1
    to: node2
  - from: node2
    to: node1
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)
    assert "Circular dependency" in str(exc_info.value)


def test_reject_self_loop():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: core.task
    config: {}
connections:
  - from: node1
    to: node1
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)
    assert "Circular dependency" in str(exc_info.value)


def test_reject_three_node_cycle():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: core.task
    config: {}
  - id: node2
    type: core.task
    config: {}
  - id: node3
    type: core.task
    config: {}
connections:
  - from: node1
    to: node2
  - from: node2
    to: node3
  - from: node3
    to: node1
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)
    assert "Circular dependency" in str(exc_info.value)


def test_workflow_without_nodes_rejected():
    yaml_content = """
id: test
name: Test
version: "1"
nodes: []
"""
    with pytest.raises(WorkflowValidationError):
        load_workflow_from_content(yaml_content)


def test_workflow_with_multiple_paths():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: branch1
    type: core.task
    config: {}
  - id: branch2
    type: core.task
    config: {}
  - id: merge
    type: core.merge
    config: {}
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: branch1
  - from: start
    to: branch2
  - from: branch1
    to: merge
  - from: branch2
    to: merge
  - from: merge
    to: end
"""
    workflow = load_workflow_from_content(yaml_content)
    assert len(workflow.nodes) == 5
    assert len(workflow.connections) == 5


def test_topological_order():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: a
    type: core.task
    config: {}
  - id: b
    type: core.task
    config: {}
  - id: c
    type: core.task
    config: {}
connections:
  - from: a
    to: b
  - from: b
    to: c
"""
    workflow = load_workflow_from_content(yaml_content)
    # Should load without cycle error


def test_invalid_inputs_outputs():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: core.start
    config: {}
inputs:
  - name: input1
    type: string
  - name: input1  # duplicate
    type: integer
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)
    assert "Duplicate input name" in str(exc_info.value)


def test_invalid_outputs():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: node1
    type: core.start
    config: {}
outputs:
  - name: output1
    type: string
  - name: output1  # duplicate
    type: integer
"""
    with pytest.raises(WorkflowValidationError) as exc_info:
        load_workflow_from_content(yaml_content)
    assert "Duplicate output name" in str(exc_info.value)


def test_encoding_error():
    with tempfile.NamedTemporaryFile(mode="wb", suffix=".yaml", delete=False) as f:
        f.write(b"\xff\xfe")  # Invalid UTF-8
        temp_path = Path(f.name)

    try:
        with pytest.raises(WorkflowLoadError) as exc_info:
            load_workflow_from_file(temp_path, encoding="utf-8")
        assert "encoding" in str(exc_info.value).lower()
    finally:
        temp_path.unlink()


def test_path_traversal_blocked():
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        # Create a file outside base_dir
        outside = base.parent / "outside.yaml"
        outside.write_text("id: test\nname: Test\nversion: '1'\nnodes:\n  - id: n\n    type: core.start\n    config: {}")

        with pytest.raises(WorkflowSecurityError):
            load_workflow_from_file(outside, base_dir=base)

        outside.unlink()


def test_valid_node_types():
    assert is_valid_node_type("core.start")
    assert is_valid_node_type("core.end")
    assert is_valid_node_type("core.task")
    assert is_valid_node_type("core.condition")
    assert is_valid_node_type("core.parallel")
    assert is_valid_node_type("core.merge")
    assert is_valid_node_type("core.delay")
    assert is_valid_node_type("core.http")
    assert is_valid_node_type("core.transform")
    assert is_valid_node_type("core.subworkflow")
    assert not is_valid_node_type("unknown.type")
    assert not is_valid_node_type("")

    types = get_valid_node_types()
    assert isinstance(types, frozenset)
    assert "core.start" in types


def test_validate_workflow_dict():
    data = {
        "id": "test",
        "name": "Test",
        "version": "1",
        "nodes": [{"id": "n", "type": "core.start", "config": {}}],
    }
    workflow = validate_workflow_dict(data)
    assert workflow.id == "test"


def test_validate_workflow_dict_rejects_invalid():
    data = {
        "id": "test",
        "name": "Test",
        "version": "1",
        "nodes": [],  # empty nodes
    }
    with pytest.raises(WorkflowValidationError):
        validate_workflow_dict(data)


def test_validation_result():
    result = ValidationResult(valid=True)
    assert bool(result) is True

    result.add_error("test error")
    assert bool(result) is False
    assert "test error" in result.errors

    result2 = ValidationResult(valid=False, errors=["error2"])
    result.merge(result2)
    assert "error2" in result.errors


def test_workflow_validator():
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    validator = WorkflowValidator()
    result = validator.validate(workflow)
    assert result.valid is True


def test_workflow_validator_catches_cycle():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: a
    type: core.task
    config: {}
  - id: b
    type: core.task
    config: {}
connections:
  - from: a
    to: b
  - from: b
    to: a
"""
    # Load without semantic validation so validator can catch the cycle
    workflow = load_workflow_from_content(yaml_content, validate_semantics=False)
    validator = WorkflowValidator()
    result = validator.validate(workflow)
    assert result.valid is False
    assert any("Circular" in e for e in result.errors)


def test_workflow_validator_max_nodes():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
"""
    for i in range(10):
        yaml_content += f"  - id: n{i}\n    type: core.task\n    config: {{}}\n"

    workflow = load_workflow_from_content(yaml_content)
    validator = WorkflowValidator(max_nodes=5)
    result = validator.validate(workflow)
    assert result.valid is False
    assert any("exceeds maximum node count" in e for e in result.errors)


def test_workflow_validator_max_connections():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: a
    type: core.task
    config: {}
  - id: b
    type: core.task
    config: {}
connections:
"""
    for i in range(10):
        yaml_content += f"  - from: a\n    to: b\n"

    workflow = load_workflow_from_content(yaml_content)
    validator = WorkflowValidator(max_connections=5)
    result = validator.validate(workflow)
    assert result.valid is False
    assert any("exceeds maximum connection count" in e for e in result.errors)


def test_validate_workflow_or_raise():
    workflow = load_workflow_from_content(VALID_WORKFLOW_YAML)
    validate_workflow_or_raise(workflow)  # Should not raise

    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: a
    type: core.task
    config: {}
  - id: b
    type: core.task
    config: {}
connections:
  - from: a
    to: b
  - from: b
    to: a
"""
    # Load without semantic validation so validator can catch the cycle
    workflow = load_workflow_from_content(yaml_content, validate_semantics=False)
    with pytest.raises(WorkflowValidationError):
        validate_workflow_or_raise(workflow)


def test_unreachable_nodes_warning():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: connected
    type: core.task
    config: {}
  - id: unreachable
    type: core.task
    config: {}
connections:
  - from: start
    to: connected
"""
    workflow = load_workflow_from_content(yaml_content)
    validator = WorkflowValidator()
    result = validator.validate(workflow)
    assert result.valid is True
    # Unreachable nodes should be a warning, not an error


def test_input_output_overlap_warning():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: n
    type: core.start
    config: {}
inputs:
  - name: shared
    type: string
outputs:
  - name: shared
    type: string
"""
    workflow = load_workflow_from_content(yaml_content)
    validator = WorkflowValidator()
    result = validator.validate(workflow)
    assert result.valid is True
    assert any("overlap" in w.lower() for w in result.warnings)


def test_node_with_condition():
    yaml_content = """
id: test
name: Test
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: task
    type: core.task
    config: {}
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: task
    condition: "input.value > 0"
  - from: task
    to: end
"""
    workflow = load_workflow_from_content(yaml_content)
    assert len(workflow.connections) == 2
    assert workflow.connections[0].condition == "input.value > 0"


def test_execution_config_defaults():
    workflow = load_workflow_from_content(MINIMAL_WORKFLOW_YAML)
    assert workflow.execution.timeout_seconds == 300
    assert workflow.execution.max_retries == 3
    assert workflow.execution.retry_delay_seconds == 5
    assert workflow.execution.continue_on_error is False


def test_metadata_defaults():
    workflow = load_workflow_from_content(MINIMAL_WORKFLOW_YAML)
    assert workflow.metadata.description == ""
    assert workflow.metadata.tags == []
    assert workflow.metadata.author is None
    assert workflow.metadata.version == "1"