from __future__ import annotations

import asyncio
import threading
from typing import Any

import pytest

from flowengine.nodes import (
    NodeConfig,
    NodeExecutionResult,
    NodeInput,
    NodeInterface,
    NodeMetadata,
    NodeOutput,
    NodeRegistry,
    register_core_nodes,
    reset_node_registry,
)
from flowengine.runtime import (
    ExecutionContext,
    ExecutionResult,
    WorkflowEngine,
    WorkflowGraph,
)
from flowengine.workflow import (
    WorkflowConnection,
    WorkflowConnectionError,
    WorkflowCycleError,
    WorkflowDefinition,
    WorkflowNode,
    load_workflow_from_content,
)


@pytest.fixture(autouse=True)
def _clean_registry():
    reset_node_registry()
    register_core_nodes()
    yield
    reset_node_registry()


# ---------------------------------------------------------------------------
# 1-3: Graph & Topological Ordering
# ---------------------------------------------------------------------------


def test_graph_topological_order_diamond():
    wf = load_workflow_from_content(
        """
id: diamond-wf
name: Diamond
version: "1"
nodes:
  - id: start
    type: core.start
  - id: left
    type: core.task
    config: {action: noop}
  - id: right
    type: core.task
    config: {action: noop}
  - id: end
    type: core.end
connections:
  - from: start
    to: left
  - from: start
    to: right
  - from: left
    to: end
  - from: right
    to: end
"""
    )
    graph = WorkflowGraph(wf)
    order = graph.topological_order()
    assert order[0] == "start"
    assert order[-1] == "end"
    assert set(order[1:3]) == {"left", "right"}
    assert graph.start_nodes() == ["start"]
    assert graph.end_nodes() == ["end"]


def test_graph_cycle_detection_raises():
    wf = WorkflowDefinition(
        id="cycle-wf",
        name="Cycle",
        nodes=[
            WorkflowNode(id="a", type="core.task"),
            WorkflowNode(id="b", type="core.task"),
        ],
        connections=[
            WorkflowConnection(**{"from": "a", "to": "b"}),
            WorkflowConnection(**{"from": "b", "to": "a"}),
        ],
    )
    with pytest.raises(WorkflowCycleError, match="Circular dependency"):
        WorkflowGraph(wf)


def test_graph_missing_node_ref_raises():
    wf = WorkflowDefinition(
        id="bad-ref",
        name="Bad Ref",
        nodes=[WorkflowNode(id="a", type="core.start")],
        connections=[WorkflowConnection(**{"from": "a", "to": "missing"})],
    )
    with pytest.raises(WorkflowConnectionError, match="unknown target node"):
        WorkflowGraph(wf)


# ---------------------------------------------------------------------------
# 4-7: Linear Execution & Data Flow
# ---------------------------------------------------------------------------


def test_linear_workflow_sync_execution():
    wf = load_workflow_from_content(
        """
id: linear-wf
name: Linear
version: "1"
nodes:
  - id: start
    type: core.start
  - id: task1
    type: core.task
    config:
      action: noop
  - id: end
    type: core.end
connections:
  - from: start
    to: task1
  - from: task1
    to: end
"""
    )
    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {"greeting": "hello", "count": 3})

    assert isinstance(result, ExecutionResult)
    assert result.status == "completed"
    assert result.execution_order == ["start", "task1", "end"]
    assert result.outputs == {"greeting": "hello", "count": 3}
    assert all(s.status == "completed" for s in result.steps.values())


def test_data_flow_start_transform_end():
    wf = load_workflow_from_content(
        """
id: transform-flow
name: Transform Flow
version: "1"
nodes:
  - id: start
    type: core.start
  - id: fmt
    type: core.transform
    config:
      mappings:
        message: "Hello {{ input.user }}"
  - id: end
    type: core.end
connections:
  - from: start
    to: fmt
  - from: fmt
    to: end
"""
    )
    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {"user": "Maria"})

    assert result.status == "completed"
    assert result.outputs["user"] == "Maria"
    assert result.outputs["message"] == "Hello Maria"


