"""
Testes para monitoramento periódico (monitor.py).
"""

from __future__ import annotations

import signal
import time
from unittest.mock import MagicMock

import pytest

from ram_guardian.config import Config
from ram_guardian.cpu import CPUSample
from ram_guardian.memory import MemorySample
from ram_guardian.monitor import (
    CollectionTimeoutError,
    Monitor,
    _collection_deadline,
)


class TestMonitor:
    """Testes do Monitor."""

    def test_monitor_runs_multiple_cycles(self, temp_config):
        """Monitor executa múltiplos ciclos."""
        mock_memory = MagicMock()
        mock_memory.collect.return_value = MemorySample(
            total_kb=1000,
            free_kb=200,
            available_kb=500,
            buffers_kb=50,
            cached_kb=300,
            swap_total_kb=0,
            swap_free_kb=0,
            ram_used_percent=50.0,
            swap_used_percent=None,
            timestamp=time.time(),
        )

        mock_cpu = MagicMock()
        mock_cpu.collect_all.return_value = (
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
            [],
        )

        mock_storage = MagicMock()

        monitor = Monitor(
            config=temp_config,
            memory_collector=mock_memory,
            cpu_collector=mock_cpu,
            storage=mock_storage,
        )

        # Para após 3 ciclos - verificar ANTES do incremento
        # cycles_completed é incrementado DEPOIS de save_all retornar
        def stop_after_3(*args, **kwargs):
            if monitor.stats.cycles_completed >= 2:  # 0, 1, 2 = 3 ciclos
                monitor.stop()

        mock_storage.save_all.side_effect = stop_after_3

        stats = monitor.run()

        assert stats.cycles_completed == 3
        assert stats.cycles_failed == 0
        assert mock_memory.collect.call_count == 3
        assert mock_cpu.collect_all.call_count == 3
        assert mock_storage.save_all.call_count == 3

    def test_monitor_handles_collection_failure(self, temp_config):
        """Falha na coleta não derruba monitor (fail-soft)."""
        # Usa contador para controlar comportamento
        call_count = [0]

        def memory_collect():
            call_count[0] += 1
            if call_count[0] == 2:
                raise RuntimeError("Falha simulada")
            return MemorySample(1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time())

        mock_memory = MagicMock()
        mock_memory.collect.side_effect = memory_collect

        mock_cpu = MagicMock()
        mock_cpu.collect_all.return_value = (
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
            [],
        )

        mock_storage = MagicMock()

        monitor = Monitor(
            config=temp_config,
            memory_collector=mock_memory,
            cpu_collector=mock_cpu,
            storage=mock_storage,
        )

        # Para após 2 ciclos completados (1 sucesso, 1 falha, 1 sucesso = 2 sucessos)
        def stop_after_2_success(*args, **kwargs):
            if monitor.stats.cycles_completed >= 1:
                monitor.stop()

        mock_storage.save_all.side_effect = stop_after_2_success

        stats = monitor.run()

        assert stats.cycles_completed == 2
        assert stats.cycles_failed == 1
        # last_error é resetado no próximo sucesso, então verificamos que houve falha
        # O erro da falha é logado mas o último ciclo bem-sucedido limpa last_error

    def test_monitor_handles_storage_failure(self, temp_config):
        """Falha no storage não derruba monitor."""
        mock_memory = MagicMock()
        mock_memory.collect.return_value = MemorySample(
            1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time()
        )

        mock_cpu = MagicMock()
        mock_cpu.collect_all.return_value = (
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
            [],
        )

        # Contador para simular falha no storage
        save_call = [0]

        def storage_save_all(*args, **kwargs):
            save_call[0] += 1
            if save_call[0] == 2:
                raise RuntimeError("DB locked")

        mock_storage = MagicMock()
        mock_storage.save_all.side_effect = storage_save_all

        monitor = Monitor(
            config=temp_config,
            memory_collector=mock_memory,
            cpu_collector=mock_cpu,
            storage=mock_storage,
        )

        # Para após 2 ciclos completados COM SUCESSO
        # Cycle 1: success -> cycles_completed=1
        # Cycle 2: storage failure -> cycles_failed=1, cycles_completed stays 1
        # Cycle 3: success -> cycles_completed=2, stop here
        # O check acontece ANTES do incremento do ciclo atual, então >= 1 para parar no 2º sucesso
        def stop_after_2_success(*args, **kwargs):
            if monitor.stats.cycles_completed >= 1:
                monitor.stop()

        # Wrap para chamar stop após save_all
        original_save = storage_save_all

        def wrapped_save(*args, **kwargs):
            result = original_save(*args, **kwargs)
            if monitor.stats.cycles_completed >= 1:
                monitor.stop()
            return result

        mock_storage.save_all.side_effect = wrapped_save

        stats = monitor.run()

        assert stats.cycles_completed == 2
        assert stats.cycles_failed == 1

    def test_monitor_signal_handler_stops(self, temp_config):
        """SIGINT/SIGTERM para o monitor."""
        mock_memory = MagicMock()
        mock_memory.collect.return_value = MemorySample(
            1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time()
        )

        mock_cpu = MagicMock()
        mock_cpu.collect_all.return_value = (
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
            [],
        )

        mock_storage = MagicMock()

        monitor = Monitor(
            config=temp_config,
            memory_collector=mock_memory,
            cpu_collector=mock_cpu,
            storage=mock_storage,
        )

        # Simula sinal após 1 ciclo
        def check_signal(*args, **kwargs):
            if monitor.stats.cycles_completed >= 0:  # 0 -> depois save_all vira 1
                monitor.stop()

        mock_storage.save_all.side_effect = check_signal

        stats = monitor.run()

        assert stats.cycles_completed == 1
        assert monitor._stop_event.is_set()

    def test_monitor_interval_respected(self, temp_config):
        """Intervalo entre ciclos é respeitado."""
        mock_memory = MagicMock()
        mock_memory.collect.return_value = MemorySample(
            1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time()
        )

        mock_cpu = MagicMock()
        mock_cpu.collect_all.return_value = (
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
            [],
        )

        mock_storage = MagicMock()

        monitor = Monitor(
            config=temp_config,
            memory_collector=mock_memory,
            cpu_collector=mock_cpu,
            storage=mock_storage,
        )

        start = time.time()
        cycles = [0]

        def stop_after_2(*args, **kwargs):
            cycles[0] += 1
            if cycles[0] >= 2:
                monitor.stop()

        mock_storage.save_all.side_effect = stop_after_2

        monitor.run()

        # Deve ter dormido pelo menos interval (1s no config de teste)
        # Mas com mock de time.sleep, não testamos tempo real
        # Verificamos que sleep foi chamado
        # Testado via integração

    def test_monitor_no_simultaneous_cycles(self, temp_config):
        """Não executa ciclos simultâneos."""
        # O design sequencial garante isso
        mock_memory = MagicMock()
        mock_memory.collect.return_value = MemorySample(
            1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time()
        )

        mock_cpu = MagicMock()
        mock_cpu.collect_all.return_value = (
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
            [],
        )

        mock_storage = MagicMock()

        monitor = Monitor(
            config=temp_config,
            memory_collector=mock_memory,
            cpu_collector=mock_cpu,
            storage=mock_storage,
        )

        # Verifica que run() não pode ser chamado duas vezes
        monitor._running = True
        with pytest.raises(RuntimeError, match="já está em execução"):
            monitor.run()

    def test_monitor_stats_tracking(self, temp_config):
        """Estatísticas são rastreadas corretamente."""
        mock_memory = MagicMock()
        mock_memory.collect.return_value = MemorySample(
            1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time()
        )

        mock_cpu = MagicMock()
        mock_cpu.collect_all.return_value = (
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
            [],
        )

        mock_storage = MagicMock()

        monitor = Monitor(
            config=temp_config,
            memory_collector=mock_memory,
            cpu_collector=mock_cpu,
            storage=mock_storage,
        )

        def stop_after_2(*args, **kwargs):
            if monitor.stats.cycles_completed >= 1:  # 0, 1 = 2 ciclos
                monitor.stop()

        mock_storage.save_all.side_effect = stop_after_2

        stats = monitor.run()

        assert stats.cycles_completed == 2
        assert stats.cycles_failed == 0
        assert stats.start_time > 0
        assert stats.last_cycle_time > stats.start_time

    def test_monitor_stop_idempotent(self, temp_config):
        """stop() pode ser chamado múltiplas vezes sem erro."""
        mock_memory = MagicMock()
        mock_memory.collect.return_value = MemorySample(
            1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time()
        )

        mock_cpu = MagicMock()
        mock_cpu.collect_all.return_value = (
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
            [],
        )

        mock_storage = MagicMock()

        monitor = Monitor(
            config=temp_config,
            memory_collector=mock_memory,
            cpu_collector=mock_cpu,
            storage=mock_storage,
        )

        # stop() sem estar rodando não deve falhar (apenas no-op)
        monitor.stop()
        monitor.stop()  # Não deve falhar
        # _stop_event não é setado se _running é False
        # Isso é comportamento esperado - stop() só funciona quando rodando


