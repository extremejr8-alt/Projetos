from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from pydantic import Field

from flowengine.integrations.http import HTTPClient, TimeoutConfig
from flowengine.nodes.interface import (
    NodeConfig,
    NodeExecutionResult,
    NodeInput,
    NodeInterface,
    NodeMetadata,
    NodeOutput,
)
from flowengine.runtime.execution_context import ExecutionContext


# =============================================================================
# Configuration Models
# =============================================================================

class StartNodeConfig(NodeConfig):
    """Configuration for core.start node."""

    pass  # No configuration needed for start node


class EndNodeConfig(NodeConfig):
    """Configuration for core.end node."""

    pass  # No configuration needed for end node


class TaskNodeConfig(NodeConfig):
    """Configuration for core.task node."""

    action: str = ""
    parameters: dict[str, Any] = {}


class ConditionNodeConfig(NodeConfig):
    """Configuration for core.condition node."""

    # Simple condition: variable, operator, value
    # Supports: ==, !=, >, <, >=, <=, in, not_in, contains, not_contains
    variable: str = ""
    operator: str = "=="
    value: Any = None
    # Alternative: expression-based (safe, limited)
    expression: str | None = None


class DelayNodeConfig(NodeConfig):
    """Configuration for core.delay node."""

    # Delay in seconds (max 3600 = 1 hour)
    seconds: float = Field(default=1.0, ge=0.0, le=3600.0)


class TransformNodeConfig(NodeConfig):
    """Configuration for core.transform node."""

    # Mapping of output variable names to expressions
    # Expressions are safe, limited template strings: {{ variable }} or {{ variable.path }}
    mappings: dict[str, str] = {}


from flowengine.integrations.idempotency import HTTPIdempotencyPolicy, IdempotencyState
from flowengine.integrations.retry import RetryPolicy


class HTTPNodeConfig(NodeConfig):
    """Configuration for core.http node."""

    method: str = Field(default="GET", pattern=r"^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)$")
    url: str = Field(min_length=1, max_length=2048)
    headers: dict[str, str] = Field(default_factory=dict)
    query_params: dict[str, Any] = Field(default_factory=dict)
    json: Any = None
    data: Any = None
    timeout: dict[str, float] = Field(default_factory=dict)
    credential_ref: str | None = None
    follow_redirects: bool = True
    max_redirects: int = Field(default=10, ge=0, le=50)
    max_body_size: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    retry: RetryPolicy | None = Field(default=None, description="Optional retry policy")
    idempotency: HTTPIdempotencyPolicy | None = Field(
        default=None, description="Optional HTTP idempotency policy"
    )


# =============================================================================
# Core Node Implementations
# =============================================================================

class StartNode(NodeInterface):
    """
    Entry point node for workflow execution.

    Marks the beginning of a workflow. Accepts workflow inputs and
    passes them through as outputs.
    """

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="core.start",
            name="Start",
            description="Workflow entry point - receives workflow inputs",
            version="1",
            category="core",
            tags=["entry", "start"],
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        return StartNodeConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return [
            NodeInput(name="input_data", type="object", description="Workflow input data", required=False),
        ]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [
            NodeOutput(name="output_data", type="object", description="Passed-through input data"),
        ]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return StartNodeConfig(**config)

    def execute_sync(
        self,
        config: StartNodeConfig,
        inputs: dict[str, Any],
        context: ExecutionContext,
    ) -> NodeExecutionResult:
        # Start node simply passes through the input data
        input_data = inputs.get("input_data", context.input_data)
        return NodeExecutionResult(
            status="completed",
            output_data={"output_data": input_data},
        )


