from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any
import hashlib
import hmac
import json as _json
import secrets

import yaml
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from flowengine.core import Application
from flowengine.integrations.credentials import CredentialRef, CredentialValue
from flowengine.nodes.registry import get_node_registry
from flowengine.workflow import WorkflowDefinition, get_valid_node_types, validate_workflow
from flowengine.plugins.manager import PluginManager, PluginQueryResponse
from flowengine.plugins.models import (
    PluginMetadata,
    PluginValidationErrorItem,
    PluginValidationReport,
    PluginCompatibilityErrorItem,
    PluginCompatibilityReport,
)


class WorkflowInput(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    definition_yaml: str = Field(min_length=1, max_length=262144)
    enabled: bool = True


class WorkflowValidateRequest(BaseModel):
    definition_yaml: str = Field(min_length=1, max_length=262144)


class WorkflowValidateResponse(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    node_count: int = 0
    connection_count: int = 0
    node_types: list[str] = Field(default_factory=list)
    # Implementation availability (Phase 1.5.3)
    known_types: list[str] = Field(default_factory=list)
    available_types: list[str] = Field(default_factory=list)
    missing_implementations: list[str] = Field(default_factory=list)
    unknown_types: list[str] = Field(default_factory=list)
    executable: bool = False


class WorkflowSchemaResponse(BaseModel):
    workflow_schema: dict[str, Any] = Field(..., alias="schema")
    node_types: list[str]
    # Implementation availability (Phase 1.5.3)
    known_types: list[str] = []
    available_types: list[str] = []
    missing_implementations: list[str] = []


class ExecutionInput(BaseModel):
    workflow_id: str
    trigger_type: str = Field(default="manual", max_length=100)
    trigger_data: dict[str, Any] | None = None
    input_data: dict[str, Any] | None = None
    id: str | None = None


# Credentials API models (Phase 1.9.3)
class CredentialCreateRequest(BaseModel):
    namespace: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_-]*$")
    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_-]*$")
    type: str = Field(min_length=1, max_length=50, pattern=r"^(bearer|basic|api_key|oauth2|custom)$")
    value: dict[str, Any] = Field(min_length=1)
    expires_at: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$")
    metadata: dict[str, Any] | None = None


class CredentialUpdateRequest(BaseModel):
    value: dict[str, Any] | None = None
    expires_at: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$")
    metadata: dict[str, Any] | None = None


class CredentialResponse(BaseModel):
    namespace: str
    name: str
    type: str
    version: int
    expires_at: str | None
    metadata: dict[str, Any] | None
    created_at: str
    updated_at: str


class CredentialListResponse(BaseModel):
    credentials: list[CredentialResponse]


class KeyRotateResponse(BaseModel):
    new_key_version: int
    rotated_at: str


