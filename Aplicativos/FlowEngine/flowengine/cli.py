from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from flowengine import __version__
from flowengine.config import Settings
from flowengine.monitoring import redact
from flowengine.nodes import register_core_nodes
from flowengine.nodes.registry import get_node_registry
from flowengine.runtime import WorkflowEngine
from flowengine.storage import DatabaseManager
from flowengine.worker import WorkerSettings, WorkflowWorker
from flowengine.workflow import (
    WorkflowError,
    WorkflowValidator,
    load_workflow_from_file,
)


def _resolve_safe_workflow_path(path_str: str, base_dir: Path | None = None) -> Path:
    """Resolve workflow YAML path safely, preventing traversal outside base_dir when provided."""
    raw = Path(path_str)
    if base_dir is not None:
        root = base_dir.resolve()
        candidate = (root / raw).resolve() if not raw.is_absolute() else raw.resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"Path '{path_str}' is outside allowed base directory '{root}'") from exc
        return candidate
    return raw.expanduser().resolve()


def _load_settings(config_path: str | None, base_dir: str | None) -> Settings:
    return Settings.load(config_path, base_dir=base_dir)


def _format_duration(started_at: str | None, finished_at: str | None) -> str:
    if not started_at or not finished_at:
        return "-"
    try:
        ms = max(
            0,
            int(
                (datetime.fromisoformat(finished_at) - datetime.fromisoformat(started_at)).total_seconds()
                * 1000
            ),
        )
        return f"{ms}ms"
    except ValueError:
        return "-"


