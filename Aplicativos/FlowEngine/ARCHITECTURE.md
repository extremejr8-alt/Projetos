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

SQLite schema is migration version 1 (`schema_migrations`), initialized before readiness. It stores workflows and immutable YAML versions, executions, steps, pending operations with leases/retries, idempotency keys, and sanitized event metadata. `DatabaseManager` owns one connection per process with WAL, foreign keys, busy timeout, and an in-process reentrant lock; SQLite's `BEGIN IMMEDIATE`/write transactions serialize independent processes. Synchronous API routes use FastAPI's threadpool. Startup recovery marks running executions/steps interrupted and expires only abandoned operation leases; it never replays an external call by itself. `/health` returns 503 unless lifecycle and database checks pass. System info exposes schema version and basic counters, never payloads/config paths.

Dependencies: Python standard library SQLite/logging, Pydantic, PyYAML, FastAPI/Uvicorn; tests use pytest and HTTPX. No Redis/PostgreSQL. No workflow scheduler, task execution, plugins, or external integrations.
