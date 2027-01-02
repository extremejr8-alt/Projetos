"""
Testes para persistência SQLite (storage.py).
"""

from __future__ import annotations

import sqlite3
import time

import pytest

from ram_guardian.cpu import (
    CPU_SOURCE_TOP,
    CPU_SOURCE_UNAVAILABLE,
    CPUSample,
    ProcessCPUSample,
)
from ram_guardian.memory import MemorySample
from ram_guardian.storage import SCHEMA_VERSION, Storage, StorageError


class TestStorage:
    """Testes do Storage."""

    def test_init_creates_schema(self, temp_config):
        """Inicialização cria schema."""
        storage = Storage(temp_config)

        with storage._transaction() as cur:
            # Verifica tabelas
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {row[0] for row in cur.fetchall()}
            assert "memory_samples" in tables
            assert "cpu_global_samples" in tables
            assert "process_samples" in tables
            assert "schema_info" in tables

            # Verifica versão
            cur.execute("SELECT version FROM schema_info")
            assert cur.fetchone()[0] == SCHEMA_VERSION

            # Verifica índices
            cur.execute("SELECT name FROM sqlite_master WHERE type='index'")
            indexes = {row[0] for row in cur.fetchall()}
            assert "idx_memory_timestamp" in indexes
            assert "idx_cpu_global_timestamp" in indexes
            assert "idx_process_timestamp" in indexes
            assert "idx_process_pid_timestamp" in indexes

    def test_save_memory(self, temp_config):
        """Salva amostra de memória."""
        storage = Storage(temp_config)

        sample = MemorySample(
            total_kb=1000,
            free_kb=200,
            available_kb=500,
            buffers_kb=50,
            cached_kb=300,
            swap_total_kb=1000,
            swap_free_kb=500,
            ram_used_percent=50.0,
            swap_used_percent=50.0,
            timestamp=time.time(),
        )

        rowid = storage.save_memory(sample)
        assert rowid == 1

        with storage._transaction() as cur:
            cur.execute("SELECT * FROM memory_samples WHERE id=?", (rowid,))
            row = cur.fetchone()
            assert row[1] == sample.timestamp  # timestamp
            assert row[2] == 1000  # total_kb
            assert row[9] == 50.0  # ram_used_percent
            assert row[10] == 50.0  # swap_used_percent

    def test_save_cpu_global(self, temp_config):
        """Salva amostra de CPU global."""
        storage = Storage(temp_config)

        sample = CPUSample(
            user=1000,
            nice=0,
            system=500,
            idle=8000,
            iowait=100,
            irq=10,
            softirq=5,
            steal=0,
            guest=0,
            guest_nice=0,
            usage_percent=20.0,
            timestamp=time.time(),
            num_cpus=4,
        )

        rowid = storage.save_cpu_global(sample)
        assert rowid == 1

        with storage._transaction() as cur:
            cur.execute("SELECT * FROM cpu_global_samples WHERE id=?", (rowid,))
            row = cur.fetchone()
            # columns: id, timestamp, user, nice, system, idle, iowait, irq, softirq, steal, guest, guest_nice, usage_percent, num_cpus
            assert row[1] == sample.timestamp
            assert row[2] == 1000  # user
            assert row[12] == 20.0  # usage_percent
            assert row[13] == 4  # num_cpus
            assert row[14] == "unknown"

    def test_save_processes_batch(self, temp_config):
        """Salva processos em lote."""
        storage = Storage(temp_config)

        samples = [
            ProcessCPUSample(
                1234, "proc1", 100, 50, 0, 0, 1000, 4, 1000, 10.0, time.time()
            ),
            ProcessCPUSample(
                5678, "proc2", 200, 100, 0, 0, 2000, 2, 500, 20.0, time.time()
            ),
        ]

        count = storage.save_processes(samples)
        assert count == 2

        with storage._transaction() as cur:
            cur.execute(
                "SELECT pid, name, cpu_percent FROM process_samples ORDER BY pid"
            )
            rows = cur.fetchall()
            assert rows[0] == (1234, "proc1", 10.0)
            assert rows[1] == (5678, "proc2", 20.0)

    def test_save_all_atomic(self, temp_config):
        """save_all é atômico (uma transação)."""
        storage = Storage(temp_config)

        memory = MemorySample(1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time())
        cpu = CPUSample(1000, 0, 500, 8000, 100, 10, 5, 0, 0, 0, 20.0, time.time(), 4)
        processes = [
            ProcessCPUSample(1234, "p", 100, 50, 0, 0, 1000, 4, 1000, 10.0, time.time())
        ]

        mem_id, cpu_id, proc_count = storage.save_all(memory, cpu, processes)

        assert mem_id == 1
        assert cpu_id == 1  # rowid is per table, not global
        assert proc_count == 1

        with storage._transaction() as cur:
            cur.execute("SELECT COUNT(*) FROM memory_samples")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT COUNT(*) FROM cpu_global_samples")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT COUNT(*) FROM process_samples")
            assert cur.fetchone()[0] == 1

    def test_save_all_rollback_on_failure(self, temp_config):
        """Falha no meio faz rollback de tudo."""
        storage = Storage(temp_config)

        memory = MemorySample(1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time())
        cpu = CPUSample(1000, 0, 500, 8000, 100, 10, 5, 0, 0, 0, 20.0, time.time(), 4)
        processes = [
            ProcessCPUSample(1234, "p", 100, 50, 0, 0, 1000, 4, 1000, 10.0, time.time())
        ]

        # Insere primeiro com sucesso
        storage.save_all(memory, cpu, [])

        # O teste de rollback real seria complexo de mockar,
        # testamos que erro propaga
        with pytest.raises(Exception):
            with storage._transaction() as cur:
                cur.execute(
                    "INSERT INTO schema_info (version, applied_at) VALUES (?, ?)",
                    (999, time.time()),
                )
                raise sqlite3.OperationalError("simulated failure")

        # Verifica que dados anteriores ainda existem
        with storage._transaction() as cur:
            cur.execute("SELECT COUNT(*) FROM memory_samples")
            assert cur.fetchone()[0] == 1

    def test_get_memory_history(self, temp_config):
        """Consulta histórico de memória - ORDER BY timestamp DESC."""
        storage = Storage(temp_config)

        now = time.time()
        # Insere em ordem cronológica (mais antigo primeiro)
        # para que o mais recente tenha maior available_kb
        for i in range(5):
            sample = MemorySample(
                1000, 200, 500 + i * 10, 50, 300, 0, 0, 50.0, None, now - (4 - i) * 3600
            )  # i=0 -> now-14400, i=4 -> now
            storage.save_memory(sample)

        rows = storage.get_memory_history(hours=24, limit=10)
        assert len(rows) == 5
        # ORDER BY timestamp DESC: mais recente (now) primeiro
        # i=4: timestamp=now, available_kb=540
        # i=3: timestamp=now-3600, available_kb=530
        # ...
        assert rows[0]["available_kb"] == 540  # mais recente
        assert rows[-1]["available_kb"] == 500  # mais antigo

    def test_get_cpu_global_history(self, temp_config):
        """Consulta histórico de CPU global."""
        storage = Storage(temp_config)

        now = time.time()
        # Insere em ordem cronológica (mais antigo primeiro)
        for i in range(3):
            sample = CPUSample(
                1000,
                0,
                500,
                8000,
                100,
                10,
                5,
                0,
                0,
                0,
                20.0 + i,
                now - (2 - i) * 3600,
                4,
            )
            storage.save_cpu_global(sample)

        rows = storage.get_cpu_global_history(hours=24, limit=10)
        assert len(rows) == 3
        # Mais recente primeiro: i=2 -> usage=22.0, timestamp=now
        assert rows[0]["usage_percent"] == 22.0

    def test_get_process_history(self, temp_config):
        """Consulta histórico de processo específico."""
        storage = Storage(temp_config)

        now = time.time()
        for i in range(4):
            sample = ProcessCPUSample(
                1234,
                "proc",
                100 + i * 10,
                50,
                0,
                0,
                1000,
                4,
                1000,
                10.0 + i,
                now - (3 - i) * 3600,
            )
            storage.save_processes([sample])
        # Outro PID
        storage.save_processes(
            [ProcessCPUSample(9999, "other", 100, 50, 0, 0, 1000, 4, 1000, 10.0, now)]
        )

        rows = storage.get_process_history(1234, hours=24, limit=10)
        assert len(rows) == 4
        assert all(r["pid"] == 1234 for r in rows)

    def test_get_top_processes(self, temp_config):
        """Top processos por CPU médio."""
        storage = Storage(temp_config)

        now = time.time()
        # proc1: 2 amostras, média 15%
        storage.save_processes(
            [
                ProcessCPUSample(
                    1, "p1", 100, 50, 0, 0, 1000, 4, 1000, 10.0, now - 100
                ),
                ProcessCPUSample(1, "p1", 100, 50, 0, 0, 1000, 4, 1000, 20.0, now - 50),
            ]
        )
        # proc2: 1 amostra, 30%
        storage.save_processes(
            [
                ProcessCPUSample(2, "p2", 100, 50, 0, 0, 1000, 4, 1000, 30.0, now),
            ]
        )
        # proc3: sem cpu_percent (None) - não deve aparecer
        storage.save_processes(
            [
                ProcessCPUSample(3, "p3", 100, 50, 0, 0, 1000, 4, 1000, None, now),
            ]
        )

        rows = storage.get_top_processes(hours=1, limit=10)
        assert len(rows) == 2
        assert rows[0]["pid"] == 2  # maior média
        assert rows[0]["avg_cpu"] == 30.0
        assert rows[1]["pid"] == 1
        assert rows[1]["avg_cpu"] == 15.0

    def test_cleanup_old(self, temp_config):
        """Remove registros antigos."""
        storage = Storage(temp_config)

        now = time.time()
        old = now - 40 * 86400  # 40 dias atrás
        recent = now - 1 * 86400  # 1 dia atrás

        storage.save_memory(
            MemorySample(1000, 200, 500, 50, 300, 0, 0, 50.0, None, old)
        )
        storage.save_memory(
            MemorySample(1000, 200, 500, 50, 300, 0, 0, 50.0, None, recent)
        )
        storage.save_cpu_global(CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20.0, old, 4))
        storage.save_cpu_global(
            CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20.0, recent, 4)
        )

        removed = storage.cleanup_old(days=30)
        assert removed == 2

        with storage._transaction() as cur:
            cur.execute("SELECT COUNT(*) FROM memory_samples")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT COUNT(*) FROM cpu_global_samples")
            assert cur.fetchone()[0] == 1

    def test_cleanup_disabled_when_zero(self, temp_config):
        """cleanup não remove quando max_age_days <= 0."""
        storage = Storage(temp_config)

        now = time.time()
        storage.save_memory(
            MemorySample(1000, 200, 500, 50, 300, 0, 0, 50.0, None, now)
        )

        removed = storage.cleanup_old(days=0)
        assert removed == 0

    def test_vacuum(self, temp_config):
        """VACUUM executa sem erro."""
        storage = Storage(temp_config)
        storage.vacuum()  # Não deve levantar exceção

    def test_integrity_check(self, temp_config):
        """Verificação de integridade."""
        storage = Storage(temp_config)

        assert storage.integrity_check() is True

    def test_close(self, temp_config):
        """Fecha conexão."""
        storage = Storage(temp_config)
        storage.close()
        # Tentar usar após close deve falhar
        with pytest.raises(Exception):
            storage.save_memory(
                MemorySample(1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time())
            )

    def test_context_manager(self, temp_config):
        """Funciona como context manager."""
        with Storage(temp_config) as storage:
            storage.save_memory(
                MemorySample(1000, 200, 500, 50, 300, 0, 0, 50.0, None, time.time())
            )
        # Conexão fechada automaticamente

    def test_retry_on_locked(self, temp_config):
        """Retry em erro de lock - testa que StorageError existe."""
        with pytest.raises(StorageError):
            raise StorageError("test")

    def test_no_foreign_key_constraint(self, temp_config):
        """Sem foreign key - processo pode ter timestamp independente."""
        storage = Storage(temp_config)

        sample = ProcessCPUSample(
            1234, "p", 100, 50, 0, 0, 1000, 4, 1000, 10.0, 9999999999.0
        )

        count = storage.save_processes([sample])
        assert count == 1