class EndNode(NodeInterface):
    """
    Exit point node for workflow execution.

    Marks the end of a workflow. Collects final outputs and
    marks the workflow as complete.
    """

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="core.end",
            name="End",
            description="Workflow exit point - finalizes execution",
            version="1",
            category="core",
            tags=["exit", "end"],
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        return EndNodeConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return [
            NodeInput(name="input_data", type="object", description="Data to pass as workflow output", required=False),
        ]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [
            NodeOutput(name="output_data", type="object", description="Final workflow output"),
        ]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return EndNodeConfig(**config)

    def execute_sync(
        self,
        config: EndNodeConfig,
        inputs: dict[str, Any],
        context: ExecutionContext,
    ) -> NodeExecutionResult:
        # End node passes through input as final output
        input_data = inputs.get("input_data", {})
        # Also store in context outputs
        for key, value in input_data.items():
            context.set_output(key, value)
        return NodeExecutionResult(
            status="completed",
            output_data={"output_data": input_data},
        )


class TaskNode(NodeInterface):
    """
    Generic task execution node.

    Performs a configurable action with parameters. Does NOT execute
    arbitrary Python code or shell commands - only predefined safe actions.
    """

    # Registry of allowed safe actions
    ALLOWED_ACTIONS = {
        "set_variable": "Set a variable in the execution context",
        "increment": "Increment a numeric variable",
        "decrement": "Decrement a numeric variable",
        "append": "Append to a list variable",
        "merge_dict": "Merge dictionaries",
        "noop": "No operation (passthrough)",
    }

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="core.task",
            name="Task",
            description="Execute a predefined safe action with parameters",
            version="1",
            category="core",
            tags=["task", "action", "variable"],
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        return TaskNodeConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return [
            NodeInput(name="input_data", type="object", description="Input data for the task", required=False),
        ]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [
            NodeOutput(name="output_data", type="object", description="Task output data"),
            NodeOutput(name="result", type="any", description="Task-specific result"),
        ]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        validated = TaskNodeConfig(**config)
        if validated.action and validated.action not in self.ALLOWED_ACTIONS:
            raise ValueError(
                f"Invalid action '{validated.action}'. "
                f"Allowed actions: {', '.join(self.ALLOWED_ACTIONS.keys())}"
            )
        return validated

    def execute_sync(
        self,
        config: TaskNodeConfig,
        inputs: dict[str, Any],
        context: ExecutionContext,
    ) -> NodeExecutionResult:
        action = config.action or "noop"
        params = config.parameters or {}
        input_data = inputs.get("input_data", context.input_data)

        try:
            if action == "set_variable":
                var_name = params.get("name", "result")
                var_value = params.get("value", input_data)
                context.set_variable(var_name, var_value)
                return NodeExecutionResult(
                    status="completed",
                    output_data={"output_data": input_data, "result": var_value},
                )

            elif action == "increment":
                var_name = params.get("name", "counter")
                current = context.get_variable(var_name, 0)
                try:
                    new_value = current + 1
                except TypeError:
                    new_value = 1
                context.set_variable(var_name, new_value)
                return NodeExecutionResult(
                    status="completed",
                    output_data={"output_data": input_data, "result": new_value},
                )

            elif action == "decrement":
                var_name = params.get("name", "counter")
                current = context.get_variable(var_name, 0)
                try:
                    new_value = current - 1
                except TypeError:
                    new_value = -1
                context.set_variable(var_name, new_value)
                return NodeExecutionResult(
                    status="completed",
                    output_data={"output_data": input_data, "result": new_value},
                )

            elif action == "append":
                var_name = params.get("name", "items")
                item = params.get("item", input_data)
                current = context.get_variable(var_name, [])
                if not isinstance(current, list):
                    current = [current]
                current.append(item)
                context.set_variable(var_name, current)
                return NodeExecutionResult(
                    status="completed",
                    output_data={"output_data": input_data, "result": current},
                )

            elif action == "merge_dict":
                var_name = params.get("name", "merged")
                dict1 = params.get("dict1", context.get_variable(var_name, {}))
                dict2 = params.get("dict2", input_data)
                if not isinstance(dict1, dict):
                    dict1 = {}
                if not isinstance(dict2, dict):
                    dict2 = {}
                merged = {**dict1, **dict2}
                context.set_variable(var_name, merged)
                return NodeExecutionResult(
                    status="completed",
                    output_data={"output_data": input_data, "result": merged},
                )

            elif action == "noop":
                return NodeExecutionResult(
                    status="completed",
                    output_data={"output_data": input_data, "result": input_data},
                )

            else:
                return NodeExecutionResult(
                    status="failed",
                    output_data={},
                    error=f"Unknown action: {action}",
                )

        except Exception as e:
            return self.format_error(e, "core.task")