def create_app(application: Application | None = None) -> FastAPI:
    app_state = application or Application()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        app_state.start()
        try:
            yield
        finally:
            await app_state.astop()

    api = FastAPI(title="FlowEngine", version="0.1.0", lifespan=lifespan)
    api.state.application = app_state

    def repositories():
        if app_state.database is None or app_state.database.repositories is None:
            raise HTTPException(status_code=503, detail="Persistence unavailable")
        return app_state.database.repositories

    def require_admin_token(x_admin_token: str | None = Header(default=None, alias="X-Admin-Token")) -> None:
        """Validate admin token from X-Admin-Token header."""
        if app_state.settings is None:
            raise HTTPException(status_code=503, detail="Application not initialized")
        expected = app_state.settings.credentials.admin_token
        if not expected:
            raise HTTPException(status_code=503, detail="Admin token not configured")
        if not x_admin_token:
            raise HTTPException(status_code=401, detail="Missing X-Admin-Token header")
        if not secrets.compare_digest(x_admin_token, expected):
            raise HTTPException(status_code=403, detail="Invalid admin token")

    @api.get("/health")
    def health() -> dict[str, str]:
        if not app_state.check():
            raise HTTPException(status_code=503, detail="Application or database unavailable")
        return {"status": "ok", "state": app_state.state.value}

    @api.get("/api/v1/system/info")
    def system_info() -> dict[str, Any]:
        info = app_state.info()
        info["schema_version"] = app_state.database.schema_version if app_state.database else 0
        return info

    @api.post("/api/v1/workflows", status_code=201)
    def create_workflow(data: WorkflowInput):
        try:
            return repositories().create_workflow(data.name, data.definition_yaml, data.description, data.id, data.enabled)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @api.get("/api/v1/workflows")
    def list_workflows(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return repositories().list_workflows(limit, offset)

    @api.get("/api/v1/workflows/schema", response_model=WorkflowSchemaResponse)
    def workflow_schema():
        schema = WorkflowDefinition.model_json_schema()
        node_registry = get_node_registry()
        known_types = sorted(get_valid_node_types())
        available_types = node_registry.list_available()
        missing_implementations = sorted(set(known_types) - set(available_types))
        return {
            "schema": schema,
            "node_types": known_types,
            "known_types": known_types,
            "available_types": available_types,
            "missing_implementations": missing_implementations,
        }

    @api.post("/api/v1/workflows/validate", response_model=WorkflowValidateResponse)
    def validate_workflow(data: WorkflowValidateRequest):
        try:
            # Use enhanced validator with implementation checking
            from flowengine.workflow import WorkflowDefinition
            from flowengine.workflow.validator import WorkflowValidator
            from pydantic import ValidationError

            try:
                workflow_dict = yaml.safe_load(data.definition_yaml)
            except yaml.YAMLError as exc:
                # Return 422 for malformed YAML (backwards compatible)
                raise HTTPException(status_code=422, detail=f"Invalid YAML: {exc}") from exc

            try:
                workflow = WorkflowDefinition.model_validate(workflow_dict)
            except ValidationError as exc:
                # Return validation errors in the response body, not as HTTP 422
                errors = [f"{e['loc'][-1] if e['loc'] else 'unknown'}: {e['msg']}" for e in exc.errors()]
                return WorkflowValidateResponse(
                    valid=False,
                    errors=errors,
                    warnings=[],
                    node_count=0,
                    connection_count=0,
                    node_types=[],
                    known_types=[],
                    available_types=[],
                    missing_implementations=[],
                    unknown_types=[],
                    executable=False,
                )

            validator = WorkflowValidator(check_implementations=True)
            result = validator.validate(workflow)

            # Get implementation compatibility info
            node_registry = get_node_registry()
            node_types = [node.type for node in workflow.nodes]
            compatibility = node_registry.check_workflow_compatibility(node_types)

            return WorkflowValidateResponse(
                valid=result.valid,
                errors=result.errors,
                warnings=result.warnings,
                node_count=len(workflow.nodes),
                connection_count=len(workflow.connections),
                node_types=sorted(set(node_types)),
                known_types=compatibility["known_types"],
                available_types=compatibility["available_types"],
                missing_implementations=compatibility["missing_implementations"],
                unknown_types=compatibility["unknown_types"],
                executable=compatibility["executable"],
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @api.get("/api/v1/workflows/{workflow_id}")
    def get_workflow(workflow_id: str):
        result = repositories().get_workflow(workflow_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Workflow not found")
        return result

    @api.put("/api/v1/workflows/{workflow_id}")
    def update_workflow(workflow_id: str, data: WorkflowInput):
        try:
            result = repositories().update_workflow(workflow_id, name=data.name, description=data.description, definition_yaml=data.definition_yaml, enabled=data.enabled)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Workflow not found")
        return result

    @api.get("/api/v1/workflows/{workflow_id}/versions")
    def workflow_versions(workflow_id: str):
        if repositories().get_workflow(workflow_id) is None:
            raise HTTPException(status_code=404, detail="Workflow not found")
        return repositories().workflow_versions(workflow_id)

    @api.delete("/api/v1/workflows/{workflow_id}", status_code=204)
    def delete_workflow(workflow_id: str):
        try:
            deleted = repositories().delete_workflow(workflow_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="Workflow not found")

    @api.post("/api/v1/executions", status_code=202)
    def create_execution(
        data: ExecutionInput,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ):
        if app_state.settings is None or not app_state.settings.execution.enabled:
            raise HTTPException(
                status_code=409,
                detail="Workflow execution is disabled in configuration",
            )
        try:
            return repositories().create_execution_with_operation(
                data.workflow_id,
                trigger_type=data.trigger_type,
                trigger_data=data.trigger_data,
                input_data=data.input_data,
                execution_id=data.id,
                idempotency_key=idempotency_key,
                max_attempts=app_state.settings.execution.retry.max_attempts,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Workflow not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @api.get("/api/v1/executions")
    def list_executions(status: str | None = None, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return repositories().list_executions(status, limit, offset)

    @api.get("/api/v1/executions/{execution_id}")
    def get_execution(execution_id: str):
        result = repositories().get_execution(execution_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Execution not found")
        return result

    @api.post("/api/v1/executions/{execution_id}/cancel")
    def cancel_execution(execution_id: str):
        execution = repositories().get_execution(execution_id)
        if execution is None:
            raise HTTPException(status_code=404, detail="Execution not found")
        if execution["status"] not in {"pending", "queued", "running"}:
            raise HTTPException(status_code=409, detail="Execution is already terminal")
        if not repositories().set_execution_status(execution_id, "cancelled"):
            raise HTTPException(status_code=409, detail="Execution became terminal during cancellation")
        return repositories().get_execution(execution_id)

    @api.get("/api/v1/executions/{execution_id}/steps")
    def execution_steps(execution_id: str):
        if repositories().get_execution(execution_id) is None:
            raise HTTPException(status_code=404, detail="Execution not found")
        return repositories().list_steps(execution_id)

    @api.get("/api/v1/operations")
    def list_operations(status: str | None = None, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return repositories().list_operations(status, limit, offset)

    @api.get("/api/v1/system/metrics")
    def system_metrics():
        result = repositories().summary()
        result.update({"schema_version": app_state.database.schema_version})
        result["database_ok"] = int(app_state.database.check())
        return result

    # Plugin Management (Phase 1.8.6)
    @api.get("/api/v1/plugins", response_model=list[PluginQueryResponse])
    def list_plugins():
        """List all discovered plugins with their current status and metadata."""
        try:
            pm: PluginManager = app_state.plugin_manager
            if pm is None:
                raise HTTPException(status_code=503, detail="Plugin Manager unavailable")
            return pm.list_plugins_query()
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Internal error listing plugins") from exc

    @api.get("/api/v1/plugins/{plugin_id}", response_model=PluginQueryResponse)
    def get_plugin(plugin_id: str):
        """Get details of a specific plugin by ID."""
        try:
            pm: PluginManager = app_state.plugin_manager
            if pm is None:
                raise HTTPException(status_code=503, detail="Plugin Manager unavailable")
            response = pm.get_plugin_query(plugin_id)
            if response is None:
                raise HTTPException(status_code=404, detail=f"Plugin '{plugin_id}' not found")
            return response
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Internal error fetching plugin") from exc

    @api.get("/api/v1/plugins/{plugin_id}/validation")
    def validate_plugin_endpoint(plugin_id: str):
        """Validate a specific plugin and return the typed validation report."""
        try:
            pm: PluginManager = app_state.plugin_manager
            if pm is None:
                raise HTTPException(status_code=503, detail="Plugin Manager unavailable")
            report = pm.validate_plugin(plugin_id)
            if isinstance(report, tuple):
                struct_report, compat_report = report
                return {
                    "structural": {
                        "plugin_id": struct_report.plugin_id,
                        "status": struct_report.status,
                        "errors": [
                            {"code": e.code, "message": e.message, "severity": e.severity, "location": e.location}
                            for e in struct_report.errors
                        ],
                        "warnings": [
                            {"code": w.code, "message": w.message, "severity": w.severity, "location": w.location}
                            for w in struct_report.warnings
                        ],
                        "structural_ok": struct_report.structural_ok,
                        "needs_full_load": struct_report.needs_full_load,
                    },
                    "compatibility": {
                        "plugin_id": compat_report.plugin_id,
                        "status": compat_report.status,
                        "errors": [
                            {"code": e.code, "message": e.message, "severity": e.severity}
                            for e in compat_report.errors
                        ],
                        "warnings": [
                            {"code": w.code, "message": w.message, "severity": w.severity}
                            for w in compat_report.warnings
                        ],
                        "compatible": compat_report.compatible,
                    },
                }
            else:
                return {
                    "structural": {
                        "plugin_id": report.plugin_id,
                        "status": report.status,
                        "errors": [
                            {"code": e.code, "message": e.message, "severity": e.severity, "location": e.location}
                            for e in report.errors
                        ],
                        "warnings": [
                            {"code": w.code, "message": w.message, "severity": w.severity, "location": w.location}
                            for w in report.warnings
                        ],
                        "structural_ok": report.structural_ok,
                        "needs_full_load": report.needs_full_load,
                    },
                    "compatibility": None,
                }
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Internal error during validation") from exc

    @api.post("/api/v1/plugins/validate")
    def validate_all_plugins():
        """Validate all discovered plugins and return a consolidated report."""
        try:
            pm: PluginManager = app_state.plugin_manager
            if pm is None:
                raise HTTPException(status_code=503, detail="Plugin Manager unavailable")
            reports = pm.validate_all_plugins()
            result = {}
            for pid, (struct_report, compat_report) in reports.items():
                struct_data = {
                    "plugin_id": struct_report.plugin_id,
                    "status": struct_report.status,
                    "errors": [
                        {"code": e.code, "message": e.message, "severity": e.severity, "location": e.location}
                        for e in struct_report.errors
                    ],
                    "warnings": [
                        {"code": w.code, "message": w.message, "severity": w.severity, "location": w.location}
                        for w in struct_report.warnings
                    ],
                    "structural_ok": struct_report.structural_ok,
                    "needs_full_load": struct_report.needs_full_load,
                }
                compat_data = None
                if compat_report is not None:
                    compat_data = {
                        "plugin_id": compat_report.plugin_id,
                        "status": compat_report.status,
                        "errors": [
                            {"code": e.code, "message": e.message, "severity": e.severity}
                            for e in compat_report.errors
                        ],
                        "warnings": [
                            {"code": w.code, "message": w.message, "severity": w.severity}
                            for w in compat_report.warnings
                        ],
                        "compatible": compat_report.compatible,
                    }
                result[pid] = {"structural": struct_data, "compatibility": compat_data}
            return result
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Internal error during batch validation") from exc

    @api.post("/api/v1/plugins/{plugin_id}/activate")
    def activate_plugin_endpoint(plugin_id: str):
        """Activate a plugin using the operational PluginManager method."""
        try:
            pm: PluginManager = app_state.plugin_manager
            if pm is None:
                raise HTTPException(status_code=503, detail="Plugin Manager unavailable")
            response: PluginActivationResponse = pm.activate_plugin(plugin_id)
            return {
                "plugin_id": response.plugin_id,
                "success": response.success,
                "message": response.message,
                "previous_status": response.previous_status,
                "new_status": response.new_status,
            }
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Internal error during activation") from exc

    @api.post("/api/v1/plugins/{plugin_id}/deactivate")
    def deactivate_plugin_endpoint(plugin_id: str):
        """Deactivate a plugin using the operational PluginManager method."""
        try:
            pm: PluginManager = app_state.plugin_manager
            if pm is None:
                raise HTTPException(status_code=503, detail="Plugin Manager unavailable")
            response: PluginDeactivationResponse = pm.deactivate_plugin(plugin_id)
            return {
                "plugin_id": response.plugin_id,
                "success": response.success,
                "message": response.message,
                "previous_status": response.previous_status,
                "new_status": response.new_status,
                "nodes_removed": list(response.nodes_removed) if response.nodes_removed else None,
                "shutdown_error": response.shutdown_error,
            }
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Internal error during deactivation") from exc

    # Worker lifecycle endpoint (Phase 1.7)
    @api.get("/api/v1/worker/status")
    # Event receiver / webhook (Phase 1.9.2)
    # Event receiver / webhook (Phase 1.9.2)
    @api.post("/api/v1/events", status_code=202)
    async def receive_event(
        *,
        request: Request,
    ):
        """Receive an external event from a webhook or external source.

        - Validates Content-Type (application/json expected for payload).
        - Reads and validates the JSON payload.
        - Limits payload size via Content-Length header (max 1 MiB).
        - Normalizes the event and persists it to SQLite with deduplication.
        - Dispatches to registered handlers without executing workflows
          when execution is disabled.
        - Returns 202 with event_id.
        """
        # Validate Content-Type
        content_type = request.headers.get("Content-Type", "")
        if not content_type.startswith("application/json"):
            raise HTTPException(
                status_code=415,
                detail=f"Unsupported Content-Type: {content_type}. Expected application/json",
            )

        # Read body as bytes
        body = await request.body()

        # Validate payload size via Content-Length header (fallback to body size)
        content_length = request.headers.get("Content-Length")
        max_payload_size = 1048576  # 1 MiB
        if content_length:
            try:
                cl = int(content_length)
                if cl > max_payload_size or cl < 0:
                    raise HTTPException(
                        status_code=413,
                        detail="Payload exceeds maximum size of 1 MiB",
                    )
            except ValueError:
                pass

        # If body larger than Content-Length suggests, still check
        if len(body) > max_payload_size:
            raise HTTPException(
                status_code=413,
                detail="Payload exceeds maximum size of 1 MiB",
            )

        # Parse JSON payload
        import json as _json

        try:
            raw_payload = _json.loads(body)
        except _json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc

        # Build normalized event
        from uuid import uuid4
        from datetime import datetime, timezone

        event_id = str(uuid4())
        received_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")

        event = NormalizedEvent(
            event_id=event_id,
            source="unknown",
            event_type="unknown",
            received_at=received_at,
            payload=raw_payload if isinstance(raw_payload, dict) else None,
            metadata=None,
            correlation_id=None,
        )

        # We need source and event_type from the payload or query
        # For now, extract from payload if possible, otherwise use defaults
        if isinstance(raw_payload, dict):
            event = NormalizedEvent(
                event_id=event_id,
                source=raw_payload.get("source", "unknown"),
                event_type=raw_payload.get("event_type", "unknown"),
                received_at=received_at,
                payload=raw_payload if isinstance(raw_payload, dict) else None,
                metadata=None,
                correlation_id=raw_payload.get("correlation_id", None),
            )
        else:
            # Fallback: set source and event_type from defaults
            event = NormalizedEvent(
                event_id=event_id,
                source=event.source,
                event_type=event.event_type,
                received_at=received_at,
                payload=event.payload,
                metadata=event.metadata,
                correlation_id=event.correlation_id,
            )

        # Persist with deduplication (atomic via EventRepositories)
        if app_state.database is None or app_state.database.connection is None:
            raise HTTPException(status_code=503, detail="Persistence unavailable")

        from flowengine.events.repositories import EventRepositories
        repos = EventRepositories(app_state.database.connection)
        repos.initialize()
        persisted_id = repos.persist(event, deduplicate=True)

        # Mark as processing and dispatch to handlers
        try:
            if repos.mark_processing(persisted_id):
                from flowengine.events.dispatcher import EventDispatcher

                dispatcher = EventDispatcher()
                result = dispatcher.dispatch(event)

                # Mark as processed after successful dispatch
                repos.mark_processed(persisted_id)

                return {
                    "event_id": persisted_id,
                    "status": "accepted",
                    "delivered": result.get("delivered", 0),
                    "failed": result.get("failed", 0),
                    "source": event.source,
                    "event_type": event.event_type,
                }
        except Exception as exc:
            logger.exception("Error during event dispatch for %s", persisted_id)
            repos.mark_failed(persisted_id, str(exc))

        return {
            "event_id": persisted_id,
            "status": "accepted",
            "detail": "Event persisted; dispatch pending or failed",
        }

    # WAHA Webhook Receiver (Phase 1.9.4.1)
    @api.post("/api/v1/webhooks/waha", status_code=202)
    async def receive_waha_webhook(
        *,
        request: Request,
        x_waha_signature: str | None = Header(default=None, alias="X-Waha-Signature"),
    ):
        """Receive a WAHA webhook event with HMAC-SHA512 signature verification.

        - Validates Content-Type (application/json expected).
        - Validates payload size via Content-Length header (max 1 MiB).
        - Verifies HMAC-SHA512 signature on raw request bytes using secret from CredentialProvider.
        - Rejects missing or invalid signatures with 401.
        - Parses and validates WAHA envelope (event, session, payload).
        - Normalizes to NormalizedEvent contract with source="waha".
        - Persists with deduplication via EventRepositories (composite key: source + event_id).
        - Returns 202 for both new and duplicate events.
        """
        # Validate Content-Type
        content_type = request.headers.get("Content-Type", "")
        if not content_type.startswith("application/json"):
            raise HTTPException(
                status_code=415,
                detail=f"Unsupported Content-Type: {content_type}. Expected application/json",
            )

        # Read body as bytes
        body = await request.body()

        # Validate payload size via Content-Length header (fallback to body size)
        content_length = request.headers.get("Content-Length")
        max_payload_size = 1048576  # 1 MiB
        if content_length:
            try:
                cl = int(content_length)
                if cl > max_payload_size or cl < 0:
                    raise HTTPException(
                        status_code=413,
                        detail="Payload exceeds maximum size of 1 MiB",
                    )
            except ValueError:
                pass

        # If body larger than Content-Length suggests, still check
        if len(body) > max_payload_size:
            raise HTTPException(
                status_code=413,
                detail="Payload exceeds maximum size of 1 MiB",
            )

        # Verify HMAC-SHA512 signature
        if app_state.credential_provider is None:
            raise HTTPException(status_code=503, detail="Credential provider unavailable")

        try:
            # Get webhook secret from CredentialProvider (namespace="waha", name="webhook")
            from flowengine.integrations.credentials import CredentialRef
            waha_secret_ref = CredentialRef(namespace="waha", name="webhook")
            if not app_state.credential_provider.validate_ref(waha_secret_ref):
                raise HTTPException(status_code=503, detail="WAHA webhook secret not configured")
            secret_value = app_state.credential_provider.get(waha_secret_ref)
            # Expect secret value to have a "secret" key containing the HMAC key
            webhook_secret = secret_value.value.get("secret")
            if not webhook_secret:
                raise HTTPException(status_code=503, detail="WAHA webhook secret missing 'secret' field")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Failed to retrieve WAHA webhook secret") from exc

        # Verify signature if provided
        if x_waha_signature is None:
            raise HTTPException(status_code=401, detail="Missing X-Waha-Signature header")

        # Compute expected HMAC-SHA512 signature on raw body
        expected_signature = hmac.new(
            webhook_secret.encode("utf-8"),
            body,
            hashlib.sha512,
        ).hexdigest()

        # Constant-time comparison
        if not secrets.compare_digest(x_waha_signature, expected_signature):
            raise HTTPException(status_code=401, detail="Invalid signature")

        # Parse JSON payload
        try:
            raw_payload = _json.loads(body)
        except _json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc

        # Validate WAHA envelope structure
        if not isinstance(raw_payload, dict):
            raise HTTPException(status_code=400, detail="WAHA webhook payload must be a JSON object")

        # Required fields: event, session, payload
        waha_event = raw_payload.get("event")
        waha_session = raw_payload.get("session")
        waha_payload = raw_payload.get("payload")

        if not waha_event or not isinstance(waha_event, str):
            raise HTTPException(status_code=400, detail="Missing or invalid 'event' field")
        if not waha_session or not isinstance(waha_session, str):
            raise HTTPException(status_code=400, detail="Missing or invalid 'session' field")
        if waha_payload is None:
            raise HTTPException(status_code=400, detail="Missing 'payload' field")

        # Map WAHA event to NormalizedEvent event_type
        event_type_mapping = {
            "message": "message.received",
            "message.sent": "message.sent",
            "message.ack": "message.ack",
            "chat.updated": "chat.updated",
            "contact.updated": "contact.updated",
            "presence.update": "presence.update",
            "session.status": "session.status",
        }
        event_type = event_type_mapping.get(waha_event, f"waha.{waha_event}")

        # Use WAHA's message ID or generate deterministic one for deduplication
        # WAHA payload typically contains an 'id' or 'message_id' field for messages
        event_id = None
        if isinstance(waha_payload, dict):
            event_id = waha_payload.get("id") or waha_payload.get("message_id")
        if not event_id:
            # Deterministic fallback: SHA-256 of canonical JSON (session + event_type + payload)
            # Two identical events in the same session will produce the same event_id (deduplicated).
            # Two identical events in DIFFERENT sessions will produce DIFFERENT event_ids (both stored).
            canonical = _json.dumps({
                "session": waha_session,
                "event": waha_event,
                "payload": waha_payload,
            }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            event_id = "det-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]

        # Build normalized event
        from flowengine.events.models import NormalizedEvent
        from datetime import datetime, timezone

        received_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")

        event = NormalizedEvent(
            event_id=event_id,
            source="waha",
            event_type=event_type,
            received_at=received_at,
            payload=waha_payload if isinstance(waha_payload, dict) else {"raw": waha_payload},
            metadata={
                "waha_event": waha_event,
                "waha_session": waha_session,
            },
            correlation_id=waha_session,  # Use session as correlation ID
        )

        # Persist with deduplication (atomic via EventRepositories) - include session for per-session dedup
        if app_state.database is None or app_state.database.connection is None:
            raise HTTPException(status_code=503, detail="Persistence unavailable")

        from flowengine.events.repositories import EventRepositories
        with app_state.database.lock:
            repos = EventRepositories(app_state.database.connection)
            repos.initialize()
            persisted_id = repos.persist(event, deduplicate=True, session=waha_session)

        # Enqueue durable async dispatch_event job in pending_operations (no execution in HTTP cycle)
        repo = repositories()
        dispatch_raw = f"waha:{waha_session}:{persisted_id}"
        dispatch_idem_key = "evtdsp-" + hashlib.sha256(dispatch_raw.encode("utf-8")).hexdigest()[:48]
        max_attempts = app_state.settings.execution.retry.max_attempts if app_state.settings else 5
        if repo.get_idempotency_key(dispatch_idem_key) is None:
            try:
                repo.enqueue(
                    None,
                    "dispatch_event",
                    {
                        "event_id": persisted_id,
                        "source": "waha",
                        "session": waha_session,
                        "event_type": event_type,
                    },
                    idempotency_key=dispatch_idem_key,
                    max_attempts=max_attempts,
                )
            except ValueError as exc:
                if "already finalized" not in str(exc).lower():
                    raise

        return {
            "event_id": persisted_id,
            "status": "accepted",
            "source": "waha",
            "event_type": event_type,
            "waha_event": waha_event,
            "waha_session": waha_session,
        }

    def worker_status():
        """Get worker status and metrics if worker is running."""
        if app_state.worker is None:
            return {
                "running": False,
                "worker_id": None,
                "metrics": None,
            }
        return {
            "running": app_state.worker.is_running,
            "worker_id": app_state.worker.worker_id,
            "metrics": {
                "operations_processed": app_state.worker.metrics.operations_processed,
                "operations_completed": app_state.worker.metrics.operations_completed,
                "operations_failed": app_state.worker.metrics.operations_failed,
                "operations_retried": app_state.worker.metrics.operations_retried,
                "lease_claims": app_state.worker.metrics.lease_claims,
                "lease_waits": app_state.worker.metrics.lease_waits,
                "started_at": app_state.worker.metrics.started_at,
                "last_operation_at": app_state.worker.metrics.last_operation_at,
            },
        }

    # Credentials API endpoints (Phase 1.9.3) - require admin auth
    @api.get("/api/v1/credentials", response_model=CredentialListResponse)
    def list_credentials(_: None = Depends(require_admin_token)):
        """List all credential references (without values)."""
        if app_state.credential_provider is None:
            raise HTTPException(status_code=503, detail="Credential provider unavailable")

        creds = app_state.credential_provider.list_available()
        result = []
        for ref in creds:
            # Get metadata without value (no decryption)
            try:
                meta = app_state.credential_provider.get_metadata(ref)
                result.append(CredentialResponse(
                    namespace=meta.namespace,
                    name=meta.name,
                    type=meta.type,
                    version=meta.key_version,
                    expires_at=meta.expires_at,
                    metadata=meta.metadata,
                    created_at=meta.created_at,
                    updated_at=meta.updated_at,
                ))
            except Exception:
                # Skip credentials that can't be read
                pass
        return CredentialListResponse(credentials=result)

    @api.post("/api/v1/credentials", response_model=CredentialResponse, status_code=201)
    def create_credential(
        data: CredentialCreateRequest,
        _: None = Depends(require_admin_token),
    ):
        """Create a new credential."""
        if app_state.credential_provider is None:
            raise HTTPException(status_code=503, detail="Credential provider unavailable")

        ref = CredentialRef(namespace=data.namespace, name=data.name)
        if app_state.credential_provider.validate_ref(ref):
            raise HTTPException(status_code=409, detail=f"Credential already exists: {ref.namespace}/{ref.name}")

        try:
            app_state.credential_provider.create(
                ref,
                data.type,
                data.value,
                expires_at=data.expires_at,
                metadata=data.metadata,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Failed to create credential") from exc

        # Return metadata (without value, no decryption)
        meta = app_state.credential_provider.get_metadata(ref)
        return CredentialResponse(
            namespace=meta.namespace,
            name=meta.name,
            type=meta.type,
            version=meta.key_version,
            expires_at=meta.expires_at,
            metadata=meta.metadata,
            created_at=meta.created_at,
            updated_at=meta.updated_at,
        )

    @api.get("/api/v1/credentials/{namespace}/{name}", response_model=CredentialResponse)
    def get_credential(
        namespace: str,
        name: str,
        _: None = Depends(require_admin_token),
    ):
        """Get credential metadata (without value)."""
        if app_state.credential_provider is None:
            raise HTTPException(status_code=503, detail="Credential provider unavailable")

        ref = CredentialRef(namespace=namespace, name=name)
        if not app_state.credential_provider.validate_ref(ref):
            raise HTTPException(status_code=404, detail=f"Credential not found: {namespace}/{name}")

        try:
            meta = app_state.credential_provider.get_metadata(ref)
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Failed to read credential") from exc

        return CredentialResponse(
            namespace=meta.namespace,
            name=meta.name,
            type=meta.type,
            version=meta.key_version,
            expires_at=meta.expires_at,
            metadata=meta.metadata,
            created_at=meta.created_at,
            updated_at=meta.updated_at,
        )

    @api.patch("/api/v1/credentials/{namespace}/{name}", response_model=CredentialResponse)
    def update_credential(
        namespace: str,
        name: str,
        data: CredentialUpdateRequest,
        _: None = Depends(require_admin_token),
    ):
        """Update a credential's value and/or metadata."""
        if app_state.credential_provider is None:
            raise HTTPException(status_code=503, detail="Credential provider unavailable")

        ref = CredentialRef(namespace=namespace, name=name)
        if not app_state.credential_provider.validate_ref(ref):
            raise HTTPException(status_code=404, detail=f"Credential not found: {namespace}/{name}")

        if data.value is None and data.expires_at is None and data.metadata is None:
            raise HTTPException(status_code=400, detail="No fields to update")

        try:
            app_state.credential_provider.update(
                ref,
                data.value or {},  # If value not provided, this will fail - but provider handles it
                expires_at=data.expires_at,
                metadata=data.metadata,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Failed to update credential") from exc

        meta = app_state.credential_provider.get_metadata(ref)
        return CredentialResponse(
            namespace=meta.namespace,
            name=meta.name,
            type=meta.type,
            version=meta.key_version,
            expires_at=meta.expires_at,
            metadata=meta.metadata,
            created_at=meta.created_at,
            updated_at=meta.updated_at,
        )

    @api.delete("/api/v1/credentials/{namespace}/{name}", status_code=204)
    def delete_credential(
        namespace: str,
        name: str,
        _: None = Depends(require_admin_token),
    ):
        """Delete a credential."""
        if app_state.credential_provider is None:
            raise HTTPException(status_code=503, detail="Credential provider unavailable")

        ref = CredentialRef(namespace=namespace, name=name)
        if not app_state.credential_provider.validate_ref(ref):
            raise HTTPException(status_code=404, detail=f"Credential not found: {namespace}/{name}")

        deleted = app_state.credential_provider.delete(ref)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Credential not found: {namespace}/{name}")

    @api.post("/api/v1/credentials/rotate-kek", response_model=KeyRotateResponse)
    def rotate_kek(_: None = Depends(require_admin_token)):
        """Rotate the KEK (generate new KEK) with the CURRENT master key.

        This creates a new KEK version. Existing credentials are NOT re-encrypted.
        They will be re-encrypted lazily on next update.

        Master key migration is NOT exposed via API. It must be performed as an
        offline administrative procedure using the migrate_master_key() method
        directly on the SQLiteCredentialProvider instance. This prevents any
        risk of master key exposure in logs, tracebacks, or access logs.
        """
        if app_state.credential_provider is None:
            raise HTTPException(status_code=503, detail="Credential provider unavailable")

        try:
            from flowengine.integrations.credentials.sqlite_provider import SQLiteCredentialProvider
            if not isinstance(app_state.credential_provider, SQLiteCredentialProvider):
                raise HTTPException(status_code=501, detail="KEK rotation only supported for SQLite provider")

            new_version = app_state.credential_provider.rotate_kek()
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Failed to rotate KEK") from exc

        from datetime import datetime, timezone
        return KeyRotateResponse(
            new_key_version=new_version,
            rotated_at=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        )

    return api