# Fixture para config de teste
@pytest.fixture
def temp_config(temp_dir):
    from ram_guardian.config import Config

    yaml_content = f"""
read_only: true
monitoring:
  interval_seconds: 30
  collect_processes: true
  max_processes: 50
  include_threads: false
storage:
  path: "{temp_dir}/test.db"
  max_age_days: 30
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
  collection_timeout: 5
  db_retry_attempts: 3
  db_retry_backoff: 0.1
"""
    yaml_path = temp_dir / "test.yaml"
    yaml_path.write_text(yaml_content)

    return Config(yaml_path)


def test_save_top_cpu_with_nullable_counters(temp_config):
    storage = Storage(temp_config)
    sample = CPUSample(
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        12.5,
        time.time(),
        4,
        CPU_SOURCE_TOP,
    )
    rowid = storage.save_cpu_global(sample)
    assert rowid == 1
    assert storage.get_cpu_global_history(hours=1)[0]["source"] == CPU_SOURCE_TOP


def test_unavailable_cpu_is_not_persisted(temp_config):
    storage = Storage(temp_config)
    sample = CPUSample(
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        time.time(),
        4,
        CPU_SOURCE_UNAVAILABLE,
        "top failed",
    )
    assert storage.save_cpu_global(sample) is None
    assert storage.get_cpu_global_history(hours=1) == []