class ConditionNode(NodeInterface):
    """
    Conditional branching node.

    Evaluates a condition and routes execution to different paths.
    Uses safe, limited condition evaluation - no eval() or arbitrary code.
    """

    # Supported operators for simple condition evaluation
    OPERATORS = {
        "==": lambda a, b: a == b,
        "!=": lambda a, b: a != b,
        ">": lambda a, b: a > b,
        "<": lambda a, b: a < b,
        ">=": lambda a, b: a >= b,
        "<=": lambda a, b: a <= b,
        "in": lambda a, b: a in b if hasattr(b, "__contains__") else False,
        "not_in": lambda a, b: a not in b if hasattr(b, "__contains__") else True,
        "contains": lambda a, b: b in a if hasattr(a, "__contains__") else False,
        "not_contains": lambda a, b: b not in a if hasattr(a, "__contains__") else True,
        "is_true": lambda a, _: bool(a),
        "is_false": lambda a, _: not bool(a),
        "is_none": lambda a, _: a is None,
        "is_not_none": lambda a, _: a is not None,
    }

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="core.condition",
            name="Condition",
            description="Evaluate a condition and branch workflow execution",
            version="1",
            category="core",
            tags=["condition", "branch", "logic"],
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        return ConditionNodeConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return [
            NodeInput(name="input_data", type="object", description="Input data for condition evaluation", required=False),
        ]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [
            NodeOutput(name="result", type="boolean", description="Condition evaluation result"),
            NodeOutput(name="branch", type="string", description="Branch taken: 'true' or 'false'"),
        ]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        validated = ConditionNodeConfig(**config)
        # Validate operator if using simple condition
        if validated.expression is None:
            if validated.operator not in self.OPERATORS:
                raise ValueError(
                    f"Invalid operator '{validated.operator}'. "
                    f"Allowed operators: {', '.join(self.OPERATORS.keys())}"
                )
            if not validated.variable:
                raise ValueError("Variable name is required for simple condition")
        return validated

    def _get_variable_value(self, context: ExecutionContext, variable: str) -> Any:
        """Get variable value from context, supporting dot notation for nested access."""
        parts = variable.split(".")
        if parts[0] == "input":
            value = context.input_data
        elif parts[0] == "variables":
            value = context.variables
        elif parts[0] == "outputs":
            value = context.outputs
        elif parts[0] == "results":
            value = context.node_results
        else:
            # Try context variables first, then input_data
            value = context.get_variable(variable)
            if value is None and variable in context.input_data:
                value = context.input_data[variable]
            return value

        # Navigate nested structure
        for part in parts[1:]:
            if isinstance(value, dict):
                value = value.get(part)
            elif isinstance(value, list) and part.isdigit():
                idx = int(part)
                value = value[idx] if 0 <= idx < len(value) else None
            else:
                return None
            if value is None:
                break
        return value

    def _evaluate_simple(self, context: ExecutionContext, config: ConditionNodeConfig) -> bool:
        """Evaluate simple variable-operator-value condition."""
        variable_value = self._get_variable_value(context, config.variable)
        operator_func = self.OPERATORS[config.operator]
        try:
            return operator_func(variable_value, config.value)
        except Exception:
            return False

    def _evaluate_expression(self, context: ExecutionContext, expression: str) -> bool:
        """
        Evaluate a safe, limited expression without eval().

        Supported syntax:
        - {{ variable }} - variable substitution
        - {{ variable.path }} - nested access
        - Comparison: ==, !=, >, <, >=, <=, in, not in
        - Logic: and, or, not
        - Parentheses for grouping
        - Literals: true, false, null, numbers, strings
        """
        import ast
        import operator
        import re

        try:
            placeholders: dict[str, Any] = {
                "true": True,
                "false": False,
                "null": None,
                "True": True,
                "False": False,
                "None": None,
            }
            counter = 0

            def replace_var(match: re.Match[str]) -> str:
                nonlocal counter
                var_name = match.group(1).strip()
                placeholder = f"__var_{counter}__"
                counter += 1
                placeholders[placeholder] = self._get_variable_value(context, var_name)
                return placeholder

            expr = re.sub(r"\{\{\s*([^}]+)\s*\}\}", replace_var, expression)
            tree = ast.parse(expr, mode="eval")

            cmp_ops = {
                ast.Eq: operator.eq,
                ast.NotEq: operator.ne,
                ast.Lt: operator.lt,
                ast.LtE: operator.le,
                ast.Gt: operator.gt,
                ast.GtE: operator.ge,
                ast.In: lambda a, b: a in b,
                ast.NotIn: lambda a, b: a not in b,
            }

            def eval_node(node: ast.AST) -> Any:
                if isinstance(node, ast.Expression):
                    return eval_node(node.body)
                if isinstance(node, ast.Constant):
                    return node.value
                if isinstance(node, ast.Name):
                    if node.id not in placeholders:
                        raise ValueError(f"Unknown identifier: {node.id}")
                    return placeholders[node.id]
                if isinstance(node, ast.List):
                    return [eval_node(elt) for elt in node.elts]
                if isinstance(node, ast.Tuple):
                    return tuple(eval_node(elt) for elt in node.elts)
                if isinstance(node, ast.UnaryOp):
                    if isinstance(node.op, ast.Not):
                        return not eval_node(node.operand)
                    if isinstance(node.op, ast.USub):
                        return -eval_node(node.operand)
                    if isinstance(node.op, ast.UAdd):
                        return +eval_node(node.operand)
                    raise ValueError(f"Unsupported unary op: {type(node.op).__name__}")
                if isinstance(node, ast.BoolOp):
                    if isinstance(node.op, ast.And):
                        for value_node in node.values:
                            if not eval_node(value_node):
                                return False
                        return True
                    if isinstance(node.op, ast.Or):
                        for value_node in node.values:
                            if eval_node(value_node):
                                return True
                        return False
                    raise ValueError(f"Unsupported bool op: {type(node.op).__name__}")
                if isinstance(node, ast.Compare):
                    left = eval_node(node.left)
                    for op, comparator in zip(node.ops, node.comparators):
                        op_fn = cmp_ops.get(type(op))
                        if op_fn is None:
                            raise ValueError(f"Unsupported comparison: {type(op).__name__}")
                        right = eval_node(comparator)
                        if not op_fn(left, right):
                            return False
                        left = right
                    return True
                raise ValueError(f"Unsupported AST node: {type(node).__name__}")

            return bool(eval_node(tree))
        except Exception:
            return False

    def execute_sync(
        self,
        config: ConditionNodeConfig,
        inputs: dict[str, Any],
        context: ExecutionContext,
    ) -> NodeExecutionResult:
        try:
            if config.expression:
                result = self._evaluate_expression(context, config.expression)
            else:
                result = self._evaluate_simple(context, config)

            branch = "true" if result else "false"
            return NodeExecutionResult(
                status="completed",
                output_data={"result": result, "branch": branch},
                next_nodes=[branch],  # Signal which branch to take
            )
        except Exception as e:
            return self.format_error(e, "core.condition")


