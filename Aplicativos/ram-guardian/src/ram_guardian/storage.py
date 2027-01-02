"""
Persistência SQLite para métricas do RAM Guardian.
"""

from __future__ import annotations

import math
import sqlite3
import time
from collections.abc import Generator
from contextlib import contextmanager

from .config import get_config
from .cpu import CPU_SOURCE_UNAVAILABLE, CPUSample, ProcessCPUSample
from .memory import MemorySample

SCHEMA_VERSION = 2

SCHEMA_SQL = """
-- Tabela de metadados do schema
CREATE TABLE IF NOT EXISTS schema_info (
    version INTEGER PRIMARY KEY,
    applied_at REAL NOT NULL
);

-- Amostras de memória global
CREATE TABLE IF NOT EXISTS memory_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp REAL NOT NULL,           -- Unix timestamp
    total_kb INTEGER NOT NULL,
    free_kb INTEGER NOT NULL,
    available_kb INTEGER NOT NULL,
    buffers_kb INTEGER NOT NULL,
    cached_kb INTEGER NOT NULL,
    swap_total_kb INTEGER NOT NULL,
    swap_free_kb INTEGER NOT NULL,
    ram_used_percent REAL NOT NULL,
    swap_used_percent REAL             -- NULL se sem swap
);

-- Amostras de CPU global
CREATE TABLE IF NOT EXISTS cpu_global_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp REAL NOT NULL,
    user_jiffies INTEGER,
    nice_jiffies INTEGER,
    system_jiffies INTEGER,
    idle_jiffies INTEGER,
    iowait_jiffies INTEGER,
    irq_jiffies INTEGER,
    softirq_jiffies INTEGER,
    steal_jiffies INTEGER,
    guest_jiffies INTEGER,
    guest_nice_jiffies INTEGER,
    usage_percent REAL,                -- NULL na primeira amostra
    num_cpus INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'unknown'
);

-- Amostras de CPU por processo
CREATE TABLE IF NOT EXISTS process_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp REAL NOT NULL,
    pid INTEGER NOT NULL,
    name TEXT NOT NULL,
    utime_jiffies INTEGER NOT NULL,
    stime_jiffies INTEGER NOT NULL,
    cutime_jiffies INTEGER NOT NULL,
    cstime_jiffies INTEGER NOT NULL,
    starttime_jiffies INTEGER NOT NULL,
    num_threads INTEGER NOT NULL,
    rss_pages INTEGER NOT NULL,
    cpu_percent REAL                   -- NULL na primeira amostra ou PID reutilizado
);

-- Índices para consultas temporais eficientes
CREATE INDEX IF NOT EXISTS idx_memory_timestamp ON memory_samples(timestamp);
CREATE INDEX IF NOT EXISTS idx_cpu_global_timestamp ON cpu_global_samples(timestamp);
CREATE INDEX IF NOT EXISTS idx_process_timestamp ON process_samples(timestamp);
CREATE INDEX IF NOT EXISTS idx_process_pid_timestamp ON process_samples(pid, timestamp);
"""

