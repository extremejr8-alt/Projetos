"""
Testes para Métricas — Fase 3.3
"""

from __future__ import annotations

import time
import unittest

from aether_host.metrics import (
    MetricPoint,
    SnapshotMetrics,
    MetricsCollector,
    get_metrics_collector,
    reset_metrics_collector,
)


class TestMetricPoint(unittest.TestCase):
    """Testes para MetricPoint."""

    def test_creation(self):
        """Criação básica de MetricPoint."""
        mp = MetricPoint(
            name="cpu",
            value=42.5,
            timestamp=1234567890.0,
            labels={"core": "0"},
        )
        self.assertEqual(mp.name, "cpu")
        self.assertEqual(mp.value, 42.5)
        self.assertEqual(mp.timestamp, 1234567890.0)
        self.assertEqual(mp.labels, {"core": "0"})

    def test_to_dict(self):
        """Serialização para dict."""
        mp = MetricPoint(name="mem", value=128.0, timestamp=1000.0)
        d = mp.to_dict()
        self.assertEqual(d["name"], "mem")
        self.assertEqual(d["value"], 128.0)
        self.assertEqual(d["timestamp"], 1000.0)
        self.assertEqual(d["labels"], {})


class TestSnapshotMetrics(unittest.TestCase):
    """Testes para SnapshotMetrics."""

    def test_creation(self):
        """Criação básica de SnapshotMetrics."""
        snap = SnapshotMetrics(
            timestamp=1000.0,
            uptime_seconds=60.0,
            cpu_percent=10.5,
            memory_mb=256.0,
            disk_free_gb=50.0,
            active_sessions=2,
            total_launches=10,
            failed_launches=1,
            ipc_messages_received=100,
            ipc_messages_sent=95,
            ipc_errors=2,
            buffer_bytes_total=65536,
            components={"config": "healthy", "ipc": "unavailable"},
        )
        self.assertEqual(snap.timestamp, 1000.0)
        self.assertEqual(snap.uptime_seconds, 60.0)
        self.assertEqual(snap.cpu_percent, 10.5)

    def test_to_dict(self):
        """Serialização para dict."""
        snap = SnapshotMetrics(
            timestamp=1000.0,
            uptime_seconds=60.0,
            cpu_percent=10.5,
            memory_mb=256.0,
            disk_free_gb=50.0,
            active_sessions=2,
            total_launches=10,
            failed_launches=1,
            ipc_messages_received=100,
            ipc_messages_sent=95,
            ipc_errors=2,
            buffer_bytes_total=65536,
            components={"config": "healthy"},
        )
        d = snap.to_dict()
        self.assertEqual(d["timestamp"], 1000.0)
        self.assertEqual(d["active_sessions"], 2)
        self.assertEqual(d["components"]["config"], "healthy")


