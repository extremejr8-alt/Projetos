"""
Coleta de métricas de CPU via /proc/stat (global) e /proc/<pid>/stat (por processo).
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass, replace
from pathlib import Path

CPU_SOURCE_PROC_STAT = "proc_stat"
CPU_SOURCE_TOP = "top"
CPU_SOURCE_UNAVAILABLE = "unavailable"
CPU_SOURCE_UNKNOWN = "unknown"
CPU_SOURCES = frozenset(
    {
        CPU_SOURCE_PROC_STAT,
        CPU_SOURCE_TOP,
        CPU_SOURCE_UNAVAILABLE,
        CPU_SOURCE_UNKNOWN,
    }
)

from .config import Config, get_config


@dataclass(frozen=True)
class CPUSample:
    """Amostra de CPU global."""

    # Tempos acumulados (jiffies/USER_HZ)
    user: int | None
    nice: int | None
    system: int | None
    idle: int | None
    iowait: int | None
    irq: int | None
    softirq: int | None
    steal: int | None
    guest: int | None
    guest_nice: int | None

    # Percentual calculado (0-100+)
    usage_percent: float | None

    # Timestamp Unix
    timestamp: float

    # Número de CPUs online
    num_cpus: int

    # Origem explicita da medicao
    source: str = CPU_SOURCE_UNKNOWN
    error: str | None = None

    def __post_init__(self) -> None:
        if self.source not in CPU_SOURCES:
            raise ValueError(f"Origem de CPU invalida: {self.source}")


@dataclass(frozen=True)
class ProcessCPUSample:
    """Amostra de CPU por processo."""

    pid: int
    name: str
    # Tempos acumulados (jiffies/USER_HZ)
    utime: int
    stime: int
    cutime: int  # filhos waited-for
    cstime: int  # filhos waited-for
    # Tempo de início (jiffies desde boot)
    starttime: int
    # Número de threads
    num_threads: int
    # Memória RSS (páginas)
    rss_pages: int

    @property
    def rss_bytes(self) -> int:
        """RSS em bytes usando o tamanho de página do sistema."""
        page_size = os.sysconf("SC_PAGE_SIZE")
        if page_size <= 0:
            raise OSError(f"Tamanho de página inválido: {page_size}")
        return self.rss_pages * page_size

    # Percentual calculado (relativo a 1 core = 100%)
    cpu_percent: float | None

    # Timestamp Unix
    timestamp: float


# Estado interno para cálculo de deltas
class _CPUState:
    """Estado para cálculo de CPU global (delta entre amostras)."""

    def __init__(self):
        self.last: CPUSample | None = None

    def update(self, sample: CPUSample) -> CPUSample:
        if sample.source != CPU_SOURCE_PROC_STAT:
            self.reset()
            return sample

        if self.last is None:
            # Primeira amostra: sem delta, usage_percent = None
            self.last = sample
            return CPUSample(
                user=sample.user,
                nice=sample.nice,
                system=sample.system,
                idle=sample.idle,
                iowait=sample.iowait,
                irq=sample.irq,
                softirq=sample.softirq,
                steal=sample.steal,
                guest=sample.guest,
                guest_nice=sample.guest_nice,
                usage_percent=None,
                timestamp=sample.timestamp,
                num_cpus=sample.num_cpus,
                source=sample.source,
                error=sample.error,
            )

        # Calcula deltas
        delta_user = sample.user - self.last.user
        delta_nice = sample.nice - self.last.nice
        delta_system = sample.system - self.last.system
        delta_idle = sample.idle - self.last.idle
        delta_iowait = sample.iowait - self.last.iowait
        delta_irq = sample.irq - self.last.irq
        delta_softirq = sample.softirq - self.last.softirq
        delta_steal = sample.steal - self.last.steal
        delta_guest = sample.guest - self.last.guest
        delta_guest_nice = sample.guest_nice - self.last.guest_nice

        # Valida contadores não-regressivos (exceto wrap - improvável em intervalos curtos)
        deltas = {
            "user": delta_user,
            "nice": delta_nice,
            "system": delta_system,
            "idle": delta_idle,
            "iowait": delta_iowait,
            "irq": delta_irq,
            "softirq": delta_softirq,
            "steal": delta_steal,
            "guest": delta_guest,
            "guest_nice": delta_guest_nice,
        }

        # Se qualquer delta for negativo, contadores podem ter wrappado ou resetado
        # Nesse caso, não calcula percentual (retorna None)
        has_negative = any(v < 0 for v in deltas.values())

        usage_percent = None
        if not has_negative:
            non_idle = (
                delta_user
                + delta_nice
                + delta_system
                + delta_irq
                + delta_softirq
                + delta_steal
                + delta_guest
                + delta_guest_nice
            )
            idle = delta_idle + delta_iowait
            total = non_idle + idle
            if total > 0:
                usage_percent = (non_idle / total) * 100.0

        self.last = sample
        return CPUSample(
            user=sample.user,
            nice=sample.nice,
            system=sample.system,
            idle=sample.idle,
            iowait=sample.iowait,
            irq=sample.irq,
            softirq=sample.softirq,
            steal=sample.steal,
            guest=sample.guest,
            guest_nice=sample.guest_nice,
            usage_percent=usage_percent,
            timestamp=sample.timestamp,
            num_cpus=sample.num_cpus,
            source=sample.source,
            error=sample.error,
        )

    def reset(self) -> None:
        self.last = None


class _ProcessCPUState:
    """Estado para cálculo de CPU por processo (delta entre amostras)."""

    def __init__(self):
        # pid -> (last_sample, last_wall_time)
        self.last: dict[int, tuple[ProcessCPUSample, float]] = {}

    def update(self, sample: ProcessCPUSample) -> ProcessCPUSample:
        pid = sample.pid
        now = sample.timestamp

        if pid not in self.last:
            # Primeira observação deste PID: baseline apenas
            self.last[pid] = (sample, now)
            return ProcessCPUSample(
                pid=sample.pid,
                name=sample.name,
                utime=sample.utime,
                stime=sample.stime,
                cutime=sample.cutime,
                cstime=sample.cstime,
                starttime=sample.starttime,
                num_threads=sample.num_threads,
                rss_pages=sample.rss_pages,
                cpu_percent=None,
                timestamp=sample.timestamp,
            )

        last_sample, last_wall = self.last[pid]

        # Verifica se é o mesmo processo (starttime deve ser igual)
        # Se starttime mudou, PID foi reutilizado -> trata como novo
        if sample.starttime != last_sample.starttime:
            self.last[pid] = (sample, now)
            return ProcessCPUSample(
                pid=sample.pid,
                name=sample.name,
                utime=sample.utime,
                stime=sample.stime,
                cutime=sample.cutime,
                cstime=sample.cstime,
                starttime=sample.starttime,
                num_threads=sample.num_threads,
                rss_pages=sample.rss_pages,
                cpu_percent=None,
                timestamp=sample.timestamp,
            )

        # Calcula deltas
        delta_utime = sample.utime - last_sample.utime
        delta_stime = sample.stime - last_sample.stime
        delta_cutime = sample.cutime - last_sample.cutime
        delta_cstime = sample.cstime - last_sample.cstime

        delta_process_time = delta_utime + delta_stime + delta_cutime + delta_cstime
        delta_wall_time = now - last_wall

        cpu_percent = None
        if delta_wall_time > 0 and delta_process_time >= 0:
            # USER_HZ = ticks por segundo (geralmente 100)
            # %CPU = (delta_process_time / USER_HZ) / delta_wall_time * num_cpus * 100
            # Simplificado: (delta_process_time / delta_wall_time) * (100 / USER_HZ) * num_cpus
            # Mas como stat usa jiffies (USER_HZ), precisamos do clock ticks per second
            clk_tck = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
            cpu_percent = (delta_process_time / clk_tck) / delta_wall_time * 100.0

        self.last[pid] = (sample, now)
        return ProcessCPUSample(
            pid=sample.pid,
            name=sample.name,
            utime=sample.utime,
            stime=sample.stime,
            cutime=sample.cutime,
            cstime=sample.cstime,
            starttime=sample.starttime,
            num_threads=sample.num_threads,
            rss_pages=sample.rss_pages,
            cpu_percent=cpu_percent,
            timestamp=sample.timestamp,
        )

    def remove_stale(self, current_pids: set[int]) -> None:
        """Remove PIDs que não estão mais na lista atual."""
        stale = set(self.last.keys()) - current_pids
        for pid in stale:
            del self.last[pid]

    def reset(self) -> None:
        self.last.clear()


class CPUCollector:
    """Coletor de métricas de CPU (global e por processo)."""

    STAT_PATH = Path("/proc/stat")
    PROC_BASE = Path("/proc")

    def __init__(self, config: Config | None = None):
        self.config = config or get_config()
        self._global_state = _CPUState()
        self._process_state = _ProcessCPUState()
        self._num_cpus = self._get_num_cpus()

    def _get_num_cpus(self) -> int:
        """Obtém número de CPUs online."""
        try:
            return len(os.sched_getaffinity(0))
        except AttributeError:
            # Fallback
            try:
                with open("/proc/cpuinfo", "r") as f:
                    return sum(1 for line in f if line.startswith("processor"))
            except OSError:
                return 1

    def collect_global(self) -> CPUSample:
        """
        Coleta amostra de CPU global.

        Returns:
            CPUSample com usage_percent calculado via delta (None na primeira chamada).
        """
        try:
            raw = self._parse_stat()
        except (FileNotFoundError, PermissionError, OSError) as exc:
            return self._collect_global_from_top(exc)

        sample = CPUSample(
            user=raw["user"],
            nice=raw["nice"],
            system=raw["system"],
            idle=raw["idle"],
            iowait=raw["iowait"],
            irq=raw["irq"],
            softirq=raw["softirq"],
            steal=raw["steal"],
            guest=raw["guest"],
            guest_nice=raw["guest_nice"],
            usage_percent=None,
            timestamp=time.time(),
            num_cpus=self._num_cpus,
            source=CPU_SOURCE_PROC_STAT,
        )
        return self._global_state.update(sample)

    def _unavailable_global(self, reason: str) -> CPUSample:
        self._global_state.reset()
        return CPUSample(
            user=None,
            nice=None,
            system=None,
            idle=None,
            iowait=None,
            irq=None,
            softirq=None,
            steal=None,
            guest=None,
            guest_nice=None,
            usage_percent=None,
            timestamp=time.time(),
            num_cpus=self._num_cpus,
            source=CPU_SOURCE_UNAVAILABLE,
            error=reason,
        )

    def _collect_global_from_top(self, stat_error: OSError | None = None) -> CPUSample:
        prefix = f"/proc/stat indisponivel: {stat_error}; " if stat_error else ""
        try:
            result = subprocess.run(
                ["top", "-b", "-n", "1"],
                capture_output=True,
                text=True,
                check=True,
                timeout=self.config.collection_timeout,
            )
        except FileNotFoundError:
            return self._unavailable_global(prefix + "comando top nao encontrado")
        except subprocess.TimeoutExpired:
            return self._unavailable_global(prefix + "comando top excedeu o timeout")
        except subprocess.CalledProcessError as exc:
            return self._unavailable_global(
                prefix + f"comando top falhou com codigo {exc.returncode}"
            )
        except OSError as exc:
            return self._unavailable_global(prefix + f"falha ao executar top: {exc}")

        output = result.stdout or ""
        if not output.strip():
            return self._unavailable_global(prefix + "top retornou saida vazia")

        match = re.search(
            r"(?P<total>[0-9]+(?:\.[0-9]+)?)%cpu\s+"
            r"(?P<user>[0-9]+(?:\.[0-9]+)?)%user\s+"
            r"(?P<nice>[0-9]+(?:\.[0-9]+)?)%nice\s+"
            r"(?P<system>[0-9]+(?:\.[0-9]+)?)%sys\s+"
            r"(?P<idle>[0-9]+(?:\.[0-9]+)?)%idle\s+"
            r"(?P<iowait>[0-9]+(?:\.[0-9]+)?)%iow\s+"
            r"(?P<irq>[0-9]+(?:\.[0-9]+)?)%irq\s+"
            r"(?P<softirq>[0-9]+(?:\.[0-9]+)?)%sirq\s+"
            r"(?P<host>[0-9]+(?:\.[0-9]+)?)%host",
            output,
            re.IGNORECASE,
        )
        if not match:
            return self._unavailable_global(prefix + "top retornou formato inesperado")

        try:
            values = {key: float(value) for key, value in match.groupdict().items()}
        except (TypeError, ValueError):
            return self._unavailable_global(prefix + "top retornou valores invalidos")

        total = values["total"]
        busy = sum(
            values[key]
            for key in ("user", "nice", "system", "iowait", "irq", "softirq", "host")
        )
        if total <= 0 or busy < 0 or busy > total:
            return self._unavailable_global(
                prefix + "top retornou totais de CPU invalidos"
            )

        return CPUSample(
            user=None,
            nice=None,
            system=None,
            idle=None,
            iowait=None,
            irq=None,
            softirq=None,
            steal=None,
            guest=None,
            guest_nice=None,
            usage_percent=(busy / total) * 100.0,
            timestamp=time.time(),
            num_cpus=self._num_cpus,
            source=CPU_SOURCE_TOP,
        )

    def _parse_stat(self) -> dict[str, int]:
        """Parseia primeira linha de /proc/stat (cpu agregada)."""
        with open(self.STAT_PATH, "r") as f:
            first_line = f.readline()

        # Formato: "cpu  1234 567 890 123456 78 9 10 11 12 13"
        parts = first_line.strip().split()
        if not parts or parts[0] != "cpu" or len(parts) < 8:
            raise ValueError(f"Formato inesperado em /proc/stat: {first_line}")

        # Campos: user, nice, system, idle, iowait, irq, softirq, steal, guest, guest_nice
        # Alguns kernels podem não ter guest/guest_nice
        fields = [
            "user",
            "nice",
            "system",
            "idle",
            "iowait",
            "irq",
            "softirq",
            "steal",
            "guest",
            "guest_nice",
        ]
        result = {}
        for i, field in enumerate(fields):
            idx = i + 1
            if idx < len(parts):
                try:
                    result[field] = int(parts[idx])
                except ValueError as exc:
                    raise ValueError(
                        f"Valor inválido em /proc/stat: {parts[idx]}"
                    ) from exc
            else:
                result[field] = 0

        return result

    def collect_processes(self) -> list[ProcessCPUSample]:
        """
        Coleta amostras de CPU para processos ativos.

        Returns:
            Lista de ProcessCPUSample (top N por %CPU, limitado por config).
        """
        if not self.config.collect_processes:
            return []

        samples = []
        current_pids = set()

        for entry in self.PROC_BASE.iterdir():
            if not entry.is_dir():
                continue
            try:
                pid = int(entry.name)
            except ValueError:
                continue

            sample = self._parse_process_stat(pid, entry)
            if sample:
                samples.append(sample)
                current_pids.add(pid)

        # Todos os processos lidos nesta varredura pertencem ao mesmo snapshot.
        # Um timestamp individual por PID impede o cálculo correto da participação
        # relativa de RSS no ProcessClassifier, que agrupa por timestamp exato.
        if samples:
            snapshot_timestamp = max(sample.timestamp for sample in samples)
            samples = [
                replace(sample, timestamp=snapshot_timestamp) for sample in samples
            ]

        # Remove PIDs stale do estado
        self._process_state.remove_stale(current_pids)

        # Atualiza estado e calcula %CPU
        updated = [self._process_state.update(s) for s in samples]

        # Ordena por %CPU decrescente (None por último) e limita
        updated.sort(key=lambda s: (s.cpu_percent is None, -(s.cpu_percent or 0)))
        return updated[: self.config.max_processes]

    def _parse_process_stat(self, pid: int, proc_dir: Path) -> ProcessCPUSample | None:
        """Parseia /proc/<pid>/stat."""
        stat_path = proc_dir / "stat"
        try:
            with open(stat_path, "r") as f:
                content = f.read()
        except (OSError, FileNotFoundError, PermissionError):
            return None

        # Formato complexo: pid (comm) state ppid ...
        # comm pode conter espaços e parênteses
        # Encontra o último ')' para separar comm
        try:
            last_paren = content.rindex(")")
            first_part = content[: last_paren + 1]
            rest = content[last_paren + 1 :].strip().split()

            # first_part: "1234 (comm)"
            pid_str, comm = first_part.split("(", 1)
            if int(pid_str.strip()) != pid:
                return None
            name = comm.rstrip(")")

            # rest contém os campos numéricos a partir de state
            # Índices baseados em man proc(5) para /proc/[pid]/stat
            # 0=state, 1=ppid, 2=pgrp, 3=session, 4=tty_nr, 5=tpgid, 6=flags,
            # 7=minflt, 8=cminflt, 9=majflt, 10=cmajflt,
            # 11=utime, 12=stime, 13=cutime, 14=cstime,
            # 15=priority, 16=nice, 17=num_threads, 18=itrealvalue,
            # 19=starttime, 20=vsize, 21=rss, ...

            if len(rest) < 22:
                return None

            utime = int(rest[11])
            stime = int(rest[12])
            cutime = int(rest[13])
            cstime = int(rest[14])
            num_threads = int(rest[17])
            starttime = int(rest[19])
            rss_pages = int(rest[21])

        except (ValueError, IndexError):
            return None

        return ProcessCPUSample(
            pid=pid,
            name=name,
            utime=utime,
            stime=stime,
            cutime=cutime,
            cstime=cstime,
            starttime=starttime,
            num_threads=num_threads,
            rss_pages=rss_pages,
            cpu_percent=None,
            timestamp=time.time(),
        )

    def collect_all(self) -> tuple[CPUSample, list[ProcessCPUSample]]:
        """Coleta CPU global e processos em uma chamada."""
        global_sample = self.collect_global()
        process_samples = self.collect_processes()
        return global_sample, process_samples

    def reset_state(self) -> None:
        """Reseta estado interno (útil para testes)."""
        self._global_state.reset()
        self._process_state.reset()


def collect_cpu_global(config: Config | None = None) -> CPUSample:
    """Função de conveniência para coleta global única."""
    collector = CPUCollector(config)
    return collector.collect_global()


def collect_cpu_processes(config: Config | None = None) -> list[ProcessCPUSample]:
    """Função de conveniência para coleta de processos única."""
    collector = CPUCollector(config)
    return collector.collect_processes()
