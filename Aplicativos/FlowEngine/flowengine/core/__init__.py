from __future__ import annotations

import logging
import threading
from enum import Enum
from pathlib import Path

from flowengine.config import Settings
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

            self.state = LifecycleState.RUNNING
            self.logger.info("FlowEngine iniciado")
        except Exception:
            self.state = LifecycleState.ERROR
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

    def stop(self) -> None:
        """Synchronous stop - for CLI and non-async contexts."""
        if self._stopped:
            return
        self.state = LifecycleState.STOPPING
        database = self.database
        plugin_manager = self.plugin_manager
        http_client = self.http_client
        self.database = None
        self.plugin_manager = None
        self.http_client = None
        try:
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
        self.database = None
        self.plugin_manager = None
        self.http_client = None
        try:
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
