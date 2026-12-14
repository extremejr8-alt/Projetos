"""
Ponto de entrada do Aether Host — Fase 3.1 + 3.3 + 3.4 + 3.5
Inicialização controlada, health check, readiness granular, métricas, process manager, ConPTY manager, encerramento gracioso.
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
import threading
import time
from pathlib import Path

from aether_host.config import load_config, HostConfig, ConfigError, create_default_config_file
from aether_host.models import HealthState, HealthInfo, ReadinessState, ComponentStatus, SessionState, SessionInfo
from aether_host.catalog import CatalogManager
from aether_host.readiness import get_readiness_context, ReadinessContext
from aether_host.metrics import get_metrics_collector
from aether_host.process_manager import get_process_manager, reset_process_manager, LaunchError, ProcessNotFoundError
from aether_host.conpty_manager import get_conpty_manager, reset_conpty_manager
from aether_host.ipc_server import IpcServer


class AetherHost:
    """Host principal — Fase 3.1: fundação + Fase 3.3: readiness/métricas + Fase 3.4: process manager + Fase 3.5: ConPTY."""

    def __init__(self, config: HostConfig):
        self.config = config
        self._state = HealthState.STARTING
        self._start_time = time.monotonic()
        self._lock = threading.RLock()
        self._shutdown_event = threading.Event()

        # Fase 3.3: readiness e métricas
        self._readiness: ReadinessContext = get_readiness_context()
        self._metrics = get_metrics_collector(
            max_history=config.metrics_max_history,
            sample_interval=config.metrics_sample_interval,
        ) if config.metrics_enabled else None

        # Fase 3.4: process manager
        self._process_manager = get_process_manager(max_processes=config.max_sessions)

        # Fase 3.5: ConPTY manager
        self._conpty_manager = get_conpty_manager(max_sessions=config.max_sessions)

        # Fase 3.6: IPC server
        self._ipc_server = IpcServer(config)

        # Thread de monitoramento readiness
        self._readiness_thread: threading.Thread | None = None
        self._readiness_stop = threading.Event()

    @property
    def state(self) -> HealthState:
        with self._lock:
            return self._state

    @state.setter
    def state(self, value: HealthState) -> None:
        with self._lock:
            self._state = value

    @property
    def readiness(self) -> ReadinessContext:
        return self._readiness

    @property
    def metrics(self):
        return self._metrics

    def get_health(self) -> HealthInfo:
        """Retorna informações de saúde/readiness (compatibilidade Fase 3.1)."""
        with self._lock:
            # Mapear ReadinessState para HealthState para compatibilidade
            readiness_state = self._readiness.state
            health_state_map = {
                ReadinessState.UNINITIALIZED: HealthState.STARTING,
                ReadinessState.INITIALIZING: HealthState.STARTING,
                ReadinessState.LOCAL_READY: HealthState.READY,
                ReadinessState.GUI_SESSION_READY: HealthState.READY,
                ReadinessState.CORE_CONNECTED: HealthState.READY,
                ReadinessState.DEGRADED: HealthState.DEGRADED,
                ReadinessState.STOPPING: HealthState.STOPPING,
                ReadinessState.STOPPED: HealthState.STOPPED,
                ReadinessState.CRITICAL_ERROR: HealthState.DEGRADED,
            }
            mapped_state = health_state_map.get(readiness_state, HealthState.STARTING)

            # Componentes do readiness
            components = []
            for name, comp in self._readiness.components.items():
                components.append((name, comp.status.value))

            # Adicionar componentes legados se não presentes
            legacy_components = {
                "config": "loaded",
                "ipc": "not_implemented",
                "process_manager": "active" if self._process_manager.active_count > 0 else "idle",
                "conpty": "not_implemented",
            }
            for name, status in legacy_components.items():
                if name not in self._readiness.components:
                    components.append((name, status))

            # Obter sessões ativas do process manager
            active_sessions = self._process_manager.active_count

            return HealthInfo(
                state=mapped_state,
                host_version="0.1.0-fase3.6",
                uptime_seconds=time.monotonic() - self._start_time,
                active_sessions=active_sessions,
                max_sessions=self.config.max_sessions,
                local_time=time.strftime("%Y-%m-%d %H:%M:%S"),
                components=tuple(components),
            )

    def get_readiness_detail(self) -> dict:
        """Retorna readiness detalhado (Fase 3.3)."""
        return self._readiness.to_dict()

    def get_metrics_snapshot(self) -> dict:
        """Retorna snapshot de métricas atual (Fase 3.3)."""
        if self._metrics is None:
            return {"error": "metrics_disabled"}
        components = {name: comp.status.value for name, comp in self._readiness.components.items()}
        snapshot = self._metrics.get_current(components)
        return snapshot.to_dict()

    def get_metrics_summary(self) -> dict:
        """Retorna resumo agregado de métricas (Fase 3.3)."""
        if self._metrics is None:
            return {"error": "metrics_disabled"}
        return self._metrics.get_summary()

    def _readiness_monitor(self) -> None:
        """Thread de monitoramento periódico de readiness."""
        interval = self.config.readiness_check_interval
        while not self._readiness_stop.is_set():
            time.sleep(interval)
            if self._readiness_stop.is_set():
                break

            # Verificações periódicas
            self._perform_readiness_checks()

    def _perform_readiness_checks(self) -> None:
        """Executa verificações de readiness."""
        now = time.monotonic()

        # Verificar catálogo carregado
        if self.config.catalog:
            self._readiness.update_component(
                "catalog", self._readiness.components.get("catalog", ComponentStatus.HEALTHY).status
            )
        else:
            self._readiness.update_component("catalog", ComponentStatus.ERROR, "catálogo não carregado")

        # Atualizar uptime
        self._readiness.update_component(
            "uptime", ComponentStatus.HEALTHY, f"uptime: {now - self._start_time:.1f}s"
        )

    def start(self) -> None:
        """Inicializa o Host."""
        with self._lock:
            if self._state != HealthState.STARTING:
                raise RuntimeError(f"Host já iniciado: {self._state}")
            self._state = HealthState.STARTING

        # Transição readiness: UNINITIALIZED -> INITIALIZING
        self._readiness.transition(ReadinessState.INITIALIZING, "iniciando host")

        # Verificações iniciais
        try:
            # Config já validada no load_config
            self._readiness.update_component("config", ComponentStatus.HEALTHY, "configuração carregada")

            # Catálogo carregado
            if self.config.catalog:
                self._readiness.update_component("catalog", ComponentStatus.HEALTHY, "catálogo carregado")
            else:
                raise RuntimeError("Catálogo não disponível")

            # IPC server
            self._ipc_server.start()
            self._readiness.update_component("ipc", ComponentStatus.HEALTHY, "ipc server ativo")

            # Process manager ativo
            self._readiness.update_component("process_manager", ComponentStatus.HEALTHY, "process manager ativo")

            # ConPTY manager ativo
            self._readiness.update_component("conpty", ComponentStatus.HEALTHY, "conpty manager ativo")

            # Iniciar monitor de órfãos
            self._process_manager.start_orphan_monitor()

            # Transição: INITIALIZING -> LOCAL_READY
            self._readiness.transition(ReadinessState.LOCAL_READY, "host local pronto")

            with self._lock:
                self._state = HealthState.READY

            # Iniciar thread de monitoramento se métricas habilitadas
            if self._metrics and self.config.metrics_enabled:
                self._readiness_thread = threading.Thread(target=self._readiness_monitor, daemon=True)
                self._readiness_thread.start()

        except Exception as e:
            self._readiness.force_transition(ReadinessState.CRITICAL_ERROR, f"falha inicialização: {e}")
            with self._lock:
                self._state = HealthState.DEGRADED
            raise

    def stop(self, timeout: float = 10.0) -> None:
        """Encerra o Host graciosamente."""
        with self._lock:
            if self._state in (HealthState.STOPPING, HealthState.STOPPED):
                return
            self._state = HealthState.STOPPING

        self._readiness.transition(ReadinessState.STOPPING, "encerrando host")
        self._readiness_stop.set()
        self._shutdown_event.set()

        # Parar servidor IPC
        self._ipc_server.stop()

        # Aguardar thread de readiness
        if self._readiness_thread and self._readiness_thread.is_alive():
            self._readiness_thread.join(timeout=2.0)

        # Encerrar todos os processos via process manager
        self._process_manager.shutdown_all(timeout=timeout)

        with self._lock:
            self._state = HealthState.STOPPED

        self._readiness.transition(ReadinessState.STOPPED, "host parado")

    def wait_for_shutdown(self) -> None:
        """Bloqueia até sinal de encerramento."""
        self._shutdown_event.wait()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="aether-host",
        description="Aether Host — Fase 3.1 Fundação + 3.3 Readiness/Métricas",
    )
    parser.add_argument(
        "-c", "--config",
        help="Caminho para arquivo de configuração JSON",
        default=None,
    )
    parser.add_argument(
        "--create-config",
        help="Criar arquivo de configuração padrão no caminho especificado",
        metavar="PATH",
    )
    parser.add_argument(
        "--validate-config",
        help="Validar arquivo de configuração e sair",
        metavar="PATH",
    )
    parser.add_argument(
        "--health-check",
        action="store_true",
        help="Executar health check único e sair",
    )
    parser.add_argument(
        "--readiness-check",
        action="store_true",
        help="Executar readiness check detalhado e sair",
    )
    parser.add_argument(
        "--metrics-check",
        action="store_true",
        help="Executar metrics snapshot e sair",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="Aether Host 0.1.0-fase3.6",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    # Criar config padrão se solicitado
    if args.create_config:
        try:
            create_default_config_file(args.create_config)
            print(f"Configuração padrão criada em: {args.create_config}")
            return 0
        except OSError as e:
            print(f"Erro criando config: {e}", file=sys.stderr)
            return 1

    # Validar config se solicitado
    if args.validate_config:
        try:
            config = load_config(args.validate_config)
            print("Configuração válida")
            return 0
        except ConfigError as e:
            print(f"Erro de configuração: {e}", file=sys.stderr)
            return 1

    # Carregar configuração normal
    try:
        config = load_config(args.config)
    except ConfigError as e:
        print(f"Erro de configuração: {e}", file=sys.stderr)
        return 1

    # Instanciar host
    host = AetherHost(config)

    # Health check único se solicitado
    if args.health_check:
        host.start()
        health = host.get_health()
        print(json.dumps(health.to_dict(), ensure_ascii=False))
        return 0 if health.state == HealthState.READY else 1

    # Readiness check detalhado
    if args.readiness_check:
        host.start()
        readiness = host.get_readiness_detail()
        print(json.dumps(readiness, ensure_ascii=False))
        return 0 if readiness.get("ready_for_launch") else 1

    # Metrics check
    if args.metrics_check:
        host.start()
        metrics = host.get_metrics_snapshot()
        print(json.dumps(metrics, ensure_ascii=False))
        return 0

    # Inicializar
    try:
        host.start()
    except RuntimeError as e:
        print(f"Erro iniciando host: {e}", file=sys.stderr)
        return 1

    # Configurar sinais de encerramento
    shutdown_requested = threading.Event()

    def signal_handler(signum, frame):
        shutdown_requested.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Loop principal
    print("Aether Host iniciado (Fase 3.4 — readiness/métricas/process manager)")
    print(f"  Pipe: {config.pipe_name}")
    print(f"  Max sessões: {config.max_sessions}")
    print(f"  Buffer sessão: {config.session_buffer_bytes} bytes")
    print(f"  Métricas: {'habilitadas' if config.metrics_enabled else 'desabilitadas'}")
    print(f"  Readiness check interval: {config.readiness_check_interval}s")
    print("  Pressione Ctrl+C para encerrar")

    try:
        while not shutdown_requested.is_set():
            time.sleep(1.0)
            # Health check periódico e limpeza
    except KeyboardInterrupt:
        pass

    # Encerramento
    print("Encerrando...")
    host.stop()
    print("Host encerrado")
    return 0


if __name__ == "__main__":
    sys.exit(main())