from __future__ import annotations

import json
import logging
import os
import signal
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from flowengine.events.dispatcher import EventDispatcher
from flowengine.events.repositories import EventRepositories
from flowengine.nodes import register_core_nodes
from flowengine.runtime import WorkflowEngine, create_execution_context
from flowengine.storage import DatabaseManager
from flowengine.workflow import load_workflow_from_content
from flowengine.workflow.exceptions import WorkflowError

logger = logging.getLogger("flowengine.worker")


class NonRetryableOperationError(RuntimeError):
    """Error indicating an operation should fail immediately without retry."""


class WorkerSettings:
    """Configuration for the workflow worker."""

    def __init__(
        self,
        worker_id: str | None = None,
        max_concurrent: int = 1,
        poll_interval: float = 0.5,
        min_poll_interval: float = 0.1,
        max_poll_interval: float = 5.0,
        backoff_multiplier: float = 1.5,
        lease_seconds: int = 60,
        initial_delay: int = 2,
        max_delay: int = 300,
    ):
        if max_concurrent < 1:
            raise ValueError("max_concurrent must be >= 1")
        if poll_interval <= 0:
            raise ValueError("poll_interval must be > 0")
        if min_poll_interval <= 0:
            raise ValueError("min_poll_interval must be > 0")
        if max_poll_interval < min_poll_interval:
            raise ValueError("max_poll_interval must be >= min_poll_interval")
        if lease_seconds < 1:
            raise ValueError("lease_seconds must be >= 1")
        self.worker_id = worker_id or f"worker-{os.getpid()}"
        self.max_concurrent = max_concurrent
        self.poll_interval = poll_interval
        self.min_poll_interval = min_poll_interval
        self.max_poll_interval = max_poll_interval
        self.backoff_multiplier = backoff_multiplier
        self.lease_seconds = lease_seconds
        self.initial_delay = initial_delay
        self.max_delay = max_delay


@dataclass
class WorkerMetrics:
    """Metrics collected by the worker."""

    operations_processed: int = 0
    operations_completed: int = 0
    operations_failed: int = 0
    operations_retried: int = 0
    lease_claims: int = 0
    lease_waits: int = 0
    started_at: str | None = None
    last_operation_at: str | None = None


