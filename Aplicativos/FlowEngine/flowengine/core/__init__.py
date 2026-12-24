from __future__ import annotations

import hashlib
import logging
import threading
from enum import Enum
from pathlib import Path

from flowengine.config import Settings
from flowengine.events.dispatcher import EventDispatcher
from flowengine.events.models import NormalizedEvent
from flowengine.events.repositories import EventRepositories
from flowengine.integrations.credentials import get_credential_provider
from flowengine.integrations.http import HTTPClient, HTTPClientConfig
from flowengine.integrations.idempotency import IdempotencyManager, IdempotencyStore, HTTPIdempotencyPolicy
from flowengine.monitoring import configure_logging
from flowengine.nodes import register_core_nodes
from flowengine.nodes.registry import get_node_registry
from flowengine.plugins import PluginManager, PluginStatus
from flowengine.storage import DatabaseManager


class LifecycleState(str, Enum):
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class Application:
    def __init__(self, config_path: str | Path | None = None, *, base_dir: str | Path | None = None):
        self.config_path = config_path
        self.base_dir = base_dir
        self.state = LifecycleState.STOPPED
        self.settings: Settings | None = None
        self.database: DatabaseManager | None = None
        self.logger = logging.getLogger("flowengine")
        self._stopped = False
        self.worker: "WorkflowWorker | None" = None  # Phase 1.7: worker instance for API integration
        self.plugin_manager: PluginManager | None = None
        self.credential_provider: "CredentialProvider | None" = None
        self.http_client: HTTPClient | None = None
        self.idempotency_manager: IdempotencyManager | None = None
        self.event_dispatcher: EventDispatcher | None = None

    @property
    def plugins(self) -> PluginManager | None:
        """Alias for plugin_manager."""
        return self.plugin_manager

    @property
    def credentials(self) -> "CredentialProvider | None":
        """Credential provider instance."""
        return self.credential_provider

    @property
    def http(self) -> HTTPClient | None:
        """HTTP client instance."""
        return self.http_client

    def start(self) -> None:
        if self.state is LifecycleState.RUNNING:
            return
        self._stopped = False
        self.state = LifecycleState.STARTING
        try:
            self.settings = Settings.load(self.config_path, base_dir=self.base_dir)
            configure_logging(
                self.settings.resolve_path(self.settings.logging.config_path),
                self.settings.log_path,
                self.settings.logging.level,
            )
            self.logger = logging.getLogger("flowengine")
            self.logger.info("Inicializando FlowEngine")
            self.database = DatabaseManager(
                self.settings.database_path,
                self.settings.storage.timeout_seconds,
                wal_enabled=self.settings.storage.wal_enabled,
            )
            self.database.initialize()
            if self.settings.execution.recovery_enabled and self.database.repositories is not None:
                recovery = self.database.repositories.recover()
                if any(recovery.values()):
                    self.logger.warning("Recovery applied: %s", recovery)
                if self.database.connection is not None:
                    with self.database.lock:
                        event_repo = EventRepositories(self.database.connection)
                        event_repo.initialize()
                        reset_events = event_repo.reset_processing()
                        if reset_events:
                            self.logger.warning("Recovered %d stale processing events", reset_events)
                reconcile = self.database.repositories.reconcile_orphan_events(
                    source="waha",
                    max_attempts=self.settings.execution.retry.max_attempts,
                )
                if reconcile["recovered"] or reconcile["inconsistencies"]:
                    self.logger.warning("WAHA orphan event reconciliation: %s", reconcile)

            # Initialize credential provider
            self._init_credentials()

            # Initialize HTTP client
            self._init_http_client()

            # Initialize idempotency manager
            self._init_idempotency()

            # Register core node implementations before plugins
            registry = register_core_nodes(get_node_registry())

            # Phase 1.8.3: Plugin Manager integration
            self._init_plugins(registry)

            # Phase 1.9.4.2: EventDispatcher singleton & explicit WAHA associations
            self._init_event_dispatcher()

            self.state = LifecycleState.RUNNING
            self.logger.info("FlowEngine iniciado")
        except Exception:
            self.state = LifecycleState.ERROR
            if self.event_dispatcher is not None:
                try:
                    self.event_dispatcher.clear()
                except Exception:
                    self.logger.exception("Erro ao limpar EventDispatcher após falha no startup")
                self.event_dispatcher = None
            if self.plugin_manager is not None:
                try:
                    self.plugin_manager.shutdown_all()
                except Exception:
                    self.logger.exception("Erro ao encerrar plugins após falha no startup")
                self.plugin_manager = None
            if self.database is not None:
                self.database.close()
                self.database = None
            logging.getLogger("flowengine.startup").exception("Falha ao inicializar FlowEngine")
            raise

    def _active_nodes_from_db(self) -> set[str]:
        """Collect node types used by currently running executions in SQLite."""
        active: set[str] = set()
        if self.database is None or self.database.repositories is None:
            return active
        repo = self.database.repositories
        import yaml as _yaml

        for ex in repo.list_executions(status="running", limit=100):
            ex_id = ex.get("id")
            if ex_id:
                for step in repo.list_steps(ex_id):
                    nt = step.get("node_type")
                    if nt:
                        active.add(nt)
            wf_id = ex.get("workflow_id")
            if wf_id:
                wf = repo.get_workflow(wf_id)
                if wf and wf.get("definition_yaml"):
                    try:
                        parsed = _yaml.safe_load(wf["definition_yaml"]) or {}
                        for node in parsed.get("nodes") or []:
                            if isinstance(node, dict) and node.get("type"):
                                active.add(str(node["type"]))
                    except Exception:
                        pass
        return active

    def _init_credentials(self) -> None:
        """Initialize credential provider."""
        assert self.settings is not None
        assert self.database is not None
        assert self.database.repositories is not None

        try:
            self.credential_provider = get_credential_provider(
                self.settings,
                db_connection=self.database.repositories.db,
                db_lock=self.database.lock,
            )
            self.logger.info("Credential provider initialized: %s", type(self.credential_provider).__name__)
        except Exception as e:
            self.logger.warning("Credential provider initialization failed: %s", e)
            self.credential_provider = None

    def _init_http_client(self) -> None:
        """Initialize HTTP client with SSRF protection and credential integration."""
        assert self.settings is not None
        try:
            # Get SSRF config from settings (admin-only, defaults to secure)
            allow_private_ips = getattr(self.settings, 'http', None)
            if allow_private_ips and hasattr(allow_private_ips, 'allow_private_ips'):
                allow_private = allow_private_ips.allow_private_ips
            else:
                allow_private = False  # Secure default

            http_config = HTTPClientConfig(
                allow_private_ips=allow_private,
                max_connections=getattr(allow_private_ips, 'max_connections', 100) if allow_private_ips else 100,
                max_keepalive_connections=getattr(allow_private_ips, 'max_keepalive_connections', 20) if allow_private_ips else 20,
            )
            self.http_client = HTTPClient(
                config=http_config,
                credential_provider=self.credential_provider,
            )
            self.logger.info("HTTP client initialized with SSRF protection (allow_private_ips=%s)", allow_private)
        except Exception as e:
            self.logger.warning("HTTP client initialization failed: %s", e)
            self.http_client = None

    def _init_idempotency(self) -> None:
        """Initialize idempotency manager with SQLite storage."""
        assert self.database is not None
        assert self.database.repositories is not None
        try:
            # Use default policy - can be overridden per-node
            policy = HTTPIdempotencyPolicy()
            store = IdempotencyStore(
                connection=self.database.repositories.db,
                lock=self.database.lock,
            )
            store.initialize_schema()
            self.idempotency_manager = IdempotencyManager(store=store, policy=policy)
            self.logger.info("Idempotency manager initialized")
        except Exception as e:
            self.logger.warning("Idempotency manager initialization failed: %s", e)
            self.idempotency_manager = None

    def _init_plugins(self, registry: Any) -> None:
        """Initialize PluginManager, discover plugins, apply config, and load enabled ones."""
        assert self.settings is not None
        plugin_cfg = self.settings.plugins
        self.plugin_manager = PluginManager(
            plugin_dirs=self.settings.resolve_plugin_directories(),
            registry=registry,
            active_nodes_provider=self._active_nodes_from_db,
        )
        if not plugin_cfg.enabled:
            self.logger.info("Sistema de plugins globalmente desabilitado (plugins.enabled=false)")
            return

        self.plugin_manager.discover()
        known = self.plugin_manager.list_plugins()

        for pid, item_cfg in plugin_cfg.items.items():
            if pid not in known:
                self.logger.warning("Plugin configurado em plugins.items não encontrado: %s", pid)
                continue
            self.plugin_manager.set_configured_enabled(pid, item_cfg.enabled)
            if not item_cfg.enabled:
                known[pid].status = PluginStatus.DISABLED
                self.logger.info("Plugin desabilitado pela configuração: %s", pid)

        if plugin_cfg.auto_load:
            self.plugin_manager.load_all()

    def _init_event_dispatcher(self) -> None:
        """Initialize the single EventDispatcher instance and register explicit YAML associations."""
        assert self.settings is not None
        self.event_dispatcher = EventDispatcher()
        waha_cfg = self.settings.events.waha
        if not waha_cfg.enabled:
            self.logger.info("Associações de eventos WAHA desabilitadas (events.waha.enabled=false)")
            return

        repo = self.database.repositories if self.database is not None else None
        validated_associations: list[tuple[str, tuple[str, ...]]] = []
        validation_errors: list[str] = []

        for event_type, workflow_ids in waha_cfg.associations.items():
            if not workflow_ids:
                continue
            if repo is None:
                raise RuntimeError(
                    f"Database repositories unavailable to validate WAHA association '{event_type}'"
                )
            for wf_id in workflow_ids:
                wf = repo.get_workflow(wf_id)
                if wf is None:
                    validation_errors.append(
                        f"Associação WAHA '{event_type}' referencia workflow inexistente: '{wf_id}'"
                    )
                elif not wf.get("enabled", True):
                    validation_errors.append(
                        f"Associação WAHA '{event_type}' referencia workflow desabilitado: '{wf_id}'"
                    )
            validated_associations.append((event_type, tuple(workflow_ids)))

        if validation_errors:
            msg = "; ".join(validation_errors)
            self.logger.error("Falha na validação de associações WAHA: %s", msg)
            raise ValueError(msg)

        for event_type, wf_tuple in validated_associations:
            handler = self._build_waha_association_handler(event_type, wf_tuple)
            self.event_dispatcher.register(event_type, "waha", handler)
            self.logger.info(
                "Associação WAHA registrada: %s -> %s",
                event_type,
                ", ".join(wf_tuple),
            )

    def _build_waha_association_handler(self, event_type: str, workflow_ids: tuple[str, ...]):
        """Create an explicit handler that enqueues destination workflows with per-(event, workflow) idempotency."""

        def _handle_waha_event(event: NormalizedEvent) -> None:
            if self.settings is None or not self.settings.execution.enabled:
                raise RuntimeError("Execution is disabled (execution.enabled=false)")
            if self.database is None or self.database.repositories is None:
                raise RuntimeError("Database repositories unavailable")

            repo = self.database.repositories
            session = ""
            if isinstance(event.metadata, dict) and event.metadata.get("waha_session"):
                session = str(event.metadata["waha_session"])
            elif event.correlation_id:
                session = str(event.correlation_id)

            trigger_data = {
                "event_id": event.event_id,
                "source": event.source,
                "event_type": event.event_type,
                "session": session,
                "received_at": event.received_at,
            }
            input_data = {
                "event_id": event.event_id,
                "source": event.source,
                "event_type": event.event_type,
                "session": session,
                "payload": event.payload if event.payload is not None else {},
                "metadata": event.metadata if event.metadata is not None else {},
            }

            permanent_errors: list[str] = []
            transient_errors: list[str] = []
            max_attempts = self.settings.execution.retry.max_attempts

            for wf_id in workflow_ids:
                raw_key = f"event-wf:{event.source}:{session}:{event.event_id}:{wf_id}"
                idem_key = "evtwf-" + hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:48]
                try:
                    if repo.get_idempotency_key(idem_key) is not None:
                        continue
                    repo.create_execution_with_operation(
                        wf_id,
                        trigger_type="event",
                        trigger_data=trigger_data,
                        input_data=input_data,
                        idempotency_key=idem_key,
                        max_attempts=max_attempts,
                    )
                except (KeyError, ValueError) as exc:
                    if "already finalized" in str(exc).lower():
                        continue
                    permanent_errors.append(f"{wf_id}: {exc}")
                except Exception as exc:
                    transient_errors.append(f"{wf_id}: {exc}")

            if transient_errors:
                raise RuntimeError("; ".join(transient_errors + permanent_errors))
            if permanent_errors:
                raise ValueError("; ".join(permanent_errors))

        return _handle_waha_event

    def stop(self) -> None:
        """Synchronous stop - for CLI and non-async contexts."""
        if self._stopped:
            return
        self.state = LifecycleState.STOPPING
        database = self.database
        plugin_manager = self.plugin_manager
        http_client = self.http_client
        event_dispatcher = self.event_dispatcher
        self.database = None
        self.plugin_manager = None
        self.http_client = None
        self.event_dispatcher = None
        try:
            if event_dispatcher is not None:
                try:
                    event_dispatcher.clear()
                except Exception:
                    self.logger.exception("Erro ao limpar EventDispatcher")
            if http_client is not None and not http_client.is_closed:
                try:
                    import asyncio
                    # Create a new event loop for cleanup
                    loop = asyncio.new_event_loop()
                    try:
                        loop.run_until_complete(http_client.aclose())
                    finally:
                        try:
                            loop.close()
                        except Exception:
                            pass
                except Exception:
                    self.logger.exception("Erro ao fechar HTTP client")
            if plugin_manager is not None:
                try:
                    plugin_manager.shutdown_all()
                except Exception:
                    self.logger.exception("Erro durante shutdown de plugins")
            if database is not None:
                database.close()
            self.state = LifecycleState.STOPPED
            self._stopped = True
            self.logger.info("FlowEngine encerrado")
        except Exception:
            self.state = LifecycleState.ERROR
            self.logger.exception("Falha ao encerrar FlowEngine")
            raise

    async def astop(self) -> None:
        """Asynchronous stop - for API lifespan and async contexts."""
        if self._stopped:
            return
        self.state = LifecycleState.STOPPING
        database = self.database
        plugin_manager = self.plugin_manager
        http_client = self.http_client
        event_dispatcher = self.event_dispatcher
        self.database = None
        self.plugin_manager = None
        self.http_client = None
        self.event_dispatcher = None
        try:
            if event_dispatcher is not None:
                try:
                    event_dispatcher.clear()
                except Exception:
                    self.logger.exception("Erro ao limpar EventDispatcher")
            if http_client is not None and not http_client.is_closed:
                try:
                    await http_client.aclose()
                except Exception:
                    self.logger.exception("Erro ao fechar HTTP client")
            if plugin_manager is not None:
                try:
                    plugin_manager.shutdown_all()
                except Exception:
                    self.logger.exception("Erro durante shutdown de plugins")
            if database is not None:
                database.close()
            self.state = LifecycleState.STOPPED
            self._stopped = True
            self.logger.info("FlowEngine encerrado")
        except Exception:
            self.state = LifecycleState.ERROR
            self.logger.exception("Falha ao encerrar FlowEngine")
            raise

    def check(self) -> bool:
        return self.state is LifecycleState.RUNNING and self.database is not None and self.database.check()

    def info(self) -> dict[str, str]:
        return {
            "name": self.settings.project.name if self.settings else "FlowEngine",
            "version": self.settings.project.version if self.settings else "0.1.0",
            "state": self.state.value,
        }
