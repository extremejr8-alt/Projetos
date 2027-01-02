"""Detecção determinística de anomalias de RAM, Swap e processos.

O módulo não abre SQLite, não altera estado e não executa gerenciamento ativo.
Recebe amostras fornecidas pelos coletores ou por ReadRepository.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

ANOMALY_HIGH_MEMORY_USAGE = "high_memory_usage"
ANOMALY_MEMORY_PRESSURE = "memory_pressure"
ANOMALY_GROWING_MEMORY_USAGE = "growing_memory_usage"
ANOMALY_HIGH_SWAP_USAGE = "high_swap_usage"
ANOMALY_GROWING_SWAP_USAGE = "growing_swap_usage"
ANOMALY_PROGRESSIVE_MEMORY_DEGRADATION = "progressive_memory_degradation"
ANOMALY_PROCESS_MEMORY_BEHAVIOR = "process_memory_behavior"


@dataclass(frozen=True)
class AnomalyConfig:
    min_samples: int = 3
    high_ram_used_percent: float = 90.0
    high_ram_available_percent: float = 10.0
    pressure_available_percent: float = 8.0
    pressure_ram_used_percent: float = 90.0
    pressure_swap_used_percent: float = 50.0
    growth_absolute_kb: int = 262144
    growth_percent: float = 15.0
    growth_persistence_ratio: float = 0.75
    growth_current_used_percent: float = 80.0
    high_swap_used_percent: float = 70.0
    high_swap_absolute_kb: int = 262144
    swap_growth_absolute_kb: int = 131072
    swap_growth_percent: float = 20.0
    swap_growth_persistence_ratio: float = 0.75
    swap_growth_current_used_percent: float = 25.0
    degradation_available_drop_kb: int = 131072
    degradation_available_drop_percent: float = 20.0
    degradation_persistence_ratio: float = 0.75
    degradation_current_available_percent: float = 20.0
    process_rss_share_percent: float = 5.0
    process_min_rss_kb: int = 65536

    def __post_init__(self) -> None:
        if self.min_samples < 2:
            raise ValueError("min_samples deve ser >= 2")
        bounded = (
            "high_ram_used_percent",
            "high_ram_available_percent",
            "pressure_available_percent",
            "pressure_ram_used_percent",
            "pressure_swap_used_percent",
            "growth_current_used_percent",
            "high_swap_used_percent",
            "swap_growth_current_used_percent",
            "degradation_current_available_percent",
            "process_rss_share_percent",
        )
        for name in bounded:
            value = getattr(self, name)
            if not 0 <= value <= 100 or (
                name
                not in {
                    "high_ram_available_percent",
                    "pressure_available_percent",
                    "pressure_swap_used_percent",
                    "degradation_current_available_percent",
                }
                and value == 0
            ):
                raise ValueError(f"{name} deve estar entre 0 e 100")
        for name in (
            "growth_persistence_ratio",
            "swap_growth_persistence_ratio",
            "degradation_persistence_ratio",
        ):
            value = getattr(self, name)
            if not 0 < value <= 1:
                raise ValueError(f"{name} deve estar entre 0 e 1")
        for name in (
            "growth_absolute_kb",
            "high_swap_absolute_kb",
            "swap_growth_absolute_kb",
            "degradation_available_drop_kb",
            "process_min_rss_kb",
        ):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} deve ser > 0")
        for name in (
            "growth_percent",
            "swap_growth_percent",
            "degradation_available_drop_percent",
        ):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} deve ser > 0")

    @classmethod
    def from_config(cls, config: Any) -> AnomalyConfig:
        values = config.anomaly_detection
        return cls(**{field: values[field] for field in cls.__dataclass_fields__})


@dataclass(frozen=True)
class MemoryObservation:
    id: int
    timestamp: float
    total_kb: int
    available_kb: int
    swap_total_kb: int
    swap_free_kb: int


@dataclass(frozen=True)
class Anomaly:
    kind: str
    evidence: tuple[str, ...]
    sample_count: int
    window_start: float | None
    window_end: float | None


@dataclass(frozen=True)
class AnomalyDetectionResult:
    anomalies: tuple[Anomaly, ...]
    sample_count: int
    window_start: float | None
    window_end: float | None
    evidence: tuple[str, ...]
    limitations: tuple[str, ...]


class AnomalyDetector:
    """Detects memory anomalies without database or side effects."""

    def __init__(self, config: AnomalyConfig | Any | None = None):
        if config is None:
            self.config = AnomalyConfig()
        elif isinstance(config, AnomalyConfig):
            self.config = config
        else:
            self.config = AnomalyConfig.from_config(config)

    def detect(
        self,
        observations: Iterable[MemoryObservation | Any],
        process_classifications: Iterable[Any] = (),
    ) -> AnomalyDetectionResult:
        valid, invalid_count = self._normalize_memory(observations or ())
        valid.sort(key=lambda item: (item.timestamp, item.id))
        limitations: list[str] = []
        if invalid_count:
            limitations.append(f"{invalid_count} amostra(s) inválida(s) ignorada(s)")
        if not valid:
            limitations.append("nenhuma amostra de memória válida")
            return AnomalyDetectionResult((), 0, None, None, (), tuple(limitations))

        anomalies: list[Anomaly] = []
        latest = valid[-1]
        latest_used = latest.total_kb - latest.available_kb
        latest_available_pct = latest.available_kb / latest.total_kb * 100.0
        latest_used_pct = latest_used / latest.total_kb * 100.0
        latest_swap_used = latest.swap_total_kb - latest.swap_free_kb
        latest_swap_pct = (
            (latest_swap_used / latest.swap_total_kb * 100.0)
            if latest.swap_total_kb > 0
            else None
        )

        if (
            latest_used_pct >= self.config.high_ram_used_percent
            and latest_available_pct <= self.config.high_ram_available_percent
        ):
            anomalies.append(
                self._anomaly(
                    ANOMALY_HIGH_MEMORY_USAGE,
                    valid,
                    f"RAM usada: {latest_used_pct:.1f}%",
                    f"RAM disponível: {latest_available_pct:.1f}%",
                )
            )
        if latest_available_pct <= self.config.pressure_available_percent and (
            latest_used_pct >= self.config.pressure_ram_used_percent
            or (
                latest_swap_pct is not None
                and latest_swap_pct >= self.config.pressure_swap_used_percent
            )
        ):
            anomalies.append(
                self._anomaly(
                    ANOMALY_MEMORY_PRESSURE,
                    valid,
                    f"RAM disponível: {latest_available_pct:.1f}%",
                    f"RAM usada: {latest_used_pct:.1f}%",
                )
            )
        if (
            latest_swap_pct is not None
            and latest_swap_pct >= self.config.high_swap_used_percent
            and latest_swap_used >= self.config.high_swap_absolute_kb
        ):
            anomalies.append(
                self._anomaly(
                    ANOMALY_HIGH_SWAP_USAGE,
                    valid,
                    f"Swap usada: {latest_swap_pct:.1f}%",
                    f"Swap usada: {latest_swap_used:,} kB",
                )
            )
        elif latest.swap_total_kb == 0:
            limitations.append("Swap não configurada; anomalias de Swap não avaliadas")

        if len(valid) >= self.config.min_samples:
            used = [item.total_kb - item.available_kb for item in valid]
            self._append_growth(anomalies, valid, used, latest_used_pct)
            self._append_swap_growth(anomalies, valid, latest_swap_pct)
            self._append_degradation(anomalies, valid, latest_available_pct)
        else:
            limitations.append(
                f"histórico insuficiente: mínimo de {self.config.min_samples} amostras"
            )

        self._append_process_anomalies(
            anomalies, process_classifications or (), latest.total_kb, valid
        )
        return AnomalyDetectionResult(
            tuple(anomalies),
            len(valid),
            valid[0].timestamp,
            latest.timestamp,
            tuple(evidence for anomaly in anomalies for evidence in anomaly.evidence),
            tuple(limitations),
        )

    def _append_growth(self, anomalies, rows, values, current_used_pct):
        variation, percentage, persistence = self._trend(values)
        if (
            variation >= self.config.growth_absolute_kb
            and percentage >= self.config.growth_percent
            and persistence >= self.config.growth_persistence_ratio
            and current_used_pct >= self.config.growth_current_used_percent
        ):
            anomalies.append(
                self._anomaly(
                    ANOMALY_GROWING_MEMORY_USAGE,
                    rows,
                    f"RAM usada aumentou {variation:,} kB ({percentage:.1f}%)",
                    f"persistência de crescimento: {persistence:.1%}",
                )
            )

    def _append_swap_growth(self, anomalies, rows, latest_swap_pct):
        values = [
            item.swap_total_kb - item.swap_free_kb
            for item in rows
            if item.swap_total_kb > 0
        ]
        if len(values) != len(rows) or latest_swap_pct is None:
            return
        variation, percentage, persistence = self._trend(values)
        if (
            variation >= self.config.swap_growth_absolute_kb
            and percentage >= self.config.swap_growth_percent
            and persistence >= self.config.swap_growth_persistence_ratio
            and latest_swap_pct >= self.config.swap_growth_current_used_percent
        ):
            anomalies.append(
                self._anomaly(
                    ANOMALY_GROWING_SWAP_USAGE,
                    rows,
                    f"Swap usada aumentou {variation:,} kB ({percentage:.1f}%)",
                    f"persistência de crescimento: {persistence:.1%}",
                )
            )

    def _append_degradation(self, anomalies, rows, latest_available_pct):
        values = [item.available_kb for item in rows]
        drop = values[0] - values[-1]
        percentage = drop / values[0] * 100.0 if values[0] > 0 else 0.0
        persistence = sum(new < old for old, new in zip(values, values[1:])) / (
            len(values) - 1
        )
        if (
            drop >= self.config.degradation_available_drop_kb
            and percentage >= self.config.degradation_available_drop_percent
            and persistence >= self.config.degradation_persistence_ratio
            and latest_available_pct
            <= self.config.degradation_current_available_percent
        ):
            anomalies.append(
                self._anomaly(
                    ANOMALY_PROGRESSIVE_MEMORY_DEGRADATION,
                    rows,
                    f"RAM disponível caiu {drop:,} kB ({percentage:.1f}%)",
                    f"persistência de queda: {persistence:.1%}",
                )
            )

    def _append_process_anomalies(self, anomalies, classifications, total_kb, rows):
        for item in classifications:
            metrics = getattr(item, "metrics", None)
            current = getattr(metrics, "current_rss_kb", None)
            category = getattr(item, "category", None)
            categories = getattr(item, "categories", ()) or ()
            if (
                (
                    category != "growing_memory_usage"
                    and "growing_memory_usage" not in categories
                )
                or current is None
                or current < self.config.process_min_rss_kb
            ):
                continue
            share = current / total_kb * 100.0
            if share >= self.config.process_rss_share_percent:
                identity = getattr(item, "identity", "unknown")
                anomalies.append(
                    self._anomaly(
                        ANOMALY_PROCESS_MEMORY_BEHAVIOR,
                        rows,
                        f"processo {identity} em crescimento persistente",
                        f"RSS atual: {current:.0f} kB ({share:.1f}% da RAM total)",
                    )
                )

    @staticmethod
    def _trend(values):
        variation = values[-1] - values[0]
        baseline = values[0]
        percentage = (
            variation / baseline * 100.0
            if baseline > 0
            else math.inf if variation > 0 else 0.0
        )
        persistence = sum(new > old for old, new in zip(values, values[1:])) / (
            len(values) - 1
        )
        return variation, percentage, persistence

    @staticmethod
    def _anomaly(kind, rows, *evidence):
        return Anomaly(
            kind, tuple(evidence), len(rows), rows[0].timestamp, rows[-1].timestamp
        )

    @staticmethod
    def _normalize_memory(observations):
        valid = []
        invalid = 0
        for index, item in enumerate(observations, 1):
            try:
                row = MemoryObservation(
                    int(getattr(item, "id", index)),
                    float(item.timestamp),
                    int(item.total_kb),
                    int(item.available_kb),
                    int(item.swap_total_kb),
                    int(item.swap_free_kb),
                )
                if (
                    not math.isfinite(row.timestamp)
                    or row.total_kb <= 0
                    or row.available_kb < 0
                    or row.available_kb > row.total_kb
                    or row.swap_total_kb < 0
                    or row.swap_free_kb < 0
                    or row.swap_free_kb > row.swap_total_kb
                ):
                    raise ValueError
            except (AttributeError, TypeError, ValueError, OverflowError):
                invalid += 1
                continue
            valid.append(row)
        return valid, invalid