def _redact_obj(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(k): (
                "[REDACTED]"
                if any(s in str(k).lower() for s in ("password", "token", "secret", "api_key", "api-key"))
                else _redact_obj(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redact_obj(v) for v in value]
    if isinstance(value, str):
        return redact(value)
    return value


def _cmd_validate(args: argparse.Namespace) -> int:
    register_core_nodes()
    base_dir = Path(args.base_dir).resolve() if args.base_dir else None
    try:
        wf_path = _resolve_safe_workflow_path(args.workflow, base_dir=base_dir)
        workflow = load_workflow_from_file(wf_path, base_dir=base_dir)
    except (WorkflowError, ValueError, OSError) as exc:
        print(f"Validation: failed\nError: {exc}", file=sys.stderr)
        return 1

    validator = WorkflowValidator(check_implementations=True)
    result = validator.validate(workflow)
    registry = get_node_registry()
    compat = registry.check_workflow_compatibility([n.type for n in workflow.nodes])

    print(f"Workflow: {workflow.id} ({workflow.name})")
    print(f"Validation: {'successful' if result.valid else 'failed'}")
    print(f"Nodes: {len(workflow.nodes)}")
    print(f"Available implementations: {len(compat['available_types'])}")

    if compat["missing_implementations"]:
        print(f"Unimplemented node types: {', '.join(sorted(set(compat['missing_implementations'])))}")
    if compat["unknown_types"]:
        print(f"Unknown node types: {', '.join(sorted(set(compat['unknown_types'])))}")
    if result.errors:
        for err in result.errors:
            print(f"Error: {err}", file=sys.stderr)
        return 1
    if result.warnings:
        for warn in result.warnings:
            print(f"Warning: {warn}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    from flowengine.core import Application

    settings = _load_settings(args.config, args.base_dir)
    if not settings.execution.enabled:
        print(
            "Execution is disabled (execution.enabled=false).\n"
            "To enable local execution explicitly, set FLOWENGINE_EXECUTION_ENABLED=true "
            "or set execution.enabled: true in your config/settings.yaml.",
            file=sys.stderr,
        )
        return 1

    try:
        input_data = json.loads(args.input) if args.input else {}
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON input: {exc}", file=sys.stderr)
        return 1
    if not isinstance(input_data, dict):
        print("Invalid JSON input: root value must be a JSON object", file=sys.stderr)
        return 1

    # Initialize Application to get HTTP client with credentials
    app = Application(args.config, base_dir=args.base_dir)
    app.start()

    try:
        register_core_nodes()
        base_dir = Path(args.base_dir).resolve() if args.base_dir else None
        try:
            wf_path = _resolve_safe_workflow_path(args.workflow, base_dir=base_dir)
            workflow = load_workflow_from_file(wf_path, base_dir=base_dir)
        except (WorkflowError, ValueError, OSError) as exc:
            print(f"Failed to load workflow: {exc}", file=sys.stderr)
            return 1

        validator = WorkflowValidator(check_implementations=True)
        val_result = validator.validate(workflow)
        registry = get_node_registry()
        compat = registry.check_workflow_compatibility([n.type for n in workflow.nodes])

        if not val_result.valid:
            for err in val_result.errors:
                print(f"Validation error: {err}", file=sys.stderr)
            return 1
        if compat["missing_implementations"]:
            print(
                f"Cannot execute workflow with unimplemented node types: "
                f"{', '.join(sorted(set(compat['missing_implementations'])))}",
                file=sys.stderr,
            )
            return 1

        yaml_text = wf_path.read_text(encoding="utf-8")
        db_path = Path(args.db).resolve() if args.db else settings.database_path
        with DatabaseManager(
            db_path,
            timeout_seconds=settings.storage.timeout_seconds,
            wal_enabled=settings.storage.wal_enabled,
        ) as db:
            repo = db.repositories
            assert repo is not None
            if repo.get_workflow(workflow.id) is None:
                repo.create_workflow(workflow.name, yaml_text, workflow.metadata.description, workflow_id=workflow.id)
            else:
                repo.update_workflow(workflow.id, definition_yaml=yaml_text, name=workflow.name)

            exec_row = repo.create_execution(workflow.id, trigger_type="cli", input_data=input_data)
            execution_id = exec_row["id"]
            repo.enqueue(
                execution_id,
                "execute_workflow",
                {"workflow_yaml": yaml_text, "input_data": input_data},
                idempotency_key=f"cli-run-{execution_id}-{uuid4().hex[:8]}",
                max_attempts=settings.execution.retry.max_attempts,
            )

            print("Execution started")
            worker = WorkflowWorker(
                db=db,
                engine=WorkflowEngine(http_client=app.http),
                settings=WorkerSettings(
                    worker_id="cli-worker",
                    max_concurrent=1,
                    poll_interval=0.1,
                    initial_delay=settings.execution.retry.initial_delay_seconds,
                    max_delay=settings.execution.retry.max_delay_seconds,
                ),
            )
            worker.process_once()

            final_exec = repo.get_execution(execution_id)
            steps = repo.list_steps(execution_id)
            total = len(steps)
            for idx, step in enumerate(steps, start=1):
                out_obj = step.get("output_data") or {}
                display_status = "skipped" if isinstance(out_obj, dict) and out_obj.get("skipped") else step["status"]
                print(f"[{idx}/{total}] {step['node_id']} ({step['node_type']})  {display_status}")

            duration = _format_duration(final_exec.get("started_at"), final_exec.get("finished_at"))
            status = final_exec["status"] if final_exec else "failed"
            print(f"\nExecution {status}.")
            print(f"Execution ID: {execution_id}")
            print(f"Duration: {duration}")
            if final_exec and final_exec.get("output_data"):
                out_data = final_exec["output_data"]
                if isinstance(out_data, str):
                    out_data = _redact_obj(json.loads(out_data))
                else:
                    out_data = _redact_obj(out_data)
                print(f"Outputs: {json.dumps(out_data, ensure_ascii=False)}")
            if final_exec and final_exec.get("error"):
                print(f"Error: {redact(final_exec['error'])}", file=sys.stderr)
            return 0 if status == "completed" else 1
    finally:
        app.stop()


def _cmd_executions_list(args: argparse.Namespace) -> int:
    settings = _load_settings(args.config, args.base_dir)
    db_path = Path(args.db).resolve() if args.db else settings.database_path
    with DatabaseManager(
        db_path,
        timeout_seconds=settings.storage.timeout_seconds,
        wal_enabled=settings.storage.wal_enabled,
    ) as db:
        repo = db.repositories
        assert repo is not None
        rows = repo.list_executions(status=args.status, limit=args.limit, offset=args.offset)

    if not rows:
        print("No executions found.")
        return 0

    for row in rows:
        duration = _format_duration(row.get("started_at"), row.get("finished_at"))
        print(
            f"{row['id']}  workflow={row['workflow_id']}  status={row['status']}  "
            f"created={row['created_at']}  duration={duration}"
        )
    return 0


def _cmd_executions_show(args: argparse.Namespace) -> int:
    settings = _load_settings(args.config, args.base_dir)
    db_path = Path(args.db).resolve() if args.db else settings.database_path
    with DatabaseManager(
        db_path,
        timeout_seconds=settings.storage.timeout_seconds,
        wal_enabled=settings.storage.wal_enabled,
    ) as db:
        repo = db.repositories
        assert repo is not None
        execution = repo.get_execution(args.execution_id)
        if execution is None:
            print(f"Execution '{args.execution_id}' not found.", file=sys.stderr)
            return 1
        steps = repo.list_steps(args.execution_id)

    duration = _format_duration(execution.get("started_at"), execution.get("finished_at"))
    print(f"Execution ID: {execution['id']}")
    print(f"Workflow: {execution['workflow_id']} (v{execution['workflow_version']})")
    print(f"Status: {execution['status']}")
    print(f"Trigger: {execution['trigger_type']}")
    print(f"Created: {execution['created_at']}")
    print(f"Duration: {duration}")

    if execution.get("input_data"):
        inp = execution["input_data"]
        if isinstance(inp, str):
            inp = _redact_obj(json.loads(inp))
        else:
            inp = _redact_obj(inp)
        print(f"Input: {json.dumps(inp, ensure_ascii=False)}")
    if execution.get("output_data"):
        out = execution["output_data"]
        if isinstance(out, str):
            out = _redact_obj(json.loads(out))
        else:
            out = _redact_obj(out)
        print(f"Output: {json.dumps(out, ensure_ascii=False)}")
    if execution.get("error"):
        print(f"Error: {redact(execution['error'])}")

    print(f"\nSteps ({len(steps)}):")
    for idx, step in enumerate(steps, start=1):
        step_out = step.get("output_data") or {}
        step_in = step.get("input_data") or {}
        display_status = "skipped" if isinstance(step_out, dict) and step_out.get("skipped") else step["status"]
        print(f"  [{idx}] {step['node_id']} ({step['node_type']}) - {display_status} ({step.get('duration_ms', 0)}ms)")
        if step_in:
            print(f"      input: {json.dumps(_redact_obj(step_in), ensure_ascii=False)}")
        if step_out:
            print(f"      output: {json.dumps(_redact_obj(step_out), ensure_ascii=False)}")
        if step.get("error"):
            print(f"      error: {redact(step['error'])}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="flowengine", description="FlowEngine CLI")
    parser.add_argument("--version", action="version", version=f"flowengine {__version__}")
    parser.add_argument("--config", help="Path to settings.yaml")
    parser.add_argument("--base-dir", help="Base directory for relative paths and path safety")
    parser.add_argument("--db", help="Override SQLite database path")

    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a workflow YAML file")
    p_val.add_argument("workflow", help="Path to workflow YAML")
    p_val.set_defaults(func=_cmd_validate)

    p_run = sub.add_parser("run", help="Execute a workflow YAML file via Worker + WorkflowEngine")
    p_run.add_argument("workflow", help="Path to workflow YAML")
    p_run.add_argument("--input", default="{}", help="JSON object input data")
    p_run.set_defaults(func=_cmd_run)

    p_exec = sub.add_parser("executions", help="Inspect persisted executions")
    exec_sub = p_exec.add_subparsers(dest="exec_command", required=True)

    p_list = exec_sub.add_parser("list", help="List persisted executions")
    p_list.add_argument("--status", help="Filter by execution status")
    p_list.add_argument("--limit", type=int, default=20, help="Max results")
    p_list.add_argument("--offset", type=int, default=0, help="Pagination offset")
    p_list.set_defaults(func=_cmd_executions_list)

    p_show = exec_sub.add_parser("show", help="Show execution details and steps")
    p_show.add_argument("execution_id", help="Execution ID")
    p_show.set_defaults(func=_cmd_executions_show)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
