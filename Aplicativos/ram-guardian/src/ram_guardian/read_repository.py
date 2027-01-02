"""Read-only historical repository for RAM Guardian SQLite data."""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, ClassVar, Self
from urllib.parse import quote

from .config import Config, get_config


class ReadRepositoryError(Exception):
    """Base error for controlled read-only repository failures."""


class DatabaseNotFoundError(ReadRepositoryError):
    """Configured database or its parent directory does not exist."""


class DatabaseInvalidError(ReadRepositoryError):
    """Database cannot be opened as a valid SQLite database."""


class SchemaCompatibilityError(ReadRepositoryError):
    """Database schema is not compatible with the supported read contract."""


@dataclass(frozen=True)
class MemoryRecord:
    id: int
    timestamp: float
    total_kb: int
    free_kb: int
    available_kb: int
    buffers_kb: int
    cached_kb: int
    swap_total_kb: int
    swap_free_kb: int
    ram_used_percent: float
    swap_used_percent: float | None


@dataclass(frozen=True)
class SwapRecord:
    id: int
    timestamp: float
    total_kb: int
    free_kb: int
    used_percent: float | None


@dataclass(frozen=True)
class CPURecord:
    id: int
    timestamp: float
    user_jiffies: int | None
    nice_jiffies: int | None
    system_jiffies: int | None
    idle_jiffies: int | None
    iowait_jiffies: int | None
    irq_jiffies: int | None
    softirq_jiffies: int | None
    steal_jiffies: int | None
    guest_jiffies: int | None
    guest_nice_jiffies: int | None
    usage_percent: float | None
    num_cpus: int
    source: str


@dataclass(frozen=True)
class ProcessRecord:
    id: int
    timestamp: float
    pid: int
    name: str
    utime_jiffies: int
    stime_jiffies: int
    cutime_jiffies: int
    cstime_jiffies: int
    starttime_jiffies: int
    num_threads: int
    rss_pages: int
    cpu_percent: float | None


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    starttime_jiffies: int
    first_seen: float
    last_seen: float


