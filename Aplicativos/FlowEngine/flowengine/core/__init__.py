from __future__ import annotations

import logging
from enum import Enum
from pathlib import Path

from flowengine.config import Settings
from flowengine.monitoring import configure_logging
from flowengine.nodes import register_core_nodes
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
            # Register core node implementations
            register_core_nodes()
            self.database = DatabaseManager(self.settings.database_path, self.settings.storage.timeout_seconds, wal_enabled=self.settings.storage.wal_enabled)
            self.database.initialize()
            if self.settings.execution.recovery_enabled and self.database.repositories is not None:
                recovery = self.database.repositories.recover()
                if any(recovery.values()):
                    self.logger.warning("Recovery applied: %s", recovery)
            self.state = LifecycleState.RUNNING
            self.logger.info("FlowEngine iniciado")
        except Exception:
            self.state = LifecycleState.ERROR
            if self.database is not None:
                self.database.close()
                self.database = None
            logging.getLogger("flowengine.startup").exception("Falha ao inicializar FlowEngine")
            raise

    def stop(self) -> None:
        if self._stopped:
            return
        self.state = LifecycleState.STOPPING
        database = self.database
        self.database = None
        try:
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
