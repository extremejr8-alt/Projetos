"""
Loop de monitoramento periódico com tratamento de sinais.
"""

from __future__ import annotations

import errno
import os
import signal
import time
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover - unsupported non-Unix platforms
    fcntl = None
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event, Lock

from .config import get_config
from .cpu import CPUCollector
from .logging_config import LoggedOperation, get_logger
from .memory import MemoryCollector
from .process_management import ProcessObserver
from .storage import Storage


@dataclass
class MonitorStats:
    """Estatísticas do monitor."""

    cycles_completed: int = 0
    cycles_failed: int = 0
    last_cycle_time: float = 0.0
    last_error: str | None = None
    start_time: float = 0.0


class CollectionTimeoutError(TimeoutError):
    """Coleta excedeu o prazo configurado."""


class MonitorAlreadyRunningError(RuntimeError):
    """Outra instância do RAM Guardian já mantém o lock do monitor."""


class _InterProcessLock:
    """Advisory file lock; o kernel libera o lock quando o processo termina."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._fd: int | None = None

    def acquire(self) -> None:
        if fcntl is None:
            raise RuntimeError(
                "Lock interprocesso indisponível: fcntl não é suportado neste sistema"
            )
        if self._fd is not None:
            raise RuntimeError("Lock interprocesso já adquirido por esta instância")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(fd)
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                raise MonitorAlreadyRunningError(
                    f"Outra instância do monitor já está ativa (lock: {self.path})"
                ) from exc
            raise
        self._fd = fd

    def release(self) -> None:
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


@contextmanager
def _collection_deadline(seconds: int) -> Iterator[None]:
    """Interrompe a coleta no processo atual, sem criar threads."""
    if not hasattr(signal, "SIGALRM") or not hasattr(signal, "setitimer"):
        raise RuntimeError("Timeout de coleta requer SIGALRM/ITIMER_REAL")

    previous_handler = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)

    def handle_timeout(signum, frame):
        raise CollectionTimeoutError(f"Coleta excedeu {seconds}s")

    signal.signal(signal.SIGALRM, handle_timeout)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        if previous_timer[0] > 0:
            signal.setitimer(signal.ITIMER_REAL, *previous_timer)


class Monitor:
    """Monitor periódico de recursos do sistema."""

    def __init__(
        self,
        config=None,
        storage: Storage | None = None,
        memory_collector: MemoryCollector | None = None,
        cpu_collector: CPUCollector | None = None,
        process_observer: ProcessObserver | None = None,
    ):
        self.config = config or get_config()
        self.storage = storage or Storage(self.config)
        self.memory_collector = memory_collector or MemoryCollector(self.config)
        self.cpu_collector = cpu_collector or CPUCollector(self.config)
        self.process_observer = process_observer
        self.logger = get_logger("monitor")

        self._stop_event = Event()
        self._run_lock = Lock()
        self._running = False
        self._stats = MonitorStats()
        self._signal_handlers_installed = False

    def _install_signal_handlers(self) -> None:
        """Instala handlers para SIGINT e SIGTERM."""
        if self._signal_handlers_installed:
            return

        def handle_signal(signum, frame):
            sig_name = signal.Signals(signum).name
            self.logger.info(f"Sinal recebido: {sig_name}, iniciando encerramento...")
            self.stop()

        signal.signal(signal.SIGINT, handle_signal)
        signal.signal(signal.SIGTERM, handle_signal)
        self._signal_handlers_installed = True

    def _remove_signal_handlers(self) -> None:
        """Remove handlers de sinal (restaura padrão)."""
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        self._signal_handlers_installed = False

    def run(self) -> MonitorStats:
        """
        Executa loop de monitoramento até stop() ser chamado.

        Returns:
            MonitorStats com estatísticas da execução.
        """
        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("Monitor já está em execução")

        lock_path = self.config.storage_path.with_name(
            self.config.storage_path.name + ".monitor.lock"
        )
        process_lock = _InterProcessLock(lock_path)
        try:
            process_lock.acquire()
        except BaseException:
            self._run_lock.release()
            raise

        try:
            if self._running:
                raise RuntimeError("Monitor já está em execução")

            self._running = True
            self._stop_event.clear()
            self._stats = MonitorStats(start_time=time.time())

            try:
                self._install_signal_handlers()
                self.logger.info(
                    "Monitor iniciado",
                    extra={
                        "interval_seconds": self.config.monitoring_interval,
                        "collect_processes": self.config.collect_processes,
                        "max_processes": self.config.max_processes,
                    },
                )
                self._run_loop()
            finally:
                self._running = False
                if self._signal_handlers_installed:
                    self._remove_signal_handlers()
                self.logger.info("Monitor encerrado", extra=self._stats.__dict__)

            return self._stats
        finally:
            process_lock.release()
            self._run_lock.release()

    def _run_loop(self) -> None:
        """Loop principal de coleta."""
        interval = self.config.monitoring_interval

        while not self._stop_event.is_set():
            cycle_start = time.time()

            try:
                with LoggedOperation(
                    self.logger, "coleta_ciclo", cycle=self._stats.cycles_completed + 1
                ):
                    self._collect_and_store_with_timeout()

                self._stats.cycles_completed += 1
                self._stats.last_cycle_time = time.time()
                self._stats.last_error = None

            except Exception as e:
                self._stats.cycles_failed += 1
                self._stats.last_error = str(e)
                self.logger.exception("Falha no ciclo de coleta")
                # Fail-soft: continua o loop

            # Calcula tempo para próximo ciclo
            elapsed = time.time() - cycle_start
            sleep_time = max(0, interval - elapsed)

            if sleep_time > 0:
                # Sleep em pequenos incrementos para responder rápido a stop()
                while sleep_time > 0 and not self._stop_event.is_set():
                    chunk = min(0.5, sleep_time)
                    time.sleep(chunk)
                    sleep_time -= chunk

    def _collect_and_store_with_timeout(self) -> None:
        """Executa uma coleta limitada ao prazo, sem worker concorrente."""
        with _collection_deadline(self.config.collection_timeout):
            self._collect_and_store()

    def _collect_and_store(self) -> None:
        """Executa uma coleta completa e armazena."""
        # Coleta memória
        memory = self.memory_collector.collect()

        # Coleta CPU (global + processos)
        cpu_global, processes = self.cpu_collector.collect_all()

        # Persiste tudo em transação única
        self.storage.save_all(memory, cpu_global, processes)

        # Process inventory is observational and fail-soft: a /proc restriction
        # must not stop memory/CPU collection or the monitor loop.
        observation = self.config._validated.get("process_observation", {})
        if observation.get("enabled", False):
            if self.process_observer is None:
                self.process_observer = ProcessObserver(self.config._config_path.parent)
            try:
                snapshot = self.process_observer.observe()
                self.logger.info(
                    "Inventário de processos atualizado",
                    extra={
                        "scan_status": snapshot["scan_status"],
                        "process_count": snapshot["process_count"],
                        "inaccessible_count": snapshot["inaccessible_count"],
                    },
                )
            except Exception:
                self.logger.exception("Falha na observação de processos")

    def stop(self) -> None:
        """Solicita encerramento do loop (thread-safe)."""
        if self._running:
            self.logger.info("Parada solicitada")
            self._stop_event.set()

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def stats(self) -> MonitorStats:
        return self._stats


def run_monitor(config=None) -> MonitorStats:
    """Função de conveniência para executar monitor."""
    monitor = Monitor(config)
    return monitor.run()