class ReadRepository:
    """Typed, bounded historical queries over SQLite URI mode=ro."""

    DEFAULT_LIMIT = 1000

    REQUIRED_COLUMNS: ClassVar[dict[str, set[str]]] = {
        "memory_samples": {
            "id",
            "timestamp",
            "total_kb",
            "free_kb",
            "available_kb",
            "buffers_kb",
            "cached_kb",
            "swap_total_kb",
            "swap_free_kb",
            "ram_used_percent",
            "swap_used_percent",
        },
        "cpu_global_samples": {
            "id",
            "timestamp",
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
            "usage_percent",
            "num_cpus",
            "source",
        },
        "process_samples": {
            "id",
            "timestamp",
            "pid",
            "name",
            "utime_jiffies",
            "stime_jiffies",
            "cutime_jiffies",
            "cstime_jiffies",
            "starttime_jiffies",
            "num_threads",
            "rss_pages",
            "cpu_percent",
        },
    }

    def __init__(self, config: Config | None = None):
        self.config = config or get_config()
        self.path = Path(self.config.storage_path)
        self._conn: sqlite3.Connection | None = None
        self._open_read_only()

    def _open_read_only(self) -> None:
        if not self.path.exists():
            raise DatabaseNotFoundError(f"Banco SQLite nÃ£o encontrado: {self.path}")
        if not self.path.is_file():
            raise DatabaseInvalidError(f"Caminho SQLite nÃ£o Ã© arquivo: {self.path}")

        uri = f"file:{quote(str(self.path), safe='/')}?mode=ro"
        try:
            self._conn = sqlite3.connect(
                uri,
                uri=True,
                timeout=self.config.connection_timeout,
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA query_only = ON")
            self._validate_schema()
        except ReadRepositoryError:
            self.close()
            raise
        except sqlite3.Error as exc:
            self.close()
            raise DatabaseInvalidError(f"Banco SQLite invÃ¡lido: {self.path}") from exc

    def _validate_schema(self) -> None:
        assert self._conn is not None
        try:
            row = self._conn.execute(
                "SELECT MAX(version) AS version FROM schema_info"
            ).fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table: schema_info" in str(exc).lower():
                raise SchemaCompatibilityError(
                    "Banco sem schema_info compatível com RAM Guardian"
                ) from exc
            raise DatabaseInvalidError(f"Banco SQLite inválido: {self.path}") from exc
        except sqlite3.DatabaseError as exc:
            raise DatabaseInvalidError(f"Banco SQLite inválido: {self.path}") from exc
        except sqlite3.Error as exc:
            raise SchemaCompatibilityError(
                "Banco sem schema_info compatÃ­vel com RAM Guardian"
            ) from exc
        version = None if row is None else row["version"]
        if type(version) is not int or version != 2:
            raise SchemaCompatibilityError(
                f"Schema SQLite incompatível: esperado v2 exato, encontrado {version!r}"
            )

        for table, required in self.REQUIRED_COLUMNS.items():
            try:
                columns = {
                    item[1]
                    for item in self._conn.execute(f"PRAGMA table_info({table})")
                }
            except sqlite3.Error as exc:
                raise SchemaCompatibilityError(
                    f"Tabela SQLite invÃ¡lida ou ausente: {table}"
                ) from exc
            if not required.issubset(columns):
                missing = sorted(required - columns)
                raise SchemaCompatibilityError(
                    f"Tabela {table} incompatÃ­vel; colunas ausentes: {missing}"
                )

    @staticmethod
    def _validate_interval(start: float, end: float, limit: int | None) -> None:
        if not math.isfinite(start) or not math.isfinite(end) or start > end:
            raise ValueError("intervalo temporal invÃ¡lido")
        if limit is not None and limit < 1:
            raise ValueError("limit deve ser >= 1")

    def _query(self, sql: str, params: tuple[Any, ...]) -> list[sqlite3.Row]:
        if self._conn is None:
            raise ReadRepositoryError("RepositÃ³rio fechado")
        try:
            return list(self._conn.execute(sql, params))
        except sqlite3.Error as exc:
            raise ReadRepositoryError(
                "Falha na consulta SQLite somente leitura"
            ) from exc

    @staticmethod
    def _bounded_sql(
        select_sql: str, descending: str, ascending: str, limit: int | None
    ) -> str:
        if limit is None:
            return f"{select_sql} ORDER BY {ascending}"
        return (
            f"SELECT * FROM ({select_sql} ORDER BY {descending} LIMIT ?) AS bounded "
            f"ORDER BY {ascending}"
        )

    def get_memory_samples(
        self, start: float, end: float, limit: int | None = DEFAULT_LIMIT
    ) -> list[MemoryRecord]:
        self._validate_interval(start, end, limit)
        select = """SELECT id, timestamp, total_kb, free_kb, available_kb, buffers_kb, cached_kb, swap_total_kb, swap_free_kb, ram_used_percent, swap_used_percent FROM memory_samples WHERE timestamp >= ? AND timestamp <= ?"""
        sql = self._bounded_sql(
            select, "timestamp DESC, id DESC", "timestamp ASC, id ASC", limit
        )
        params: tuple[Any, ...] = (start, end) + ((limit,) if limit is not None else ())
        return [MemoryRecord(**dict(row)) for row in self._query(sql, params)]

    def get_swap_samples(
        self, start: float, end: float, limit: int | None = DEFAULT_LIMIT
    ) -> list[SwapRecord]:
        self._validate_interval(start, end, limit)
        select = """SELECT id, timestamp, swap_total_kb AS total_kb, swap_free_kb AS free_kb, swap_used_percent AS used_percent FROM memory_samples WHERE timestamp >= ? AND timestamp <= ?"""
        sql = self._bounded_sql(
            select, "timestamp DESC, id DESC", "timestamp ASC, id ASC", limit
        )
        params: tuple[Any, ...] = (start, end) + ((limit,) if limit is not None else ())
        return [SwapRecord(**dict(row)) for row in self._query(sql, params)]

    def get_cpu_samples(
        self, start: float, end: float, limit: int | None = DEFAULT_LIMIT
    ) -> list[CPURecord]:
        self._validate_interval(start, end, limit)
        select = """SELECT id, timestamp, user_jiffies, nice_jiffies, system_jiffies, idle_jiffies, iowait_jiffies, irq_jiffies, softirq_jiffies, steal_jiffies, guest_jiffies, guest_nice_jiffies, usage_percent, num_cpus, source FROM cpu_global_samples WHERE timestamp >= ? AND timestamp <= ?"""
        sql = self._bounded_sql(
            select, "timestamp DESC, id DESC", "timestamp ASC, id ASC", limit
        )
        params: tuple[Any, ...] = (start, end) + ((limit,) if limit is not None else ())
        return [CPURecord(**dict(row)) for row in self._query(sql, params)]

    def get_process_samples(
        self,
        start: float,
        end: float,
        pid: int | None = None,
        limit: int | None = DEFAULT_LIMIT,
    ) -> list[ProcessRecord]:
        self._validate_interval(start, end, limit)
        where = "timestamp >= ? AND timestamp <= ?"
        params: tuple[Any, ...] = (start, end)
        if pid is not None:
            where += " AND pid = ?"
            params += (pid,)
        select = (
            "SELECT id, timestamp, pid, name, utime_jiffies, stime_jiffies, cutime_jiffies, cstime_jiffies, starttime_jiffies, num_threads, rss_pages, cpu_percent FROM process_samples WHERE "
            + where
        )
        sql = self._bounded_sql(
            select, "timestamp DESC, id DESC", "timestamp ASC, id ASC", limit
        )
        if limit is not None:
            params += (limit,)
        return [ProcessRecord(**dict(row)) for row in self._query(sql, params)]

    def get_process_identities(
        self, start: float, end: float, limit: int | None = DEFAULT_LIMIT
    ) -> list[ProcessIdentity]:
        self._validate_interval(start, end, limit)
        select = "SELECT pid, starttime_jiffies, MIN(timestamp) AS first_seen, MAX(timestamp) AS last_seen FROM process_samples WHERE timestamp >= ? AND timestamp <= ? GROUP BY pid, starttime_jiffies"
        if limit is None:
            sql = select + " ORDER BY first_seen ASC, pid ASC, starttime_jiffies ASC"
        else:
            sql = (
                "SELECT * FROM ("
                + select
                + " ORDER BY last_seen DESC, pid DESC, starttime_jiffies DESC LIMIT ?) AS bounded "
                "ORDER BY first_seen ASC, pid ASC, starttime_jiffies ASC"
            )
        params: tuple[Any, ...] = (start, end) + ((limit,) if limit is not None else ())
        return [ProcessIdentity(**dict(row)) for row in self._query(sql, params)]

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