def test_task_node_actions_across_steps():
    wf = load_workflow_from_content(
        """
id: task-actions
name: Task Actions
version: "1"
nodes:
  - id: start
    type: core.start
  - id: set_var
    type: core.task
    config:
      action: set_variable
      parameters: {name: score, value: 10}
  - id: inc_var
    type: core.task
    config:
      action: increment
      parameters: {name: score}
  - id: append_item
    type: core.task
    config:
      action: append
      parameters: {name: log, item: "done"}
  - id: end
    type: core.end
connections:
  - from: start
    to: set_var
  - from: set_var
    to: inc_var
  - from: inc_var
    to: append_item
  - from: append_item
    to: end
"""
    )
    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {"ok": True})

    assert result.status == "completed"
    assert result.variables["score"] == 11
    assert result.variables["log"] == ["done"]
    assert result.outputs == {"ok": True}


def test_transform_uses_variables_and_node_results():
    wf = load_workflow_from_content(
        """
id: results-ref
name: Results Ref
version: "1"
nodes:
  - id: start
    type: core.start
  - id: calc
    type: core.task
    config:
      action: set_variable
      parameters: {name: total, value: 42}
  - id: fmt
    type: core.transform
    config:
      mappings:
        summary: "total={{ variables.total }}, prev={{ results.calc.result }}"
  - id: end
    type: core.end
connections:
  - from: start
    to: calc
  - from: calc
    to: fmt
  - from: fmt
    to: end
"""
    )
    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {})

    assert result.status == "completed"
    assert result.outputs["summary"] == "total=42, prev=42"


# ---------------------------------------------------------------------------
# 8-11: Condition Routing & Branch Skipping
# ---------------------------------------------------------------------------


def _branching_workflow() -> WorkflowDefinition:
    return load_workflow_from_content(
        """
id: branch-wf
name: Branching
version: "1"
nodes:
  - id: start
    type: core.start
  - id: check
    type: core.condition
    config:
      variable: input.amount
      operator: ">"
      value: 100
  - id: high_task
    type: core.task
    config:
      action: set_variable
      parameters: {name: tier, value: "high"}
  - id: low_task
    type: core.task
    config:
      action: set_variable
      parameters: {name: tier, value: "low"}
  - id: end
    type: core.end
connections:
  - from: start
    to: check
  - from: check
    to: high_task
    condition: "true"
  - from: check
    to: low_task
    condition: "false"
  - from: high_task
    to: end
  - from: low_task
    to: end
"""
    )


def test_condition_true_branch_skips_false_branch():
    engine = WorkflowEngine()
    result = engine.execute_sync(_branching_workflow(), {"amount": 250})

    assert result.status == "completed"
    assert result.variables["tier"] == "high"
    assert result.steps["high_task"].status == "completed"
    assert result.steps["low_task"].status == "skipped"
    assert result.steps["end"].status == "completed"


def test_condition_false_branch_skips_true_branch():
    engine = WorkflowEngine()
    result = engine.execute_sync(_branching_workflow(), {"amount": 50})

    assert result.status == "completed"
    assert result.variables["tier"] == "low"
    assert result.steps["low_task"].status == "completed"
    assert result.steps["high_task"].status == "skipped"
    assert result.steps["end"].status == "completed"


def test_condition_expression_safe_without_eval():
    wf = load_workflow_from_content(
        """
id: safe-cond
name: Safe Condition
version: "1"
nodes:
  - id: start
    type: core.start
  - id: check
    type: core.condition
    config:
      expression: "{{ input.x }} >= 10 and {{ input.active }} == true"
  - id: yes_node
    type: core.task
    config:
      action: set_variable
      parameters: {name: passed, value: true}
  - id: no_node
    type: core.task
    config:
      action: set_variable
      parameters: {name: passed, value: false}
connections:
  - from: start
    to: check
  - from: check
    to: yes_node
    condition: "true"
  - from: check
    to: no_node
    condition: "false"
"""
    )
    engine = WorkflowEngine()
    res_ok = engine.execute_sync(wf, {"x": 15, "active": True})
    assert res_ok.status == "completed"
    assert res_ok.variables["passed"] is True
    assert res_ok.steps["no_node"].status == "skipped"

    # Injection attempt in expression must safely evaluate to false
    wf_inj = load_workflow_from_content(
        """
id: inj-cond
name: Injection Condition
version: "1"
nodes:
  - id: check
    type: core.condition
    config:
      expression: "__import__('os').system('echo pwned')"
  - id: yes_node
    type: core.task
    config: {action: noop}
  - id: no_node
    type: core.task
    config: {action: noop}
connections:
  - from: check
    to: yes_node
    condition: "true"
  - from: check
    to: no_node
    condition: "false"
"""
    )
    res_inj = engine.execute_sync(wf_inj, {})
    assert res_inj.status == "completed"
    assert res_inj.steps["yes_node"].status == "skipped"
    assert res_inj.steps["no_node"].status == "completed"


