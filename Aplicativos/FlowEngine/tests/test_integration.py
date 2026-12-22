from __future__ import annotations

import pytest

from flowengine.nodes import register_core_nodes
from flowengine.nodes.registry import get_node_registry, reset_node_registry
from flowengine.workflow import load_workflow_from_content, validate_workflow
from flowengine.workflow.validator import WorkflowValidator


# Workflows for testing
WORKFLOW_ALL_IMPLEMENTED = """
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
      action: noop
  - id: condition
    type: core.condition
    config:
      variable: input.value
      operator: "=="
      value: "test"
  - id: delay
    type: core.delay
    config:
      seconds: 0.1
  - id: transform
    type: core.transform
    config:
      mappings:
        result: "Done"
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
    to: end
"""

WORKFLOW_MISSING_IMPLEMENTATION = """
id: partial-workflow
name: Partial Workflow
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: task
    type: core.task
    config:
      action: noop
  - id: parallel
    type: core.parallel
    config: {}
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: task
  - from: task
    to: parallel
  - from: parallel
    to: end
"""

WORKFLOW_UNKNOWN_TYPE = """
id: unknown-workflow
name: Unknown Workflow
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: custom
    type: custom.unknown
    config: {}
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: custom
  - from: custom
    to: end
"""

WORKFLOW_NO_IMPLEMENTATIONS = """
id: schema-only-workflow
name: Schema Only Workflow
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: parallel
    type: core.parallel
    config: {}
  - id: merge
    type: core.merge
    config: {}
  - id: http
    type: core.http
    config: {}
  - id: subworkflow
    type: core.subworkflow
    config: {}
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: parallel
  - from: parallel
    to: merge
  - from: merge
    to: http
  - from: http
    to: subworkflow
  - from: subworkflow
    to: end
"""


def test_loader_validator_registry_integration_all_implemented():
    """Test full integration: Loader → Validator → Registry with all implementations."""
    reset_node_registry()
    register_core_nodes()

    # Load workflow
    workflow = load_workflow_from_content(WORKFLOW_ALL_IMPLEMENTED)
    assert workflow.id == "full-workflow"
    assert len(workflow.nodes) == 6

    # Validate with implementation checking
    validator = WorkflowValidator(check_implementations=True)
    result = validator.validate(workflow)

    assert result.valid is True
    # Should have warnings about executable types
    assert any("Executable node types" in w for w in result.warnings)

    # Check registry compatibility
    registry = get_node_registry()
    compatibility = registry.check_workflow_compatibility([n.type for n in workflow.nodes])

    assert compatibility["executable"] is True
    assert compatibility["unknown_types"] == []
    assert compatibility["missing_implementations"] == []
    assert len(compatibility["available_types"]) == 6


def test_loader_validator_registry_missing_implementation():
    """Test integration with missing implementation (core.parallel)."""
    reset_node_registry()
    register_core_nodes()

    workflow = load_workflow_from_content(WORKFLOW_MISSING_IMPLEMENTATION)

    # Structural validation should pass (core.parallel is a known type)
    validator = WorkflowValidator(check_implementations=False)
    result = validator.validate(workflow)
    assert result.valid is True

    # Implementation validation should warn
    validator = WorkflowValidator(check_implementations=True)
    result = validator.validate(workflow)

    assert result.valid is True  # Still structurally valid
    assert any("core.parallel" in w and "no executable implementation" in w for w in result.warnings)

    # Registry check
    registry = get_node_registry()
    compatibility = registry.check_workflow_compatibility([n.type for n in workflow.nodes])

    assert compatibility["executable"] is False
    assert "core.parallel" in compatibility["missing_implementations"]
    assert "core.parallel" not in compatibility["available_types"]


def test_loader_validator_registry_unknown_type():
    """Test integration with unknown type (not in schema) at validator level."""
    reset_node_registry()
    register_core_nodes()

    # Create workflow definition manually to bypass loader validation
    from flowengine.workflow.models import WorkflowDefinition, WorkflowNode, WorkflowConnection

    workflow = WorkflowDefinition(
        id="unknown-workflow",
        name="Unknown Workflow",
        format_version="1",
        nodes=[
            WorkflowNode(id="start", type="core.start", config={}),
            WorkflowNode(id="custom", type="custom.unknown", config={}),
            WorkflowNode(id="end", type="core.end", config={}),
        ],
        connections=[
            WorkflowConnection.model_validate({"from": "start", "to": "custom"}),
            WorkflowConnection.model_validate({"from": "custom", "to": "end"}),
        ],
    )

    # Should fail validation - unknown type
    validator = WorkflowValidator(check_implementations=True)
    result = validator.validate(workflow)

    assert result.valid is False
    assert any("Unknown node type 'custom.unknown'" in e for e in result.errors)

    # Registry check
    registry = get_node_registry()
    compatibility = registry.check_workflow_compatibility([n.type for n in workflow.nodes])

    assert compatibility["executable"] is False
    assert "custom.unknown" in compatibility["unknown_types"]
    assert "custom.unknown" not in compatibility["known_types"]


def test_loader_validator_registry_no_implementations():
    """Test workflow with only schema-defined types, no implementations."""
    reset_node_registry()
    register_core_nodes()

    workflow = load_workflow_from_content(WORKFLOW_NO_IMPLEMENTATIONS)

    # Structural validation passes
    validator = WorkflowValidator(check_implementations=False)
    result = validator.validate(workflow)
    assert result.valid is True

    # Implementation validation warns about all missing
    validator = WorkflowValidator(check_implementations=True)
    result = validator.validate(workflow)

    assert result.valid is True  # Structurally valid
    missing = [w for w in result.warnings if "no executable implementation" in w]
    assert len(missing) == 3  # parallel, merge, subworkflow (http is now implemented)

    # Registry check
    registry = get_node_registry()
    compatibility = registry.check_workflow_compatibility([n.type for n in workflow.nodes])

    assert compatibility["executable"] is False
    assert set(compatibility["missing_implementations"]) == {"core.parallel", "core.merge", "core.subworkflow"}
    assert set(compatibility["available_types"]) == {"core.start", "core.end", "core.http"}


