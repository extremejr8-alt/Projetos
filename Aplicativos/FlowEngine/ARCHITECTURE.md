# Architecture

Phase 1.1 implements foundation modules, without workflow behavior:

- `flowengine.config`: Pydantic settings models; safe YAML loading; defaults, environment overrides, and root-relative `Path` resolution.
- `flowengine.storage`: native `sqlite3` manager, initialization, foreign keys, best-effort WAL, configurable timeout, transactions, cleanup.
- `flowengine.monitoring`: terminal/file logging with rotation and redaction helper.
- `flowengine.core`: lifecycle (`STARTING`, `RUNNING`, `STOPPING`, `STOPPED`, `ERROR`) and coordinated component startup/shutdown.
- `flowengine.api`: FastAPI lifespan and read-only health/system-info endpoints.
- `manage.py`: CLI commands calling shared application components.

Phase 1.5.1 adds the workflow loader and validator:

- `flowengine.workflow`: safe YAML loading (`yaml.safe_load`), Pydantic models for workflow definition, structural and semantic validation.
  - Loader: file and in-memory content loading; size limits; encoding validation; path traversal protection; insecure YAML tags rejected.
  - Models: workflow metadata, nodes, connections, inputs/outputs, execution config; explicit node type registry.
  - Validator: node ID uniqueness, type registry, connection reference integrity, cycle detection (DFS), graph depth limits, start/end node detection, input/output overlap warnings.
  - Exceptions: typed hierarchy for load, validation, security, format, schema, node, connection, and cycle errors.

Phase 1.5.2 integrates the workflow loader/validator with the API and persistence layer:

- `flowengine.api`: Extended with workflow management endpoints:
  - `POST /api/v1/workflows` — create workflow with full validation
  - `GET /api/v1/workflows` — list workflows with pagination
  - `GET /api/v1/workflows/{id}` — get workflow by ID
  - `PUT /api/v1/workflows/{id}` — update workflow with validation
  - `DELETE /api/v1/workflows/{id}` — delete workflow (integrity checks)
  - `POST /api/v1/workflows/validate` — validate definition without persisting
  - `GET /api/v1/workflows/schema` — JSON Schema + node type registry
- `flowengine.storage.repositories`: validation integrated into create/update workflows:
  - `create_workflow` and `update_workflow` accept `validate` parameter (default: True)
  - Semantic validation (cycles, references, depth) occurs before persistence
  - `validate_workflow_definition` method for standalone validation
  - `delete_workflow` with referential integrity check (blocks if executions exist)
- Request/Response models with Pydantic for OpenAPI documentation

Phase 1.5.3 adds the execution infrastructure:

- `flowengine.runtime.execution_context`: Isolated execution context per workflow execution.
  - Thread-safe variable, node result, and output management.
  - Serialization/deserialization for persistence.
  - Status tracking with timestamps and error handling.
- `flowengine.nodes.interface`: Standardized node contract (NodeInterface).
  - Abstract base class with metadata, config schema, inputs/outputs declarations.
  - Sync and async execution methods; input validation with defaults.
  - Structured error handling via NodeExecutionResult.
- `flowengine.nodes.registry`: Centralized node type registry (NodeRegistry).
  - Thread-safe registration, lookup, and compatibility checking.
  - Distinguishes schema-declared types from executable implementations.
  - Global singleton with reset for testing.
- `flowengine.nodes.core_nodes`: Six core node implementations.
  - `core.start`: Workflow entry point, passes through inputs.
  - `core.end`: Workflow exit point, finalizes outputs.
  - `core.task`: Safe predefined actions (set_variable, increment, append, merge_dict, noop).
  - `core.condition`: Safe conditional branching (operators + limited expressions, no eval).
  - `core.delay`: Configurable pause with safety limits (max 1 hour).
  - `core.transform`: Template-based data transformation with variable substitution.
  - `core.parallel`, `core.merge`, `core.http`, `core.subworkflow`: Schema-only (no implementation yet).
- `flowengine.workflow.validator`: Extended with implementation availability checking.
  - Optional `check_implementations` flag distinguishes known vs executable types.
  - ValidationResult includes warnings for missing implementations.
- `flowengine.api`: Enhanced validation and schema endpoints.
  - `/api/v1/workflows/validate` returns implementation compatibility info.
  - `/api/v1/workflows/schema` includes available/missing implementation lists.

Phase 1.5.4 adds the modular execution engine:

- `flowengine.runtime.graph`: `WorkflowGraph` DAG representation with Kahn topological ordering, cycle detection, and edge/node queries.
- `flowengine.runtime.engine`: `WorkflowEngine` (`execute_sync`, `execute_async`) independent of FastAPI and SQLite:
  - Resolves and runs nodes exclusively through `NodeRegistry` and `NodeInterface`.
  - Transports step payloads across connections and `ExecutionContext`.
  - Evaluates conditional routing (`ConditionNode`, AST-based without `eval()`) and propagates `skipped` status to untaken branches.
  - Fails explicitly on schema-only nodes (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`) and unknown types.
  - Supports `continue_on_error` and cooperative/async cancellation.

Phase 1.5.5 adds the worker consumer and public CLI:

- `flowengine.worker`: `WorkflowWorker`, `WorkerSettings`, `WorkerMetrics`, `WorkerProcess`, `NonRetryableOperationError`:
  - Consumes `pending_operations` from SQLite (single source of truth) via atomic `claim_operation` with lease control.
  - Supports configurable concurrency (`max_concurrent`), exponential backoff retry (`initial_delay`, `max_delay`, `backoff_multiplier`), recoverable vs non-recoverable error classification, graceful shutdown, cooperative cancellation, and `release_lease`.
- `flowengine.cli` (`python -m flowengine` / `flowengine` console script):
  - `validate <workflow.yaml>`: loads YAML, validates structure/semantics, checks node implementations.
  - `run <workflow.yaml> [--input JSON]`: respects `execution.enabled` (default `false`), persists workflow/execution/operation in SQLite, executes via `WorkflowWorker` + `WorkflowEngine`, prints step progress and redacted outputs.
  - `executions list` / `executions show <id>`: inspects persisted executions and steps with secret redaction.

SQLite schema is migration version 1 (`schema_migrations`), initialized before readiness. It stores workflows and immutable YAML versions, executions, steps, pending operations with leases/retries, idempotency keys, and sanitized event metadata. `DatabaseManager` owns one connection per process with WAL, foreign keys, busy timeout, and an in-process reentrant lock; SQLite's `BEGIN IMMEDIATE`/write transactions serialize independent processes. Synchronous API routes use FastAPI's threadpool. Startup recovery marks running executions/steps interrupted and expires only abandoned operation leases; it never replays an external call by itself. `/health` returns 503 unless lifecycle and database checks pass. System info exposes schema version and basic counters, never payloads/config paths.

Dependencies: Python standard library SQLite/logging, Pydantic, PyYAML, FastAPI/Uvicorn; tests use pytest and HTTPX. No Redis/PostgreSQL. No workflow scheduler, task execution, plugins, or external integrations. `execution.enabled` remains `false`.