def test_cascading_skip_on_untaken_branch():
    wf = load_workflow_from_content(
        """
id: cascade-skip
name: Cascade Skip
version: "1"
nodes:
  - id: check
    type: core.condition
    config:
      variable: input.go
      operator: is_true
  - id: step1
    type: core.task
    config: {action: noop}
  - id: step2
    type: core.task
    config: {action: noop}
connections:
  - from: check
    to: step1
    condition: "true"
  - from: step1
    to: step2
"""
    )
    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {"go": False})
    assert result.status == "completed"
    assert result.steps["step1"].status == "skipped"
    assert result.steps["step2"].status == "skipped"


# ---------------------------------------------------------------------------
# 12-13: DelayNode Sync & Async
# ---------------------------------------------------------------------------


def test_delay_node_sync():
    wf = load_workflow_from_content(
        """
id: delay-sync
name: Delay Sync
version: "1"
nodes:
  - id: start
    type: core.start
  - id: wait
    type: core.delay
    config: {seconds: 0.01}
  - id: end
    type: core.end
connections:
  - from: start
    to: wait
  - from: wait
    to: end
"""
    )
    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {"k": "v"})
    assert result.status == "completed"
    assert result.steps["wait"].output_data["delayed_seconds"] == 0.01
    assert result.outputs == {"k": "v"}


def test_delay_node_async():
    wf = load_workflow_from_content(
        """
id: delay-async
name: Delay Async
version: "1"
nodes:
  - id: start
    type: core.start
  - id: wait
    type: core.delay
    config: {seconds: 0.01}
  - id: end
    type: core.end
connections:
  - from: start
    to: wait
  - from: wait
    to: end
"""
    )
    engine = WorkflowEngine()
    result = asyncio.run(engine.execute_async(wf, {"async": True}))
    assert result.status == "completed"
    assert result.steps["wait"].output_data["delayed_seconds"] == 0.01
    assert result.outputs == {"async": True}


# ---------------------------------------------------------------------------
# 14-15: Unimplemented & Unknown Nodes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "node_type",
    ["core.parallel", "core.merge", "core.http", "core.subworkflow"],
)
def test_unimplemented_core_nodes_fail_explicitly(node_type: str):
    wf = WorkflowDefinition(
        id="unimpl-wf",
        name="Unimplemented",
        nodes=[
            WorkflowNode(id="start", type="core.start"),
            WorkflowNode(id="n1", type=node_type),
        ],
        connections=[WorkflowConnection(**{"from": "start", "to": "n1"})],
    )
    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {})
    assert result.status == "failed"
    assert result.error is not None
    assert node_type in result.error


def test_unknown_node_type_fails_explicitly():
    wf = WorkflowDefinition(
        id="unknown-wf",
        name="Unknown",
        nodes=[WorkflowNode(id="u1", type="custom.nonexistent")],
        connections=[],
    )
    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {})
    assert result.status == "failed"
    assert result.error is not None
    assert "custom.nonexistent" in result.error


# ---------------------------------------------------------------------------
# 16-17: Error Handling (continue_on_error False vs True)
# ---------------------------------------------------------------------------


class _FailingNode(NodeInterface):
    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(type="test.fail", name="Fail")

    @property
    def config_schema(self) -> type[NodeConfig]:
        return NodeConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return []

    @property
    def outputs(self) -> list[NodeOutput]:
        return []

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return NodeConfig(**config)

    def execute_sync(self, config: NodeConfig, inputs: dict[str, Any], context: Any) -> NodeExecutionResult:
        raise RuntimeError("boom")


def test_node_failure_stops_execution_by_default():
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_FailingNode())

    wf = WorkflowDefinition(
        id="fail-stop",
        name="Fail Stop",
        nodes=[
            WorkflowNode(id="start", type="core.start"),
            WorkflowNode(id="bad", type="test.fail"),
            WorkflowNode(id="after", type="core.end"),
        ],
        connections=[
            WorkflowConnection(**{"from": "start", "to": "bad"}),
            WorkflowConnection(**{"from": "bad", "to": "after"}),
        ],
    )
    engine = WorkflowEngine(registry=reg)
    result = engine.execute_sync(wf, {})

    assert result.status == "failed"
    assert "boom" in (result.error or "")
    assert result.steps["start"].status == "completed"
    assert result.steps["bad"].status == "failed"
    assert result.steps["after"].status == "cancelled"


