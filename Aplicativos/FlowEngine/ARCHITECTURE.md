# Architecture

Phase 1.1 implements foundation modules, without workflow behavior:

- `flowengine.config`: Pydantic settings models; safe YAML loading; defaults, environment overrides, and root-relative `Path` resolution.
- `flowengine.storage`: native `sqlite3` manager, initialization, foreign keys, best-effort WAL, configurable timeout, transactions, cleanup.
- `flowengine.monitoring`: terminal/file logging with rotation and redaction helper.
- `flowengine.core`: lifecycle (`STARTING`, `RUNNING`, `STOPPING`, `STOPPED`, `ERROR`) and coordinated component startup/shutdown.
- `flowengine.api`: FastAPI lifespan and read-only health/system-info endpoints.
- `manage.py`: CLI commands calling shared application components.

SQLite uses no application tables yet. Failed startup releases acquired resources. `/health` returns 503 unless both lifecycle and database check pass. The system info endpoint avoids paths and environment values. SQLite connections allow cross-thread access for FastAPI's synchronous route threadpool; SQLite serializes access and no concurrent task execution is provided.

Dependencies: Python standard library SQLite/logging, Pydantic, PyYAML, FastAPI/Uvicorn; tests use pytest and HTTPX. No Redis/PostgreSQL. No workflow scheduler, task execution, plugins, or external integrations.
