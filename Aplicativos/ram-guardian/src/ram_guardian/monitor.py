"""
Loop de monitoramento periódico com tratamento de sinais.
"""

from __future__ import annotations

import signal
import time
from dataclasses import dataclass
from threading import Event
from typing import Callable, Optional

from .config import get_config
from .cpu import CPUCollector
from .logging_config import get_logger, LoggedOperation
from .memory import MemoryCollector, MemorySample
from .storage import Storage


@dataclass
class MonitorStats:
    """Estatísticas do monitor."""
    cycles_completed: int = 0
    cycles_failed: int = 0
    last_cycle_time: float = 0.0
    last_error: Optional[str] = None
    start_time: float = 0.0


class Monitor:
    """Monitor periódico de recursos do sistema."""
    
    def __init__(self, config=None, storage: Optional[Storage] = None,
                 memory_collector: Optional[MemoryCollector] = None,
                 cpu_collector: Optional[CPUCollector] = None):
        self.config = config or get_config()
        self.storage = storage or Storage(self.config)
        self.memory_collector = memory_collector or MemoryCollector(self.config)
        self.cpu_collector = cpu_collector or CPUCollector(self.config)
        self.logger = get_logger("monitor")
        
        self._stop_event = Event()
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
        if self._running:
            raise RuntimeError("Monitor já está em execução")
        
        self._running = True
        self._stop_event.clear()
        self._stats = MonitorStats(start_time=time.time())
        
        self._install_signal_handlers()
        
        self.logger.info("Monitor iniciado", extra={
            "interval_seconds": self.config.monitoring_interval,
            "collect_processes": self.config.collect_processes,
            "max_processes": self.config.max_processes,
        })
        
        try:
            self._run_loop()
        finally:
            self._running = False
            self._remove_signal_handlers()
            self.logger.info("Monitor encerrado", extra=self._stats.__dict__)
        
        return self._stats
    
    def _run_loop(self) -> None:
        """Loop principal de coleta."""
        interval = self.config.monitoring_interval
        collection_timeout = self.config.collection_timeout
        
        while not self._stop_event.is_set():
            cycle_start = time.time()
            
            try:
                with LoggedOperation(self.logger, "coleta_ciclo", cycle=self._stats.cycles_completed + 1):
                    self._collect_and_store()
                
                self._stats.cycles_completed += 1
                self._stats.last_cycle_time = time.time()
                self._stats.last_error = None
                
            except Exception as e:
                self._stats.cycles_failed += 1
                self._stats.last_error = str(e)
                self.logger.error(f"Falha no ciclo de coleta: {e}", exc_info=True)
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
    
    def _collect_and_store(self) -> None:
        """Executa uma coleta completa e armazena."""
        # Coleta memória
        memory = self.memory_collector.collect()
        
        # Coleta CPU (global + processos)
        cpu_global, processes = self.cpu_collector.collect_all()
        
        # Persiste tudo em transação única
        self.storage.save_all(memory, cpu_global, processes)
    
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