def test_node_failure_continues_when_configured():
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_FailingNode())

    wf = WorkflowDefinition(
        id="fail-continue",
        name="Fail Continue",
        nodes=[
            WorkflowNode(id="start", type="core.start"),
            WorkflowNode(id="bad", type="test.fail"),
            WorkflowNode(id="after", type="core.task", config={"action": "set_variable", "parameters": {"name": "recovered", "value": True}}),
        ],
        connections=[
            WorkflowConnection(**{"from": "start", "to": "bad"}),
            WorkflowConnection(**{"from": "bad", "to": "after"}),
        ],
        execution={"continue_on_error": True},
    )
    engine = WorkflowEngine(registry=reg)
    result = engine.execute_sync(wf, {})

    assert result.status == "completed"
    assert result.steps["bad"].status == "failed"
    assert result.steps["after"].status == "completed"
    assert result.variables["recovered"] is True


# ---------------------------------------------------------------------------
# 18-19: Cancellation (sync event + async CancelledError)
# ---------------------------------------------------------------------------


def test_cancel_event_stops_sync_execution():
    wf = load_workflow_from_content(
        """
id: cancel-sync
name: Cancel Sync
version: "1"
nodes:
  - id: start
    type: core.start
  - id: end
    type: core.end
connections:
  - from: start
    to: end
"""
    )
    cancel = threading.Event()
    cancel.set()

    engine = WorkflowEngine()
    result = engine.execute_sync(wf, {}, cancel_event=cancel)

    assert result.status == "cancelled"
    assert result.steps["start"].status == "cancelled"
    assert result.steps["end"].status == "cancelled"


def test_async_task_cancellation_propagates_and_marks_cancelled():
    wf = load_workflow_from_content(
        """
id: cancel-async
name: Cancel Async
version: "1"
nodes:
  - id: start
    type: core.start
  - id: wait
    type: core.delay
    config: {seconds: 5}
  - id: end
    type: core.end
connections:
  - from: start
    to: wait
  - from: wait
    to: end
"""
    )

    async def _run():
        engine = WorkflowEngine()
        ctx = ExecutionContext(
            execution_id="exec-cancel",
            workflow_id="cancel-async",
            workflow_version=1,
            workflow_definition=wf,
            input_data={},
        )
        task = asyncio.create_task(engine.execute_async(wf, context=ctx))
        await asyncio.sleep(0.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert ctx.status == "cancelled"

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# 20: NodeRegistry Exclusivity & Concurrent ExecutionContext Isolation
# ---------------------------------------------------------------------------


class _EchoUpperConfig(NodeConfig):
    prefix: str = ""


class _EchoUpperNode(NodeInterface):
    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(type="custom.echo_upper", name="EchoUpper")

    @property
    def config_schema(self) -> type[NodeConfig]:
        return _EchoUpperConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return [NodeInput(name="input_data", type="object", required=False)]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [NodeOutput(name="output_data", type="object")]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return _EchoUpperConfig(**config)

    def execute_sync(self, config: _EchoUpperConfig, inputs: dict[str, Any], context: Any) -> NodeExecutionResult:
        data = inputs.get("input_data", {})
        val = str(data.get("text", "")).upper()
        return NodeExecutionResult(
            status="completed",
            output_data={"output_data": {"text": f"{config.prefix}{val}"}},
        )


def test_registry_exclusivity_and_concurrent_isolation():
    reg = NodeRegistry()
    register_core_nodes(reg)
    reg.register(_EchoUpperNode())

    wf = WorkflowDefinition(
        id="custom-node-wf",
        name="Custom Node",
        nodes=[
            WorkflowNode(id="start", type="core.start"),
            WorkflowNode(id="echo", type="custom.echo_upper", config={"prefix": ">>"}),
            WorkflowNode(id="end", type="core.end"),
        ],
        connections=[
            WorkflowConnection(**{"from": "start", "to": "echo"}),
            WorkflowConnection(**{"from": "echo", "to": "end"}),
        ],
    )

    engine = WorkflowEngine(registry=reg)
    results: list[ExecutionResult] = []
    lock = threading.Lock()

    def worker(idx: int):
        res = engine.execute_sync(wf, {"text": f"item_{idx}"})
        with lock:
            results.append(res)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(results) == 8
    outputs = sorted(r.outputs["text"] for r in results)
    assert outputs == [f">>ITEM_{i}" for i in range(8)]
    assert len({r.execution_id for r in results}) == 8