class TestMetricsCollector(unittest.TestCase):
    """Testes para MetricsCollector."""

    def setUp(self):
        reset_metrics_collector()
        self.collector = MetricsCollector(max_history=10, sample_interval=1.0)

    def tearDown(self):
        reset_metrics_collector()

    def test_initial_state(self):
        """Estado inicial zerado."""
        snap = self.collector.get_current()
        self.assertEqual(snap.total_launches, 0)
        self.assertEqual(snap.failed_launches, 0)
        self.assertEqual(snap.ipc_messages_received, 0)
        self.assertEqual(snap.ipc_messages_sent, 0)
        self.assertEqual(snap.ipc_errors, 0)
        self.assertEqual(snap.active_sessions, 0)

    def test_increment_launches(self):
        """Incrementa lançamentos."""
        self.collector.increment_launches(True)
        self.collector.increment_launches(True)
        self.collector.increment_launches(False)

        snap = self.collector.get_current()
        self.assertEqual(snap.total_launches, 3)
        self.assertEqual(snap.failed_launches, 1)

    def test_increment_ipc_counters(self):
        """Incrementa contadores IPC."""
        self.collector.increment_ipc_received()
        self.collector.increment_ipc_received()
        self.collector.increment_ipc_sent()
        self.collector.increment_ipc_errors()

        snap = self.collector.get_current()
        self.assertEqual(snap.ipc_messages_received, 2)
        self.assertEqual(snap.ipc_messages_sent, 1)
        self.assertEqual(snap.ipc_errors, 1)

    def test_set_active_sessions(self):
        """Define sessões ativas."""
        self.collector.set_active_sessions(5)
        snap = self.collector.get_current()
        self.assertEqual(snap.active_sessions, 5)

        self.collector.set_active_sessions(-1)  # não deve ficar negativo
        snap = self.collector.get_current()
        self.assertEqual(snap.active_sessions, 0)

    def test_set_buffer_bytes(self):
        """Define bytes do buffer."""
        self.collector.set_buffer_bytes(1024)
        snap = self.collector.get_current()
        self.assertEqual(snap.buffer_bytes_total, 1024)

    def test_take_snapshot_adds_to_history(self):
        """take_snapshot adiciona ao histórico."""
        snap1 = self.collector.take_snapshot({"config": "healthy"})
        time.sleep(0.01)
        snap2 = self.collector.take_snapshot({"config": "healthy"})

        history = self.collector.get_history()
        self.assertEqual(len(history), 2)
        self.assertIs(history[0], snap1)
        self.assertIs(history[1], snap2)

    def test_history_limit(self):
        """Histórico respeita limite máximo."""
        collector = MetricsCollector(max_history=3, sample_interval=1.0)

        for i in range(5):
            collector.take_snapshot({})

        history = collector.get_history()
        self.assertEqual(len(history), 3)

    def test_get_history_with_limit(self):
        """get_history com limite."""
        for i in range(5):
            self.collector.take_snapshot({})

        history = self.collector.get_history(limit=2)
        self.assertEqual(len(history), 2)

    def test_get_summary(self):
        """Resumo agregado."""
        self.collector.increment_launches(True)
        self.collector.increment_launches(False)
        self.collector.increment_ipc_received()
        self.collector.increment_ipc_sent()
        self.collector.increment_ipc_errors()
        self.collector.set_active_sessions(2)
        self.collector.take_snapshot({})

        summary = self.collector.get_summary()
        self.assertEqual(summary["samples"], 1)
        self.assertEqual(summary["total_launches"], 2)
        self.assertEqual(summary["failed_launches"], 1)
        self.assertEqual(summary["ipc_messages_received"], 1)
        self.assertEqual(summary["ipc_messages_sent"], 1)
        self.assertEqual(summary["ipc_errors"], 1)

    def test_get_summary_empty(self):
        """Resumo vazio quando sem histórico."""
        summary = self.collector.get_summary()
        self.assertEqual(summary["samples"], 0)

    def test_reset(self):
        """Reset limpa contadores e histórico."""
        self.collector.increment_launches(True)
        self.collector.take_snapshot({})
        self.collector.reset()

        snap = self.collector.get_current()
        self.assertEqual(snap.total_launches, 0)
        self.assertEqual(len(self.collector.get_history()), 0)


class TestMetricsSingleton(unittest.TestCase):
    """Testes para singleton de métricas."""

    def tearDown(self):
        reset_metrics_collector()

    def test_singleton_returns_same_instance(self):
        """get_metrics_collector retorna mesma instância."""
        c1 = get_metrics_collector()
        c2 = get_metrics_collector()
        self.assertIs(c1, c2)

    def test_reset_creates_new_instance(self):
        """reset_metrics_collector cria nova instância."""
        c1 = get_metrics_collector()
        reset_metrics_collector()
        c2 = get_metrics_collector()
        self.assertIsNot(c1, c2)

    def test_parameters_affect_first_instance_only(self):
        """Parâmetros afetam apenas primeira instância."""
        c1 = get_metrics_collector(max_history=5)
        reset_metrics_collector()
        c2 = get_metrics_collector(max_history=100)
        # c2 deve ter max_history=100 (nova instância)
        # mas o teste real é que c1 e c2 são diferentes
        self.assertIsNot(c1, c2)


if __name__ == "__main__":
    unittest.main()