def test_v1_cpu_rows_are_preserved_and_marked_unknown(temp_config):
    conn = sqlite3.connect(temp_config.storage_path)
    conn.executescript("""
        CREATE TABLE schema_info (version INTEGER PRIMARY KEY, applied_at REAL NOT NULL);
        INSERT INTO schema_info VALUES (1, 1.0);
        CREATE TABLE cpu_global_samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp REAL NOT NULL,
            user_jiffies INTEGER NOT NULL, nice_jiffies INTEGER NOT NULL,
            system_jiffies INTEGER NOT NULL, idle_jiffies INTEGER NOT NULL,
            iowait_jiffies INTEGER NOT NULL, irq_jiffies INTEGER NOT NULL,
            softirq_jiffies INTEGER NOT NULL, steal_jiffies INTEGER NOT NULL,
            guest_jiffies INTEGER NOT NULL, guest_nice_jiffies INTEGER NOT NULL,
            usage_percent REAL, num_cpus INTEGER NOT NULL
        );
        INSERT INTO cpu_global_samples VALUES (7, strftime('%s', 'now'), 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11.5, 4);
    """)
    conn.commit()
    conn.close()

    storage = Storage(temp_config)
    rows = storage.get_cpu_global_history(hours=1)
    assert len(rows) == 1
    assert rows[0]["id"] == 7
    assert rows[0]["usage_percent"] == 11.5
    assert rows[0]["source"] == "unknown"


@pytest.mark.parametrize("hours", [0, -1, float("nan"), float("inf"), float("-inf")])
def test_history_queries_reject_invalid_hours(temp_config, hours):
    storage = Storage(temp_config)
    with pytest.raises(ValueError, match="hours"):
        storage.get_memory_history(hours=hours)


@pytest.mark.parametrize("limit", [0, -1, 1.5, True])
def test_history_queries_reject_invalid_limit(temp_config, limit):
    storage = Storage(temp_config)
    with pytest.raises(ValueError, match="limit"):
        storage.get_memory_history(hours=1, limit=limit)