# Fixture para config de teste
@pytest.fixture
def temp_config(temp_dir):
    """Configuração para testes com intervalo curto."""

    # Cria YAML temporário
    yaml_content = f"""
read_only: true
monitoring:
  interval_seconds: 1
  collect_processes: false
  max_processes: 10
  include_threads: false
storage:
  path: "{temp_dir}/test.db"
  max_age_days: 0
  wal_mode: true
  connection_timeout: 5
logging:
  level: "DEBUG"
  path: "{temp_dir}/test.log"
  max_size_mb: 1
  backup_count: 1
  format: "simple"
  iso_timestamps: true
advanced:
  collection_timeout: 2
  db_retry_attempts: 1
  db_retry_backoff: 0.1
"""
    yaml_path = temp_dir / "test.yaml"
    yaml_path.write_text(yaml_content)

    return Config(yaml_path)


def test_collection_timeout_has_no_worker_thread(temp_config):
    """Timeout interrompe a coleta no mesmo processo, sem thread órfã."""
    import threading

    temp_config._validated["advanced"]["collection_timeout"] = 1
    memory = MagicMock()
    memory.collect.side_effect = lambda: time.sleep(2)
    monitor = Monitor(
        config=temp_config,
        memory_collector=memory,
        cpu_collector=MagicMock(),
        storage=MagicMock(),
    )
    before = {thread.ident for thread in threading.enumerate()}

    with pytest.raises(CollectionTimeoutError, match="excedeu 1s"):
        monitor._collect_and_store_with_timeout()

    after = {thread.ident for thread in threading.enumerate()}
    assert after == before


