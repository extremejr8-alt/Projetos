from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from .anomaly_detector import Anomaly, AnomalyDetector
from .config import Config, get_config
from .process_classifier import (
    ProcessClassification,
    ProcessClassifier,
    ProcessObservation,
)
from .read_repository import MemoryRecord, ProcessIdentity, ReadRepository


@dataclass(frozen=True)
class AnalysisResult:
    requested_start: float
    requested_end: float
    observed_start: float | None
    observed_end: float | None
    memory_sample_count: int
    process_sample_count: int
    process_identity_count: int
    history_sufficient: bool
    status: str
    memory_latest: MemoryRecord | None
    process_identities: tuple[ProcessIdentity, ...]
    process_classifications: tuple[ProcessClassification, ...]
    anomalies: tuple[Anomaly, ...]
    evidence: tuple[str, ...]
    limitations: tuple[str, ...]

    @property
    def observed_span_coverage_percent(self) -> float:
        """Percentual da janela solicitada coberto pelo intervalo entre amostras.

        Mede somente o span entre a primeira e a última amostra válida; não
        afirma que existam amostras contínuas dentro desse intervalo.
        """
        requested_duration = self.requested_end - self.requested_start
        if requested_duration <= 0:
            return (
                100.0
                if (
                    self.observed_start is not None
                    and self.observed_end is not None
                    and self.observed_start <= self.requested_start <= self.observed_end
                )
                else 0.0
            )
        if self.observed_start is None or self.observed_end is None:
            return 0.0
        observed_duration = max(
            0.0,
            min(self.observed_end, self.requested_end)
            - max(self.observed_start, self.requested_start),
        )
        return min(100.0, observed_duration / requested_duration * 100.0)


class AnalysisService:
    """Orchestrates historical reads and pure analysis components."""

    def __init__(self, config: Config | None = None, repository_factory=ReadRepository):
        self.config = config or get_config()
        self.repository_factory = repository_factory
        self.classifier = ProcessClassifier(self.config)
        self.detector = AnomalyDetector(self.config)

    def analyze(
        self, start: float, end: float, limit: int = ReadRepository.DEFAULT_LIMIT
    ) -> AnalysisResult:
        self._validate_window(start, end, limit)
        with self.repository_factory(self.config) as repository:
            memory_rows = repository.get_memory_samples(start, end, limit)
            process_rows = repository.get_process_samples(start, end, limit=limit)
            identities = repository.get_process_identities(start, end, limit=limit)

        process_observations, invalid_processes, duplicate_processes = (
            self._process_observations(process_rows)
        )
        classifications = tuple(self.classifier.classify(process_observations))
        anomaly_result = self.detector.detect(memory_rows, classifications)
        memory_latest = self._latest_memory(memory_rows)

        limitations = list(anomaly_result.limitations)
        if invalid_processes:
            limitations.append(
                f"{invalid_processes} amostra(s) de processo inválida(s) ignorada(s)"
            )
        if duplicate_processes:
            limitations.append(
                f"{duplicate_processes} amostra(s) de processo duplicada(s) consolidada(s)"
            )
        for item in classifications:
            limitations.extend(
                f"processo {item.identity}: {limitation}"
                for limitation in item.limitations
            )

        sufficient = anomaly_result.sample_count >= self.detector.config.min_samples
        if anomaly_result.sample_count == 0:
            status = "insufficient_data"
        elif anomaly_result.anomalies:
            status = "anomalies_detected"
        elif not sufficient:
            status = "insufficient_history"
        else:
            status = "no_anomalies_detected"

        return AnalysisResult(
            requested_start=float(start),
            requested_end=float(end),
            observed_start=anomaly_result.window_start,
            observed_end=anomaly_result.window_end,
            memory_sample_count=anomaly_result.sample_count,
            process_sample_count=len(process_observations),
            process_identity_count=len(identities),
            history_sufficient=sufficient,
            status=status,
            memory_latest=memory_latest,
            process_identities=tuple(identities),
            process_classifications=classifications,
            anomalies=anomaly_result.anomalies,
            evidence=anomaly_result.evidence,
            limitations=tuple(dict.fromkeys(limitations)),
        )

    @staticmethod
    def _validate_window(start: float, end: float, limit: int) -> None:
        if not math.isfinite(start) or not math.isfinite(end) or start > end:
            raise ValueError("intervalo temporal inválido")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit deve ser >= 1")

    @staticmethod
    def _process_observations(
        rows: Iterable[Any],
    ) -> tuple[list[ProcessObservation], int, int]:
        valid: dict[tuple[int, int, float], ProcessObservation] = {}
        invalid = 0
        duplicates = 0
        for row in rows:
            try:
                timestamp = float(row.timestamp)
                pid = int(row.pid)
                starttime = int(row.starttime_jiffies)
                rss_pages = None if row.rss_pages is None else int(row.rss_pages)
                if (
                    not math.isfinite(timestamp)
                    or pid < 0
                    or starttime < 0
                    or (rss_pages is not None and rss_pages < 0)
                ):
                    raise ValueError
                observation = ProcessObservation(
                    id=int(row.id),
                    timestamp=timestamp,
                    pid=pid,
                    name=str(row.name),
                    starttime_jiffies=starttime,
                    rss_pages=rss_pages,
                )
            except (AttributeError, TypeError, ValueError, OverflowError):
                invalid += 1
                continue
            key = (
                observation.pid,
                observation.starttime_jiffies,
                observation.timestamp,
            )
            previous = valid.get(key)
            if previous is not None:
                duplicates += 1
                if observation.id > previous.id:
                    valid[key] = observation
            else:
                valid[key] = observation
        return (
            sorted(valid.values(), key=lambda item: (item.timestamp, item.id)),
            invalid,
            duplicates,
        )

    @staticmethod
    def _latest_memory(rows: Iterable[MemoryRecord]) -> MemoryRecord | None:
        latest: MemoryRecord | None = None
        for row in rows:
            try:
                timestamp = float(row.timestamp)
                if (
                    not math.isfinite(timestamp)
                    or row.total_kb <= 0
                    or row.available_kb < 0
                    or row.available_kb > row.total_kb
                ):
                    continue
                if (
                    row.swap_total_kb < 0
                    or row.swap_free_kb < 0
                    or row.swap_free_kb > row.swap_total_kb
                ):
                    continue
            except (AttributeError, TypeError, ValueError, OverflowError):
                continue
            if latest is None or (row.timestamp, row.id) > (
                latest.timestamp,
                latest.id,
            ):
                latest = row
        return latest