class DelayNode(NodeInterface):
    """
    Delay/wait node.

    Pauses execution for a configured duration with safety limits.
    """

    MAX_DELAY_SECONDS = 3600  # 1 hour maximum

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="core.delay",
            name="Delay",
            description="Pause workflow execution for a specified duration",
            version="1",
            category="core",
            tags=["delay", "wait", "timer"],
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        return DelayNodeConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return [
            NodeInput(name="input_data", type="object", description="Input data (passed through)", required=False),
        ]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [
            NodeOutput(name="output_data", type="object", description="Passed-through input data"),
            NodeOutput(name="delayed_seconds", type="number", description="Actual delay duration in seconds"),
        ]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        validated = DelayNodeConfig(**config)
        if validated.seconds > self.MAX_DELAY_SECONDS:
            raise ValueError(f"Delay exceeds maximum allowed: {validated.seconds} > {self.MAX_DELAY_SECONDS}")
        return validated

    def execute_sync(
        self,
        config: DelayNodeConfig,
        inputs: dict[str, Any],
        context: ExecutionContext,
    ) -> NodeExecutionResult:
        delay = min(config.seconds, self.MAX_DELAY_SECONDS)
        input_data = inputs.get("input_data", context.input_data)
        try:
            time.sleep(delay)
            return NodeExecutionResult(
                status="completed",
                output_data={
                    "output_data": input_data,
                    "delayed_seconds": delay,
                },
            )
        except Exception as e:
            return self.format_error(e, "core.delay")

    async def execute_async(
        self,
        config: DelayNodeConfig,
        inputs: dict[str, Any],
        context: ExecutionContext,
    ) -> NodeExecutionResult:
        delay = min(config.seconds, self.MAX_DELAY_SECONDS)
        input_data = inputs.get("input_data", context.input_data)
        try:
            await asyncio.sleep(delay)
            return NodeExecutionResult(
                status="completed",
                output_data={
                    "output_data": input_data,
                    "delayed_seconds": delay,
                },
            )
        except Exception as e:
            return self.format_error(e, "core.delay")