class WorkflowWorker:
    """
    Worker that consumes pending operations from SQLite and executes them via WorkflowEngine.

    Responsibilities:
    - Poll pending operations from SQLite (single source of truth).
    - Claim operations atomically with leases.
    - Execute workflows via WorkflowEngine using registered nodes.
    - Persist execution and step statuses/results in SQLite.
    - Handle recoverable vs non-recoverable failures with exponential backoff.
    - Support graceful shutdown and cooperative cancellation.
    """

    def __init__(
        self,
        db: DatabaseManager,
        engine: WorkflowEngine | None = None,
        settings: WorkerSettings | None = None,
        *,
        event_dispatcher: EventDispatcher | None = None,
        execution_enabled: bool = True,
    ) -> None:
        self._db = db
        self._engine = engine or WorkflowEngine()
        self._settings = settings or WorkerSettings()
        self._event_dispatcher = event_dispatcher
        self._execution_enabled = execution_enabled
        self._running = threading.Event()
        self._stop_requested = threading.Event()  # Worker shutdown (graceful stop)
        self._cancel_requested = threading.Event()  # Explicit workflow cancellation
        self._metrics = WorkerMetrics()
        self._metrics_lock = threading.Lock()
        self._shutdown_reason: str | None = None

    @property
    def worker_id(self) -> str:
        return self._settings.worker_id

    @property
    def metrics(self) -> WorkerMetrics:
        return self._metrics

    @property
    def is_running(self) -> bool:
        return self._running.is_set()

    def start(self) -> None:
        """Start the worker loop in the current thread."""
        if self._running.is_set():
            logger.warning("Worker %s already running", self.worker_id)
            return

        logger.info("Starting worker %s", self.worker_id)
        self._stop_requested.clear()
        self._running.set()
        self._metrics.started_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        self._run_loop()

    def stop(self, reason: str = "stopped") -> None:
        """Request graceful shutdown. Does NOT cancel in-flight workflows."""
        logger.info("Worker %s shutdown requested: %s", self.worker_id, reason)
        self._shutdown_reason = reason
        self._stop_requested.set()
        # Do NOT set _cancel_requested - that is for explicit user cancellation only

    def cancel(self, reason: str = "cancelled") -> None:
        """Request explicit workflow cancellation (distinct from graceful shutdown)."""
        logger.info("Worker %s cancellation requested: %s", self.worker_id, reason)
        self._cancel_requested.set()

    def process_once(self) -> bool:
        """Claim and process a single pending operation. Returns True if one was claimed."""
        claimed = self._claim_operations(1)
        if not claimed:
            return False
        self._execute_operation(claimed[0])
        return True

    def _run_loop(self) -> None:
        """Main consumption loop with adaptive polling."""
        logger.info(
            "Worker %s entering loop (max_concurrent=%d, poll_interval=%.2fs, adaptive)",
            self.worker_id,
            self._settings.max_concurrent,
            self._settings.poll_interval,
        )

        current_interval = self._settings.poll_interval
        consecutive_empty = 0

        try:
            while not self._stop_requested.is_set():
                try:
                    if self._settings.max_concurrent > 1:
                        processed = self._run_concurrent_batch()
                    else:
                        processed = self.process_once()
                except Exception:
                    logger.exception("Worker %s error in loop", self.worker_id)
                    processed = False

                if self._stop_requested.is_set():
                    break

                # Adaptive polling: increase wait when queue is empty, decrease when active
                if processed:
                    consecutive_empty = 0
                    current_interval = max(
                        self._settings.min_poll_interval,
                        current_interval / self._settings.backoff_multiplier,
                    )
                else:
                    consecutive_empty += 1
                    current_interval = min(
                        self._settings.max_poll_interval,
                        current_interval * self._settings.backoff_multiplier,
                    )

                self._stop_requested.wait(timeout=current_interval)
        finally:
            self._running.clear()
            logger.info("Worker %s stopped: %s", self.worker_id, self._shutdown_reason)

    def _run_concurrent_batch(self) -> bool:
        """Process up to max_concurrent operations concurrently."""
        claimed = self._claim_operations(self._settings.max_concurrent)
        if not claimed:
            return False

        threads: list[threading.Thread] = []
        for op in claimed:
            t = threading.Thread(target=self._execute_operation, args=(op,), daemon=True)
            t.start()
            threads.append(t)

        for t in threads:
            t.join()
        return True

    def _claim_operations(self, count: int) -> list[dict[str, Any]]:
        """Claim up to `count` pending operations atomically."""
        repo = self._db.repositories
        if repo is None:
            return []

        claimed: list[dict[str, Any]] = []
        for _ in range(count):
            if self._stop_requested.is_set():
                break
            op = repo.claim_operation(
                self._settings.worker_id,
                lease_seconds=self._settings.lease_seconds,
            )
            if op is None:
                break
            claimed.append(op)
            with self._metrics_lock:
                self._metrics.lease_claims += 1

        if not claimed:
            with self._metrics_lock:
                self._metrics.lease_waits += 1

        return claimed

    def _execute_operation(self, operation: dict[str, Any]) -> None:
        """Execute a claimed operation and update SQLite state."""
        op_id = operation["id"]
        execution_id = operation["execution_id"]
        operation_type = operation["operation_type"]
        is_workflow_op = operation_type == "execute_workflow"
        is_dispatch_op = operation_type == "dispatch_event"

        logger.info(
            "Worker %s executing operation %s (execution=%s, type=%s, attempt=%s)",
            self.worker_id,
            op_id,
            execution_id,
            operation_type,
            operation.get("attempts"),
        )

        repo = self._db.repositories
        if repo is None:
            logger.error("No repository available for operation %s", op_id)
            return

        if not self._execution_enabled:
            logger.info(
                "Execution disabled (execution.enabled=false); releasing lease for operation %s (%s)",
                op_id,
                operation_type,
            )
            repo.release_lease(op_id, worker_id=self.worker_id)
            with self._metrics_lock:
                self._update_metrics_locked()
            return

        with self._metrics_lock:
            self._metrics.operations_processed += 1

        try:
            if is_workflow_op:
                outputs = self._execute_workflow(operation, repo)
            elif is_dispatch_op:
                outputs = self._execute_dispatch_event(operation, repo)
            else:
                raise NonRetryableOperationError(f"Unknown operation type: {operation_type}")

            op_status = repo.finish_operation(op_id, error=None)
            if is_workflow_op:
                self._sync_execution_status(repo, execution_id, op_status, error=None, outputs=outputs)
            with self._metrics_lock:
                self._metrics.operations_completed += 1
                self._update_metrics_locked()

        except Exception as exc:
            if self._stop_requested.is_set() and isinstance(exc, InterruptedError):
                repo.release_lease(op_id, worker_id=self.worker_id)
                with self._metrics_lock:
                    self._update_metrics_locked()
                return

            logger.exception("Operation %s failed: %s", op_id, exc)
            error_msg = f"{type(exc).__name__}: {exc}"
            is_non_retryable = isinstance(
                exc,
                (NonRetryableOperationError, WorkflowError, ValueError, KeyError, json.JSONDecodeError),
            )

            try:
                op_status = repo.finish_operation(
                    op_id,
                    error=error_msg,
                    initial_delay=self._settings.initial_delay,
                    max_delay=self._settings.max_delay,
                    backoff_multiplier=self._settings.backoff_multiplier,
                    non_retryable=is_non_retryable,
                )
                if is_workflow_op:
                    self._sync_execution_status(repo, execution_id, op_status, error=error_msg)
                elif is_dispatch_op and op_status == "failed":
                    self._mark_event_failed_safely(operation, repo, error_msg)

                attempts = int(operation.get("attempts") or 1)
                max_attempts = int(operation.get("max_attempts") or 5)
                exhausted = is_non_retryable or attempts >= max_attempts
                with self._metrics_lock:
                    if exhausted:
                        self._metrics.operations_failed += 1
                    else:
                        self._metrics.operations_retried += 1
                    self._update_metrics_locked()
            except Exception:
                logger.exception("Failed to finalize operation %s", op_id)

    def _execute_workflow(self, operation: dict[str, Any], repo: Any) -> None:
        """Load workflow, run WorkflowEngine, and persist execution & step results."""
        payload = json.loads(operation["payload"])
        execution_id = operation["execution_id"]
        attempt = int(operation.get("attempts") or 1)

        execution = repo.get_execution(execution_id)
        if execution is None:
            raise NonRetryableOperationError(f"Execution '{execution_id}' not found")

        workflow_yaml = payload.get("workflow_yaml")
        if not workflow_yaml:
            wf_row = repo.get_workflow(execution["workflow_id"])
            if wf_row is None:
                raise NonRetryableOperationError(f"Workflow '{execution['workflow_id']}' not found")
            workflow_yaml = wf_row["definition_yaml"]

        input_data = payload.get("input_data") or {}
        if not isinstance(input_data, dict):
            raise NonRetryableOperationError("input_data must be a JSON object")

        workflow = load_workflow_from_content(workflow_yaml, validate_semantics=False)
        context = create_execution_context(workflow, input_data, execution_id=execution_id)

        # Check if execution was cancelled - do NOT resume cancelled executions!
        if execution["status"] == "cancelled":
            raise NonRetryableOperationError(f"Execution '{execution_id}' was cancelled and cannot be resumed")

        # Handle resumption of interrupted executions
        completed_steps: dict[str, dict[str, Any]] | None = None
        if execution["status"] == "interrupted":
            # This execution was interrupted (process crash), resume it
            if not repo.resume_execution(execution_id):
                raise NonRetryableOperationError(f"Failed to resume interrupted execution '{execution_id}'")
            # Load already completed steps to avoid re-executing them
            existing_steps = repo.list_steps(execution_id)
            completed_steps = {}
            for s in existing_steps:
                if s["status"] == "completed":
                    completed_steps[s["node_id"]] = s
        else:
            # Normal start or retry - set to running
            repo.set_execution_status(execution_id, "running")
            # Even on normal retry (after recoverable failure), check for completed steps
            existing_steps = repo.list_steps(execution_id)
            if existing_steps:
                completed_steps = {}
                for s in existing_steps:
                    if s["status"] == "completed":
                        completed_steps[s["node_id"]] = s

        result = self._engine.execute_sync(
            workflow,
            input_data,
            context=context,
            cancel_event=self._cancel_requested,  # Only explicit cancellation stops workflows
            repo=repo,
            attempt=attempt,
            completed_steps=completed_steps,
        )

        # Note: Steps are now persisted incrementally inside execute_sync when repo is passed.
        # Only persist step completion results.

        if result.status == "cancelled":
            repo.set_execution_status(execution_id, "cancelled", error=result.error or "Execution cancelled")
            # Cancelled due to explicit user cancellation (_cancel_requested), not worker shutdown
            raise NonRetryableOperationError(result.error or "Execution cancelled")

        if result.status == "failed":
            # Do NOT set execution to failed here; let _execute_operation() handle it
            # based on whether the operation will be retried or exhausted.
            if result.error and (
                "validation failed" in result.error.lower()
                or "unknown node type" in result.error.lower()
                or "unimplemented node type" in result.error.lower()
            ):
                raise NonRetryableOperationError(result.error)
            raise RuntimeError(result.error or "Workflow execution failed")

        repo.set_execution_status(execution_id, "completed", output=result.outputs)
        return result.outputs

    def _execute_dispatch_event(self, operation: dict[str, Any], repo: Any) -> dict[str, Any]:
        """Load persisted NormalizedEvent, dispatch via EventDispatcher, and update event status."""
        payload = json.loads(operation["payload"])
        event_id = payload.get("event_id")
        if not event_id or not isinstance(event_id, str):
            raise NonRetryableOperationError("dispatch_event payload missing valid 'event_id'")
        session = str(payload.get("session") or "")

        with self._db.lock:
            event_repo = EventRepositories(repo.db)
            event_repo.initialize()
            event = event_repo.get_by_id(event_id, session=session)
            if event is None:
                raise NonRetryableOperationError(f"Event '{event_id}' (session='{session}') not found")
            event_repo.mark_processing(event_id, session=session)

        if self._event_dispatcher is None:
            with self._db.lock:
                event_repo = EventRepositories(repo.db)
                event_repo.mark_processed(event_id, session=session)
            return {"delivered": 0, "failed": 0, "event_id": event_id}

        dispatch_result = self._event_dispatcher.dispatch(event)
        if dispatch_result.get("failed", 0) > 0:
            errors = "; ".join(dispatch_result.get("errors") or [])
            raise RuntimeError(f"Event dispatch had {dispatch_result['failed']} handler failure(s): {errors}")

        with self._db.lock:
            event_repo = EventRepositories(repo.db)
            event_repo.mark_processed(event_id, session=session)
        return dispatch_result

    def _mark_event_failed_safely(self, operation: dict[str, Any], repo: Any, error_msg: str) -> None:
        """Best-effort transition of event status to 'failed' when operation retries are exhausted."""
        try:
            payload = json.loads(operation["payload"])
            event_id = payload.get("event_id")
            session = str(payload.get("session") or "")
            if event_id:
                with self._db.lock:
                    event_repo = EventRepositories(repo.db)
                    event_repo.mark_failed(event_id, error_msg, session=session)
        except Exception:
            logger.exception("Failed to mark event as failed for operation %s", operation.get("id"))

    def _update_metrics_locked(self) -> None:
        self._metrics.last_operation_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")

    def _sync_execution_status(self, repo: Any, execution_id: str, op_status: str, *, error: str | None = None, outputs: Any = None) -> None:
        """Synchronize execution status based on operation status."""
        if op_status == "completed":
            repo.set_execution_status(execution_id, "completed", output=outputs)
        elif op_status == "failed":
            repo.set_execution_status(execution_id, "failed", error=error)
        elif op_status == "cancelled":
            repo.set_execution_status(execution_id, "cancelled", error=error)
        elif op_status == "retry":
            # Keep execution in "running" state for retry; do not change.
            # The execution was set to "running" at the start of _execute_workflow().
            pass
        # If op_status is "not_found" or unknown, do nothing.