def test_validator_without_registry_check():
    """Test that validator works without implementation checking (backwards compat)."""
    reset_node_registry()
    # Don't register core nodes

    workflow = load_workflow_from_content(WORKFLOW_ALL_IMPLEMENTED)

    # Default validator doesn't check implementations
    validator = WorkflowValidator()
    result = validator.validate(workflow)

    assert result.valid is True
    # No warnings about implementations
    impl_warnings = [w for w in result.warnings if "implementation" in w.lower()]
    assert len(impl_warnings) == 0


def test_validate_workflow_convenience_function():
    """Test the validate_workflow convenience function with implementations."""
    reset_node_registry()
    register_core_nodes()

    workflow = load_workflow_from_content(WORKFLOW_MISSING_IMPLEMENTATION)

    # With implementation checking
    result = validate_workflow(workflow, check_implementations=True)
    assert result.valid is True
    assert any("core.parallel" in w for w in result.warnings)

    # Without implementation checking
    result = validate_workflow(workflow, check_implementations=False)
    assert result.valid is True
    impl_warnings = [w for w in result.warnings if "implementation" in w.lower()]
    assert len(impl_warnings) == 0


def test_schema_endpoint_includes_implementation_info():
    """Test that schema information includes implementation availability."""
    reset_node_registry()
    register_core_nodes()

    from flowengine.nodes.registry import get_node_registry
    from flowengine.workflow import WorkflowDefinition

    registry = get_node_registry()
    known_types = registry.list_known()
    available_types = registry.list_available()
    missing = sorted(set(known_types) - set(available_types))

    assert len(known_types) == 10
    assert len(available_types) == 7
    assert missing == ["core.merge", "core.parallel", "core.subworkflow"]


def test_workflow_with_condition_branching():
    """Test workflow with condition node that branches."""
    reset_node_registry()
    register_core_nodes()

    yaml = """
    id: branch-workflow
    name: Branch Workflow
    version: "1"
    nodes:
      - id: start
        type: core.start
        config: {}
      - id: check
        type: core.condition
        config:
          variable: input.enabled
          operator: "is_true"
      - id: task_true
        type: core.task
        config:
          action: set_variable
          parameters:
            name: path
            value: "true_branch"
      - id: task_false
        type: core.task
        config:
          action: set_variable
          parameters:
            name: path
            value: "false_branch"
      - id: end
        type: core.end
        config: {}
    connections:
      - from: start
        to: check
      - from: check
        to: task_true
        condition: "true"
      - from: check
        to: task_false
        condition: "false"
      - from: task_true
        to: end
      - from: task_false
        to: end
    """
    workflow = load_workflow_from_content(yaml)

    # Structural validation
    validator = WorkflowValidator()
    result = validator.validate(workflow)
    assert result.valid is True

    # Implementation validation
    validator = WorkflowValidator(check_implementations=True)
    result = validator.validate(workflow)
    assert result.valid is True

    # All node types should be available
    registry = get_node_registry()
    compatibility = registry.check_workflow_compatibility([n.type for n in workflow.nodes])
    assert compatibility["executable"] is True


def test_validate_workflow_or_raise():
    """Test validate_workflow_or_raise with implementation checking."""
    reset_node_registry()
    register_core_nodes()

    from flowengine.workflow import validate_workflow_or_raise
    from flowengine.workflow.exceptions import WorkflowValidationError
    from flowengine.workflow.models import WorkflowDefinition, WorkflowNode, WorkflowConnection

    # Valid workflow
    workflow = load_workflow_from_content(WORKFLOW_ALL_IMPLEMENTED)
    validate_workflow_or_raise(workflow, check_implementations=True)  # Should not raise

    # Invalid workflow (unknown type) - create manually to bypass loader
    workflow = WorkflowDefinition(
        id="unknown-workflow",
        name="Unknown Workflow",
        format_version="1",
        nodes=[
            WorkflowNode(id="start", type="core.start", config={}),
            WorkflowNode(id="custom", type="custom.unknown", config={}),
            WorkflowNode(id="end", type="core.end", config={}),
        ],
        connections=[
            WorkflowConnection.model_validate({"from": "start", "to": "custom"}),
            WorkflowConnection.model_validate({"from": "custom", "to": "end"}),
        ],
    )
    with pytest.raises(WorkflowValidationError):
        validate_workflow_or_raise(workflow, check_implementations=True)


def test_multiple_workflows_isolated_registry():
    """Test that registry state doesn't leak between workflows."""
    reset_node_registry()
    register_core_nodes()

    registry = get_node_registry()

    # First workflow
    wf1 = load_workflow_from_content(WORKFLOW_ALL_IMPLEMENTED)
    compat1 = registry.check_workflow_compatibility([n.type for n in wf1.nodes])
    assert compat1["executable"] is True

    # Second workflow with missing implementation
    wf2 = load_workflow_from_content(WORKFLOW_MISSING_IMPLEMENTATION)
    compat2 = registry.check_workflow_compatibility([n.type for n in wf2.nodes])
    assert compat2["executable"] is False

    # Registry unchanged
    assert registry.has_implementation("core.task")
    assert not registry.has_implementation("core.parallel")