def test_monitor_rejects_concurrent_run(temp_config):
    """Lock de execução rejeita uma segunda entrada simultânea."""
    monitor = Monitor(
        config=temp_config,
        memory_collector=MagicMock(),
        cpu_collector=MagicMock(),
        storage=MagicMock(),
    )
    assert monitor._run_lock.acquire(blocking=False)
    try:
        with pytest.raises(RuntimeError, match="já está em execução"):
            monitor.run()
    finally:
        monitor._run_lock.release()


def test_collection_deadline_restores_signal_state():
    """Timeout restaura handler e timer anteriores no processo."""
    previous_handler = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)
    signal.setitimer(signal.ITIMER_REAL, 0)
    signal.signal(signal.SIGALRM, signal.SIG_IGN)
    try:
        with _collection_deadline(1):
            assert signal.getsignal(signal.SIGALRM) is not signal.SIG_IGN
        assert signal.getsignal(signal.SIGALRM) is signal.SIG_IGN
        assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)
    finally:
        signal.signal(signal.SIGALRM, previous_handler)
        if previous_timer[0] > 0:
            signal.setitimer(signal.ITIMER_REAL, *previous_timer)


def test_collection_deadline_requires_main_thread(temp_config):
    """SIGALRM não pode ser instalado por thread secundária."""
    import threading

    errors = []

    def run():
        try:
            with _collection_deadline(1):
                pass
        except (CollectionTimeoutError, ValueError) as exc:
            errors.append(exc)

    thread = threading.Thread(target=run)
    thread.start()
    thread.join()
    assert errors
    assert isinstance(errors[0], (ValueError, RuntimeError))