class TransformNode(NodeInterface):
    """
    Data transformation node.

    Applies safe template-based transformations to data using variable substitution.
    """

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="core.transform",
            name="Transform",
            description="Transform data using safe template substitution",
            version="1",
            category="core",
            tags=["transform", "template", "data"],
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        return TransformNodeConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return [
            NodeInput(name="input_data", type="object", description="Input data to transform", required=False),
        ]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [
            NodeOutput(name="output_data", type="object", description="Transformed output data"),
            NodeOutput(name="transformed", type="object", description="All transformed variables"),
        ]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return TransformNodeConfig(**config)

    def _resolve_value(self, context: ExecutionContext, template: str) -> Any:
        """
        Resolve a template string with variable substitution.

        Supports:
        - {{ variable }} - simple variable
        - {{ variable.path }} - nested access
        - {{ input.variable }} - workflow input
        - {{ variables.variable }} - context variable
        - {{ outputs.variable }} - workflow output
        - {{ results.node_id }} - node result
        """
        import re

        def replace_var(match):
            var_path = match.group(1).strip()
            parts = var_path.split(".")

            if not parts:
                return match.group(0)

            # Determine source
            if parts[0] == "input":
                source = context.input_data
                parts = parts[1:]
            elif parts[0] == "variables":
                source = context.variables
                parts = parts[1:]
            elif parts[0] == "outputs":
                source = context.outputs
                parts = parts[1:]
            elif parts[0] == "results":
                source = context.node_results
                parts = parts[1:]
            else:
                # Try context variables first
                source = context.variables
                if var_path not in context.variables:
                    source = context.input_data

            # Navigate
            value = source
            for part in parts:
                if isinstance(value, dict):
                    value = value.get(part)
                elif isinstance(value, list) and part.isdigit():
                    idx = int(part)
                    value = value[idx] if 0 <= idx < len(value) else None
                else:
                    return match.group(0)  # Keep template if can't resolve
                if value is None:
                    break

            if value is None:
                return "null"
            if isinstance(value, str):
                return value
            if isinstance(value, bool):
                return "true" if value else "false"
            return str(value)

        return re.sub(r"\{\{\s*([^}]+)\s*\}\}", replace_var, template)

    def execute_sync(
        self,
        config: TransformNodeConfig,
        inputs: dict[str, Any],
        context: ExecutionContext,
    ) -> NodeExecutionResult:
        try:
            transformed = {}
            input_data = inputs.get("input_data", context.input_data)

            for output_name, template in config.mappings.items():
                if isinstance(template, str):
                    transformed[output_name] = self._resolve_value(context, template)
                else:
                    transformed[output_name] = template

            # Merge with input_data for pass-through
            output_data = {**input_data, **transformed}

            return NodeExecutionResult(
                status="completed",
                output_data={
                    "output_data": output_data,
                    "transformed": transformed,
                },
            )
        except Exception as e:
            return self.format_error(e, "core.transform")