class WorkerProcess:
    """Process wrapper for running a worker as a standalone process."""

    def __init__(self, config_path: str | None = None, *, base_dir: str | None = None) -> None:
        self._config_path = config_path
        self._base_dir = base_dir
        self._worker: WorkflowWorker | None = None
        self._app: Any = None

    def run(self) -> int:
        """Run the worker process."""
        from flowengine.core import Application

        self._app = Application(self._config_path, base_dir=self._base_dir)
        self._app.start()
        register_core_nodes()

        settings = self._app.settings
        if not settings.execution.enabled:
            logger.warning("Execution is disabled in configuration (execution.enabled=false)")
            self._app.stop()
            return 1

        worker_settings = WorkerSettings(
            max_concurrent=settings.execution.max_concurrent_tasks,
            poll_interval=0.5,
            lease_seconds=60,
            initial_delay=settings.execution.retry.initial_delay_seconds,
            max_delay=settings.execution.retry.max_delay_seconds,
        )

        self._worker = WorkflowWorker(
            db=self._app.database,
            engine=WorkflowEngine(
                http_client=self._app.http,
                idempotency_manager=self._app.idempotency_manager,
            ),
            settings=worker_settings,
            event_dispatcher=self._app.event_dispatcher,
            execution_enabled=settings.execution.enabled,
        )

        signal.signal(signal.SIGTERM, self._signal_handler)
        signal.signal(signal.SIGINT, self._signal_handler)

        logger.info("Worker process starting with ID: %s", self._worker.worker_id)

        try:
            self._worker.start()
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
        finally:
            if self._worker:
                self._worker.stop("process exit")
            if self._app:
                self._app.stop()

        logger.info("Worker process terminated")
        return 0

    def _signal_handler(self, signum: int, _frame: Any) -> None:
        sig_name = signal.Signals(signum).name
        logger.info("Received signal %s, initiating shutdown", sig_name)
        if self._worker:
            self._worker.stop(f"signal {sig_name}")