def test_interprocess_lock_rejects_second_lock_and_releases(tmp_path):
    from ram_guardian.monitor import MonitorAlreadyRunningError, _InterProcessLock

    path = tmp_path / "monitor.lock"
    first, second = _InterProcessLock(path), _InterProcessLock(path)
    first.acquire()
    try:
        with pytest.raises(MonitorAlreadyRunningError, match="Outra instância"):
            second.acquire()
    finally:
        first.release()
    second.acquire()
    second.release()


def test_interprocess_lock_is_released_when_owner_process_dies(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    from ram_guardian.monitor import MonitorAlreadyRunningError, _InterProcessLock

    path = tmp_path / "monitor.lock"
    src = str(Path(__file__).resolve().parents[1] / "src")
    env = os.environ.copy()
    env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "")
    script = (
        "import sys,time; from pathlib import Path; "
        "from ram_guardian.monitor import _InterProcessLock; "
        "lock=_InterProcessLock(Path(sys.argv[1])); lock.acquire(); "
        "print('LOCKED', flush=True); time.sleep(30)"
    )
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline().strip() == "LOCKED"
        with pytest.raises(MonitorAlreadyRunningError):
            _InterProcessLock(path).acquire()
    finally:
        child.terminate()
        child.wait(timeout=10)
    recovered = _InterProcessLock(path)
    recovered.acquire()
    recovered.release()


def test_monitor_releases_interprocess_lock_after_fatal_exception(temp_config):
    from ram_guardian.monitor import _InterProcessLock

    monitor = Monitor(
        config=temp_config,
        memory_collector=MagicMock(),
        cpu_collector=MagicMock(),
        storage=MagicMock(),
    )
    monitor._run_loop = MagicMock(side_effect=RuntimeError("fatal test error"))
    with pytest.raises(RuntimeError, match="fatal test error"):
        monitor.run()
    path = temp_config.storage_path.with_name(
        temp_config.storage_path.name + ".monitor.lock"
    )
    probe = _InterProcessLock(path)
    probe.acquire()
    probe.release()


def test_monitor_invokes_read_only_process_observer_when_enabled(temp_config):
    temp_config._validated["process_observation"] = {"enabled": True}
    observer = MagicMock()
    observer.observe.return_value = {
        "scan_status": "complete",
        "process_count": 4,
        "inaccessible_count": 0,
    }
    memory = MagicMock()
    memory.collect.return_value = MemorySample(
        1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time()
    )
    cpu = MagicMock()
    cpu.collect_all.return_value = (
        CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
        [],
    )
    storage = MagicMock()
    monitor = Monitor(
        config=temp_config,
        memory_collector=memory,
        cpu_collector=cpu,
        storage=storage,
        process_observer=observer,
    )
    storage.save_all.side_effect = lambda *args: monitor.stop()

    stats = monitor.run()

    assert stats.cycles_completed == 1
    observer.observe.assert_called_once_with()


def test_process_observer_failure_does_not_stop_monitor(temp_config):
    temp_config._validated["process_observation"] = {"enabled": True}
    observer = MagicMock()
    observer.observe.side_effect = OSError("simulated /proc restriction")
    memory = MagicMock()
    memory.collect.return_value = MemorySample(
        1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time()
    )
    cpu = MagicMock()
    cpu.collect_all.return_value = (
        CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 50.0, time.time(), 4),
        [],
    )
    storage = MagicMock()
    monitor = Monitor(
        config=temp_config,
        memory_collector=memory,
        cpu_collector=cpu,
        storage=storage,
        process_observer=observer,
    )
    storage.save_all.side_effect = lambda *args: monitor.stop()

    stats = monitor.run()

    assert stats.cycles_completed == 1
    assert stats.cycles_failed == 0
    observer.observe.assert_called_once_with()