class HTTPNode(NodeInterface):
    """
    HTTP request node.

    Executes HTTP requests with SSRF protection, TLS verification,
    credential-based authentication, and configurable timeouts/limits.
    """

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="core.http",
            name="HTTP Request",
            description="Execute HTTP requests with security controls",
            version="1",
            category="core",
            tags=["http", "api", "request", "integration"],
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        return HTTPNodeConfig

    @property
    def inputs(self) -> list[NodeInput]:
        return [
            NodeInput(name="input_data", type="object", description="Input data (available for template substitution)", required=False),
        ]

    @property
    def outputs(self) -> list[NodeOutput]:
        return [
            NodeOutput(name="status_code", type="integer", description="HTTP response status code"),
            NodeOutput(name="headers", type="object", description="Response headers as key-value pairs"),
            NodeOutput(name="body", type="any", description="Response body (parsed JSON, text, or raw bytes)"),
            NodeOutput(name="elapsed_ms", type="integer", description="Total request duration in milliseconds"),
            NodeOutput(name="request_id", type="string", description="Unique request identifier"),
            NodeOutput(name="final_url", type="string", description="Final URL after redirects"),
            NodeOutput(name="redirect_count", type="integer", description="Number of redirects followed"),
        ]

    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        validated = HTTPNodeConfig(**config)
        return validated

    def _get_http_client(self, context: ExecutionContext) -> HTTPClient | None:
        """Get HTTP client from context typed field (injected by runtime)."""
        return context.get_http_client()

    def _build_timeout_config(self, timeout_dict: dict[str, float]) -> TimeoutConfig:
        """Build TimeoutConfig from dictionary."""
        return TimeoutConfig(
            connect=timeout_dict.get("connect", 10.0),
            read=timeout_dict.get("read", 30.0),
            write=timeout_dict.get("write", 30.0),
            pool=timeout_dict.get("pool", 10.0),
            total=timeout_dict.get("total"),
        )

    async def execute_async(
        self,
        config: HTTPNodeConfig,
        inputs: dict[str, Any],
        context: ExecutionContext,
    ) -> NodeExecutionResult:
        try:
            # Get HTTP client from context
            http_client = self._get_http_client(context)
            if http_client is None:
                return NodeExecutionResult(
                    status="failed",
                    output_data={},
                    error="HTTP client not available. Ensure FlowEngine is started with HTTP support.",
                )

            # Get idempotency manager from context
            idempotency_manager = context.get_idempotency_manager()

            # Build timeout config
            timeout = self._build_timeout_config(config.timeout)

            # Prepare request parameters
            request_params = {
                "method": config.method,
                "url": config.url,
                "headers": config.headers,
                "params": config.query_params,
                "json": config.json,
                "data": config.data,
                "timeout": timeout,
                "credential_ref": config.credential_ref,
                "follow_redirects": config.follow_redirects,
                "max_redirects": config.max_redirects,
                "max_body_size": config.max_body_size,
                "stream": False,
            }

            # Handle idempotency if configured
            idempotency_key: str | None = None
            should_execute = True
            cached_response = None

            if config.idempotency is not None and idempotency_manager is not None:
                # Prepare request body for fingerprinting
                request_body = None
                if config.json is not None:
                    import json as json_lib
                    request_body = json_lib.dumps(config.json, separators=(",", ":"), sort_keys=True).encode("utf-8")
                elif config.data is not None:
                    if isinstance(config.data, str):
                        request_body = config.data.encode("utf-8")
                    elif isinstance(config.data, bytes):
                        request_body = config.data
                    else:
                        request_body = str(config.data).encode("utf-8")

                # Reserve idempotency key
                reservation = idempotency_manager.reserve(
                    method=config.method,
                    url=config.url,
                    headers=config.headers,
                    body=request_body,
                    credential_ref=config.credential_ref,
                )

                idempotency_key = reservation.record.idempotency_key
                should_execute = reservation.should_execute

                if not should_execute:
                    # Return cached response
                    record = reservation.record
                    if record.state == IdempotencyState.SUCCEEDED and record.response_status is not None:
                        output_data = {
                            "status_code": record.response_status,
                            "headers": record.response_headers or {},
                            "body": record.response_body,
                            "elapsed_ms": 0,
                            "request_id": f"idempotent-{idempotency_key[:16]}",
                            "final_url": config.url,
                            "redirect_count": 0,
                            "idempotent_replay": True,
                        }
                        return NodeExecutionResult(
                            status="completed",
                            output_data=output_data,
                        )
                    elif record.state == IdempotencyState.FAILED:
                        return NodeExecutionResult(
                            status="failed",
                            output_data={},
                            error=record.last_error or "Previous idempotent request failed",
                        )
                    elif record.state == IdempotencyState.UNKNOWN:
                        return NodeExecutionResult(
                            status="failed",
                            output_data={},
                            error="Idempotency key in UNKNOWN state - manual intervention required",
                        )

            # Execute with or without retry
            if config.retry is not None:
                from flowengine.integrations.retry import execute_with_retry, RetryExhaustedError

                async def _do_request() -> Any:
                    return await http_client.request(**request_params)

                try:
                    response = await execute_with_retry(_do_request, config.retry, idempotency_key=idempotency_key)
                except RetryExhaustedError as e:
                    # Mark idempotency as failed if we have a key
                    if idempotency_key is not None and idempotency_manager is not None:
                        idempotency_manager.mark_failed(idempotency_key, f"Retry exhausted after {e.attempts} attempts")

                    # Convert retry exhaustion to a failed result with details
                    if e.last_response is not None:
                        resp = e.last_response
                        output_data = {
                            "status_code": resp.status_code,
                            "headers": resp.headers,
                            "body": resp.body,
                            "elapsed_ms": resp.elapsed_ms,
                            "request_id": resp.request_id,
                            "final_url": resp.final_url,
                            "redirect_count": resp.redirect_count,
                            "retry_attempts": e.attempts,
                            "retry_exhausted": True,
                        }
                        return NodeExecutionResult(
                            status="failed",
                            output_data=output_data,
                            error=f"Retry exhausted after {e.attempts} attempts. Last response: HTTP {resp.status_code}",
                        )
                    else:
                        raise
            else:
                response = await http_client.request(**request_params)

            # Mark idempotency as succeeded if we have a key
            if idempotency_key is not None and idempotency_manager is not None:
                idempotency_manager.mark_succeeded(
                    idempotency_key,
                    response.status_code,
                    response.headers,
                    response.body if hasattr(response, 'body') else None,
                )

            # Build output
            output_data = {
                "status_code": response.status_code,
                "headers": response.headers,
                "body": response.body,
                "elapsed_ms": response.elapsed_ms,
                "request_id": response.request_id,
                "final_url": response.final_url,
                "redirect_count": response.redirect_count,
            }

            return NodeExecutionResult(
                status="completed",
                output_data=output_data,
            )

        except Exception as e:
            # Mark idempotency as failed if we have a key
            if 'idempotency_key' in locals() and idempotency_key is not None and 'idempotency_manager' in locals() and idempotency_manager is not None:
                idempotency_manager.mark_failed(idempotency_key, str(e))
            return self.format_error(e, "core.http")


# =============================================================================
# Node Factory
# =============================================================================

def create_core_nodes() -> list[NodeInterface]:
    """Create instances of all core node implementations."""
    return [
        StartNode(),
        EndNode(),
        TaskNode(),
        ConditionNode(),
        DelayNode(),
        TransformNode(),
        HTTPNode(),
    ]


def register_core_nodes(registry: "NodeRegistry" | None = None) -> NodeRegistry:
    """Register all core node implementations with the given registry."""
    from flowengine.nodes.registry import get_node_registry

    reg = registry or get_node_registry()
    for node in create_core_nodes():
        reg.register(node, replace=True)
    return reg