"""
Métricas locais do Aether Host — Fase 3.3
Coleta mínima de métricas sem segredos, com rotação e limites.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class MetricPoint:
    """Ponto de métrica individual."""

    name: str
    value: float
    timestamp: float
    labels: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "timestamp": self.timestamp,
            "labels": self.labels,
        }


@dataclass(frozen=True)
class SnapshotMetrics:
    """Snapshot de métricas atuais."""

    timestamp: float
    uptime_seconds: float
    cpu_percent: float
    memory_mb: float
    disk_free_gb: float
    active_sessions: int
    total_launches: int
    failed_launches: int
    ipc_messages_received: int
    ipc_messages_sent: int
    ipc_errors: int
    buffer_bytes_total: int
    components: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "uptime_seconds": self.uptime_seconds,
            "cpu_percent": self.cpu_percent,
            "memory_mb": self.memory_mb,
            "disk_free_gb": self.disk_free_gb,
            "active_sessions": self.active_sessions,
            "total_launches": self.total_launches,
            "failed_launches": self.failed_launches,
            "ipc_messages_received": self.ipc_messages_received,
            "ipc_messages_sent": self.ipc_messages_sent,
            "ipc_errors": self.ipc_errors,
            "buffer_bytes_total": self.buffer_bytes_total,
            "components": self.components,
        }


class MetricsCollector:
    """Coletor de métricas com buffer limitado e thread-safe."""

    def __init__(
        self,
        max_history: int = 1000,
        sample_interval: float = 5.0,
    ) -> None:
        self._max_history = max_history
        self._sample_interval = sample_interval

        # Contadores
        self._total_launches = 0
        self._failed_launches = 0
        self._ipc_messages_received = 0
        self._ipc_messages_sent = 0
        self._ipc_errors = 0
        self._active_sessions = 0
        self._buffer_bytes_total = 0

        # Histórico de snapshots (para tendências)
        self._history: deque[SnapshotMetrics] = deque(maxlen=max_history)

        # Lock
        self._lock = threading.RLock()

        # Process info cache
        self._process = None
        self._last_cpu_times = None
        self._last_cpu_check = 0.0

        # Start time
        self._start_time = time.monotonic()

    def _get_process(self):
        """Lazy load psutil.Process if available."""
        if self._process is None:
            try:
                import psutil
                self._process = psutil.Process(os.getpid())
            except ImportError:
                pass
        return self._process

    def _get_cpu_percent(self) -> float:
        """Obtém CPU percent (usa psutil se disponível, senão 0.0)."""
        proc = self._get_process()
        if proc is None:
            return 0.0

        try:
            return proc.cpu_percent(interval=None)
        except Exception:
            return 0.0

    def _get_memory_mb(self) -> float:
        """Obtém memória RSS em MB."""
        proc = self._get_process()
        if proc is None:
            return 0.0

        try:
            return proc.memory_info().rss / (1024 * 1024)
        except Exception:
            return 0.0

    def _get_disk_free_gb(self) -> float:
        """Obtém espaço livre no disco do working dir em GB."""
        try:
            import shutil
            total, used, free = shutil.disk_usage(os.getcwd())
            return free / (1024 ** 3)
        except Exception:
            return 0.0

    def increment_launches(self, success: bool = True) -> None:
        """Incrementa contador de lançamentos."""
        with self._lock:
            self._total_launches += 1
            if not success:
                self._failed_launches += 1

    def increment_ipc_received(self) -> None:
        with self._lock:
            self._ipc_messages_received += 1

    def increment_ipc_sent(self) -> None:
        with self._lock:
            self._ipc_messages_sent += 1

    def increment_ipc_errors(self) -> None:
        with self._lock:
            self._ipc_errors += 1

    def set_active_sessions(self, count: int) -> None:
        with self._lock:
            self._active_sessions = max(0, count)

    def set_buffer_bytes(self, bytes_count: int) -> None:
        with self._lock:
            self._buffer_bytes_total = max(0, bytes_count)

    def take_snapshot(self, components: dict[str, str] | None = None) -> SnapshotMetrics:
        """Captura snapshot atual de métricas."""
        with self._lock:
            now = time.time()
            uptime = time.monotonic() - self._start_time

            snapshot = SnapshotMetrics(
                timestamp=now,
                uptime_seconds=uptime,
                cpu_percent=self._get_cpu_percent(),
                memory_mb=self._get_memory_mb(),
                disk_free_gb=self._get_disk_free_gb(),
                active_sessions=self._active_sessions,
                total_launches=self._total_launches,
                failed_launches=self._failed_launches,
                ipc_messages_received=self._ipc_messages_received,
                ipc_messages_sent=self._ipc_messages_sent,
                ipc_errors=self._ipc_errors,
                buffer_bytes_total=self._buffer_bytes_total,
                components=components or {},
            )

            self._history.append(snapshot)
            return snapshot

    def get_current(self, components: dict[str, str] | None = None) -> SnapshotMetrics:
        """Retorna snapshot atual (sem adicionar ao histórico)."""
        with self._lock:
            now = time.time()
            uptime = time.monotonic() - self._start_time

            return SnapshotMetrics(
                timestamp=now,
                uptime_seconds=uptime,
                cpu_percent=self._get_cpu_percent(),
                memory_mb=self._get_memory_mb(),
                disk_free_gb=self._get_disk_free_gb(),
                active_sessions=self._active_sessions,
                total_launches=self._total_launches,
                failed_launches=self._failed_launches,
                ipc_messages_received=self._ipc_messages_received,
                ipc_messages_sent=self._ipc_messages_sent,
                ipc_errors=self._ipc_errors,
                buffer_bytes_total=self._buffer_bytes_total,
                components=components or {},
            )

    def get_history(self, limit: int | None = None) -> list[SnapshotMetrics]:
        """Retorna histórico de snapshots."""
        with self._lock:
            history = list(self._history)
            if limit:
                return history[-limit:]
            return history

    def get_summary(self) -> dict[str, Any]:
        """Retorna resumo agregado."""
        with self._lock:
            history = list(self._history)
            if not history:
                return {
                    "samples": 0,
                    "avg_cpu_percent": 0.0,
                    "max_cpu_percent": 0.0,
                    "avg_memory_mb": 0.0,
                    "max_memory_mb": 0.0,
                    "total_launches": self._total_launches,
                    "failed_launches": self._failed_launches,
                    "ipc_messages_received": self._ipc_messages_received,
                    "ipc_messages_sent": self._ipc_messages_sent,
                    "ipc_errors": self._ipc_errors,
                }

            cpu_values = [s.cpu_percent for s in history]
            mem_values = [s.memory_mb for s in history]

            return {
                "samples": len(history),
                "avg_cpu_percent": sum(cpu_values) / len(cpu_values),
                "max_cpu_percent": max(cpu_values),
                "avg_memory_mb": sum(mem_values) / len(mem_values),
                "max_memory_mb": max(mem_values),
                "total_launches": self._total_launches,
                "failed_launches": self._failed_launches,
                "ipc_messages_received": self._ipc_messages_received,
                "ipc_messages_sent": self._ipc_messages_sent,
                "ipc_errors": self._ipc_errors,
            }

    def reset(self) -> None:
        """Reseta contadores (apenas para testes)."""
        with self._lock:
            self._total_launches = 0
            self._failed_launches = 0
            self._ipc_messages_received = 0
            self._ipc_messages_sent = 0
            self._ipc_errors = 0
            self._active_sessions = 0
            self._buffer_bytes_total = 0
            self._history.clear()
            self._start_time = time.monotonic()


# Instância global singleton
_metrics_collector: MetricsCollector | None = None
_collector_lock = threading.Lock()


def get_metrics_collector(
    max_history: int = 1000,
    sample_interval: float = 5.0,
) -> MetricsCollector:
    """Obtém instância singleton do coletor de métricas."""
    global _metrics_collector
    with _collector_lock:
        if _metrics_collector is None:
            _metrics_collector = MetricsCollector(max_history, sample_interval)
        return _metrics_collector


def reset_metrics_collector() -> None:
    """Reseta coletor (apenas para testes)."""
    global _metrics_collector
    with _collector_lock:
        _metrics_collector = None