# SQL para inserções
INSERT_MEMORY = """
INSERT INTO memory_samples (
    timestamp, total_kb, free_kb, available_kb, buffers_kb, cached_kb,
    swap_total_kb, swap_free_kb, ram_used_percent, swap_used_percent
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

INSERT_CPU_GLOBAL = """
INSERT INTO cpu_global_samples (
    timestamp, user_jiffies, nice_jiffies, system_jiffies, idle_jiffies,
    iowait_jiffies, irq_jiffies, softirq_jiffies, steal_jiffies,
    guest_jiffies, guest_nice_jiffies, usage_percent, num_cpus, source
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

INSERT_PROCESS = """
INSERT INTO process_samples (
    timestamp, pid, name, utime_jiffies, stime_jiffies,
    cutime_jiffies, cstime_jiffies, starttime_jiffies,
    num_threads, rss_pages, cpu_percent
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


class StorageError(Exception):
    """Erro de persistência."""


class Storage:
    """Gerenciador de persistência SQLite."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self._db_path = self.config.storage_path
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    def _init_db(self) -> None:
        """Inicializa banco e aplica migrações."""
        # Garante diretório
        self._db_path.parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(
            self._db_path,
            timeout=self.config.connection_timeout,
            isolation_level=None,  # Autocommit mode - usamos transações explícitas
        )
        self._conn.execute("PRAGMA foreign_keys = ON")

        if self.config.wal_mode:
            self._conn.execute("PRAGMA journal_mode = WAL")

        self._apply_migrations()

    def _apply_migrations(self) -> None:
        """Aplica schema e migrações."""
        with self._transaction() as cur:
            # Cria tabela de schema se não existe
            cur.execute("""
                CREATE TABLE IF NOT EXISTS schema_info (
                    version INTEGER PRIMARY KEY,
                    applied_at REAL NOT NULL
                )
            """)

            # Verifica versão atual
            cur.execute("SELECT version FROM schema_info ORDER BY version DESC LIMIT 1")
            row = cur.fetchone()
            current_version = row[0] if row else 0

            if current_version < SCHEMA_VERSION:
                # Aplica schema completo (idempotente com IF NOT EXISTS)
                for stmt in SCHEMA_SQL.strip().split(";"):
                    stmt = stmt.strip()
                    if stmt:
                        cur.execute(stmt)

                columns = {
                    row[1]: row
                    for row in cur.execute("PRAGMA table_info(cpu_global_samples)")
                }
                counter_columns = (
                    "user_jiffies",
                    "nice_jiffies",
                    "system_jiffies",
                    "idle_jiffies",
                    "iowait_jiffies",
                    "irq_jiffies",
                    "softirq_jiffies",
                    "steal_jiffies",
                    "guest_jiffies",
                    "guest_nice_jiffies",
                )
                needs_rebuild = "source" not in columns or any(
                    columns.get(name, (None, None, None, 1))[3]
                    for name in counter_columns
                )
                if needs_rebuild:
                    cur.execute("""
                        CREATE TABLE cpu_global_samples_v2 (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            timestamp REAL NOT NULL,
                            user_jiffies INTEGER, nice_jiffies INTEGER,
                            system_jiffies INTEGER, idle_jiffies INTEGER,
                            iowait_jiffies INTEGER, irq_jiffies INTEGER,
                            softirq_jiffies INTEGER, steal_jiffies INTEGER,
                            guest_jiffies INTEGER, guest_nice_jiffies INTEGER,
                            usage_percent REAL, num_cpus INTEGER NOT NULL,
                            source TEXT NOT NULL DEFAULT 'unknown'
                        )
                    """)
                    source_expr = "source" if "source" in columns else "'unknown'"
                    cur.execute(f"""
                        INSERT INTO cpu_global_samples_v2 (
                            id, timestamp, user_jiffies, nice_jiffies, system_jiffies,
                            idle_jiffies, iowait_jiffies, irq_jiffies, softirq_jiffies,
                            steal_jiffies, guest_jiffies, guest_nice_jiffies,
                            usage_percent, num_cpus, source
                        ) SELECT id, timestamp, user_jiffies, nice_jiffies, system_jiffies,
                            idle_jiffies, iowait_jiffies, irq_jiffies, softirq_jiffies,
                            steal_jiffies, guest_jiffies, guest_nice_jiffies,
                            usage_percent, num_cpus, {source_expr}
                        FROM cpu_global_samples
                    """)
                    cur.execute("DROP TABLE cpu_global_samples")
                    cur.execute(
                        "ALTER TABLE cpu_global_samples_v2 RENAME TO cpu_global_samples"
                    )
                    cur.execute(
                        "CREATE INDEX IF NOT EXISTS idx_cpu_global_timestamp ON cpu_global_samples(timestamp)"
                    )

                # Registra versão
                cur.execute(
                    "INSERT OR REPLACE INTO schema_info (version, applied_at) VALUES (?, ?)",
                    (SCHEMA_VERSION, time.time()),
                )

    @contextmanager
    def _transaction(self) -> Generator[sqlite3.Cursor, None, None]:
        """Context manager para transação com retry."""
        attempts = self.config.db_retry_attempts
        backoff = self.config.db_retry_backoff

        if self._conn is None:
            raise StorageError("Conexão SQLite está fechada.")

        for attempt in range(attempts + 1):
            try:
                cur = self._conn.cursor()
                yield cur
                self._conn.commit()
                return
            except sqlite3.OperationalError as e:
                if "locked" in str(e).lower() and attempt < attempts:
                    time.sleep(backoff * (attempt + 1))
                    continue
                if self._conn is not None:
                    self._conn.rollback()
                raise StorageError(
                    f"Falha na transação após {attempts} tentativas: {e}"
                ) from e
            except Exception:
                if self._conn is not None:
                    self._conn.rollback()
                raise

    def save_memory(self, sample: MemorySample) -> int:
        """Salva amostra de memória. Retorna rowid."""
        with self._transaction() as cur:
            cur.execute(
                INSERT_MEMORY,
                (
                    sample.timestamp,
                    sample.total_kb,
                    sample.free_kb,
                    sample.available_kb,
                    sample.buffers_kb,
                    sample.cached_kb,
                    sample.swap_total_kb,
                    sample.swap_free_kb,
                    sample.ram_used_percent,
                    sample.swap_used_percent,
                ),
            )
            return cur.lastrowid

    def save_cpu_global(self, sample: CPUSample) -> int | None:
        """Salva CPU disponível; ausência explícita não gera linha falsa."""
        if sample.source == CPU_SOURCE_UNAVAILABLE:
            return None
        with self._transaction() as cur:
            cur.execute(
                INSERT_CPU_GLOBAL,
                (
                    sample.timestamp,
                    sample.user,
                    sample.nice,
                    sample.system,
                    sample.idle,
                    sample.iowait,
                    sample.irq,
                    sample.softirq,
                    sample.steal,
                    sample.guest,
                    sample.guest_nice,
                    sample.usage_percent,
                    sample.num_cpus,
                    sample.source,
                ),
            )
            return cur.lastrowid

    def save_processes(self, samples: list[ProcessCPUSample]) -> int:
        """Salva amostras de processos em lote. Retorna count."""
        if not samples:
            return 0

        with self._transaction() as cur:
            data = [
                (
                    s.timestamp,
                    s.pid,
                    s.name,
                    s.utime,
                    s.stime,
                    s.cutime,
                    s.cstime,
                    s.starttime,
                    s.num_threads,
                    s.rss_pages,
                    s.cpu_percent,
                )
                for s in samples
            ]
            cur.executemany(INSERT_PROCESS, data)
            return cur.rowcount

    def save_all(
        self,
        memory: MemorySample,
        cpu_global: CPUSample,
        processes: list[ProcessCPUSample],
    ) -> tuple[int, int | None, int]:
        """Salva tudo em uma transação atômica."""
        with self._transaction() as cur:
            # Memória
            cur.execute(
                INSERT_MEMORY,
                (
                    memory.timestamp,
                    memory.total_kb,
                    memory.free_kb,
                    memory.available_kb,
                    memory.buffers_kb,
                    memory.cached_kb,
                    memory.swap_total_kb,
                    memory.swap_free_kb,
                    memory.ram_used_percent,
                    memory.swap_used_percent,
                ),
            )
            mem_id = cur.lastrowid

            # CPU Global; ausência não vira linha preenchida com zeros
            cpu_id = None
            if cpu_global.source != CPU_SOURCE_UNAVAILABLE:
                cur.execute(
                    INSERT_CPU_GLOBAL,
                    (
                        cpu_global.timestamp,
                        cpu_global.user,
                        cpu_global.nice,
                        cpu_global.system,
                        cpu_global.idle,
                        cpu_global.iowait,
                        cpu_global.irq,
                        cpu_global.softirq,
                        cpu_global.steal,
                        cpu_global.guest,
                        cpu_global.guest_nice,
                        cpu_global.usage_percent,
                        cpu_global.num_cpus,
                        cpu_global.source,
                    ),
                )
                cpu_id = cur.lastrowid

            # Processos
            proc_count = 0
            if processes:
                data = [
                    (
                        p.timestamp,
                        p.pid,
                        p.name,
                        p.utime,
                        p.stime,
                        p.cutime,
                        p.cstime,
                        p.starttime,
                        p.num_threads,
                        p.rss_pages,
                        p.cpu_percent,
                    )
                    for p in processes
                ]
                cur.executemany(INSERT_PROCESS, data)
                proc_count = cur.rowcount

            return mem_id, cpu_id, proc_count

    # Consultas de histórico

    @staticmethod
    def _validate_history_query(hours: float, limit: int) -> None:
        if (
            isinstance(hours, bool)
            or not isinstance(hours, (int, float))
            or not math.isfinite(hours)
            or hours <= 0
        ):
            raise ValueError("hours deve ser um número finito maior que zero")
        if type(limit) is not int or limit < 1:
            raise ValueError("limit deve ser um inteiro maior que zero")

    def get_memory_history(self, hours: float = 24, limit: int = 1000) -> list[dict]:
        """Retorna histórico de memória das últimas N horas."""
        self._validate_history_query(hours, limit)
        since = time.time() - (hours * 3600)
        with self._transaction() as cur:
            cur.execute(
                """
                SELECT * FROM memory_samples 
                WHERE timestamp >= ? 
                ORDER BY timestamp DESC LIMIT ?
            """,
                (since, limit),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def get_cpu_global_history(
        self, hours: float = 24, limit: int = 1000
    ) -> list[dict]:
        """Retorna histórico de CPU global."""
        self._validate_history_query(hours, limit)
        since = time.time() - (hours * 3600)
        with self._transaction() as cur:
            cur.execute(
                """
                SELECT * FROM cpu_global_samples 
                WHERE timestamp >= ? 
                ORDER BY timestamp DESC LIMIT ?
            """,
                (since, limit),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def get_process_history(
        self, pid: int, hours: float = 24, limit: int = 1000
    ) -> list[dict]:
        """Retorna histórico de um processo específico."""
        self._validate_history_query(hours, limit)
        since = time.time() - (hours * 3600)
        with self._transaction() as cur:
            cur.execute(
                """
                SELECT * FROM process_samples 
                WHERE pid = ? AND timestamp >= ? 
                ORDER BY timestamp DESC LIMIT ?
            """,
                (pid, since, limit),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def get_top_processes(self, hours: float = 1, limit: int = 20) -> list[dict]:
        """Retorna processos com maior %CPU médio no período."""
        self._validate_history_query(hours, limit)
        since = time.time() - (hours * 3600)
        with self._transaction() as cur:
            cur.execute(
                """
                SELECT pid, name, AVG(cpu_percent) as avg_cpu, MAX(cpu_percent) as max_cpu,
                       COUNT(*) as samples, MAX(timestamp) as last_seen
                FROM process_samples
                WHERE timestamp >= ? AND cpu_percent IS NOT NULL
                GROUP BY pid, name
                ORDER BY avg_cpu DESC LIMIT ?
            """,
                (since, limit),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def cleanup_old(self, days: int | None = None) -> int:
        """Remove registros mais antigos que N dias. Retorna count removidos."""
        if days is None:
            days = self.config.max_age_days
        if days <= 0:
            return 0

        cutoff = time.time() - (days * 86400)
        with self._transaction() as cur:
            total = 0
            for table in ("memory_samples", "cpu_global_samples", "process_samples"):
                cur.execute(f"DELETE FROM {table} WHERE timestamp < ?", (cutoff,))
                total += cur.rowcount
            return total

    def vacuum(self) -> None:
        """Executa VACUUM para recuperar espaço."""
        with self._transaction() as cur:
            cur.execute("VACUUM")

    def integrity_check(self) -> bool:
        """Executa PRAGMA integrity_check."""
        with self._transaction() as cur:
            cur.execute("PRAGMA integrity_check")
            result = cur.fetchone()
            return result[0] == "ok"

    def close(self) -> None:
        """Fecha conexão."""
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> Storage:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


# Funções de conveniência
_storage_instance: Storage | None = None


def get_storage(config=None) -> Storage:
    """Obtém instância singleton de storage."""
    global _storage_instance
    if _storage_instance is None:
        _storage_instance = Storage(config)
    return _storage_instance


def reset_storage() -> None:
    """Reseta singleton (útil para testes)."""
    global _storage_instance
    if _storage_instance:
        _storage_instance.close()
    _storage_instance = None
