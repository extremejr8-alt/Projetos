"""SQLite-independent process RSS classification."""

from __future__ import annotations

from collections import defaultdict
from itertools import pairwise
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

CLASS_HIGH_MEMORY_USAGE = "high_memory_usage"
CLASS_SIGNIFICANT_MEMORY_SHARE = "significant_memory_share"
CLASS_GROWING_MEMORY_USAGE = "growing_memory_usage"
CLASS_STABLE_MEMORY_USAGE = "stable_memory_usage"
CLASS_INSUFFICIENT_DATA = "insufficient_data"
CLASS_UNCLASSIFIED = "unclassified"


@dataclass(frozen=True)
class ClassificationConfig:
    high_memory_kb: int = 262144
    significant_share_percent: float = 20.0
    growth_absolute_kb: int = 65536
    growth_percent: float = 25.0
    stable_variation_percent: float = 10.0
    min_samples: int = 3
    persistence_ratio: float = 0.75
    page_size_bytes: int = 4096

    def __post_init__(self) -> None:
        if self.high_memory_kb <= 0 or self.growth_absolute_kb <= 0:
            raise ValueError("limites absolutos devem ser > 0")
        if not 0 < self.significant_share_percent <= 100:
            raise ValueError("significant_share_percent deve estar entre 0 e 100")
        if self.growth_percent <= 0 or self.stable_variation_percent < 0:
            raise ValueError("limites percentuais inválidos")
        if self.min_samples < 2:
            raise ValueError("min_samples deve ser >= 2")
        if not 0 < self.persistence_ratio <= 1:
            raise ValueError("persistence_ratio deve estar entre 0 e 1")
        if self.page_size_bytes <= 0:
            raise ValueError("page_size_bytes deve ser > 0")

    @classmethod
    def from_config(cls, config: Any) -> ClassificationConfig:
        return cls(
            high_memory_kb=config.classification_high_memory_kb,
            significant_share_percent=config.classification_significant_share_percent,
            growth_absolute_kb=config.classification_growth_absolute_kb,
            growth_percent=config.classification_growth_percent,
            stable_variation_percent=config.classification_stable_variation_percent,
            min_samples=config.classification_min_samples,
            persistence_ratio=config.classification_persistence_ratio,
            page_size_bytes=config.classification_page_size_bytes,
        )


@dataclass(frozen=True, order=True)
class ProcessIdentityKey:
    pid: int
    starttime_jiffies: int


@dataclass(frozen=True)
class ProcessObservation:
    id: int
    timestamp: float
    pid: int
    name: str
    starttime_jiffies: int
    rss_pages: int | None


@dataclass(frozen=True)
class ProcessMemoryMetrics:
    current_rss_kb: float | None
    current_rss_bytes: int | None
    minimum_rss_kb: float | None
    maximum_rss_kb: float | None
    absolute_variation_kb: float | None
    percentage_variation: float | None
    relative_share_percent: float | None
    sample_count: int
    valid_rss_samples: int
    window_start: float | None
    window_end: float | None
    window_duration_seconds: float
    persistence_ratio: float | None


@dataclass(frozen=True)
class ProcessClassification:
    identity: ProcessIdentityKey
    observed_name: str
    category: str
    categories: tuple[str, ...]
    metrics: ProcessMemoryMetrics
    evidence: tuple[str, ...]
    limitations: tuple[str, ...]


class ProcessClassifier:
    """Classifies observed RSS behavior without opening SQLite."""

    def __init__(self, config: ClassificationConfig | Any | None = None):
        if config is None:
            self.config = ClassificationConfig()
        elif isinstance(config, ClassificationConfig):
            self.config = config
        else:
            self.config = ClassificationConfig.from_config(config)

    def classify(
        self, observations: Iterable[ProcessObservation | Any]
    ) -> list[ProcessClassification]:
        normalized = [self._normalize(item) for item in observations]
        groups: dict[ProcessIdentityKey, list[ProcessObservation]] = defaultdict(list)
        for item in normalized:
            groups[ProcessIdentityKey(item.pid, item.starttime_jiffies)].append(item)
        shares = self._shares_by_observation(normalized)
        result = [
            self._classify_group(
                key, sorted(items, key=lambda x: (x.timestamp, x.id)), shares
            )
            for key, items in groups.items()
        ]
        return sorted(
            result,
            key=lambda item: (item.identity.pid, item.identity.starttime_jiffies),
        )

    @staticmethod
    def _normalize(item: ProcessObservation | Any) -> ProcessObservation:
        if isinstance(item, ProcessObservation):
            return item
        return ProcessObservation(
            id=int(item.id),
            timestamp=float(item.timestamp),
            pid=int(item.pid),
            name=str(item.name),
            starttime_jiffies=int(item.starttime_jiffies),
            rss_pages=(
                None
                if getattr(item, "rss_pages", None) is None
                else int(item.rss_pages)
            ),
        )

    def _shares_by_observation(
        self, observations: list[ProcessObservation]
    ) -> dict[int, float]:
        totals: dict[float, int] = defaultdict(int)
        for item in observations:
            if item.rss_pages is not None and item.rss_pages >= 0:
                totals[item.timestamp] += item.rss_pages
        return {
            item.id: (item.rss_pages / totals[item.timestamp] * 100.0)
            for item in observations
            if item.rss_pages is not None
            and item.rss_pages >= 0
            and totals[item.timestamp] > 0
        }

    def _classify_group(
        self,
        key: ProcessIdentityKey,
        items: list[ProcessObservation],
        shares: dict[int, float],
    ) -> ProcessClassification:
        valid = [
            (item, item.rss_pages * self.config.page_size_bytes / 1024.0)
            for item in items
            if item.rss_pages is not None and item.rss_pages >= 0
        ]
        values = [rss for _, rss in valid]
        current = values[-1] if valid else None
        minimum = min(values) if values else None
        maximum = max(values) if values else None
        variation = maximum - minimum if values else None
        percentage = (variation / minimum * 100.0) if values and minimum > 0 else None
        current_share = shares.get(valid[-1][0].id) if valid else None
        duration = max(0.0, items[-1].timestamp - items[0].timestamp) if items else 0.0
        persistence = self._persistence(valid)
        metrics = ProcessMemoryMetrics(
            current_rss_kb=current,
            current_rss_bytes=None if current is None else round(current * 1024),
            minimum_rss_kb=minimum,
            maximum_rss_kb=maximum,
            absolute_variation_kb=variation,
            percentage_variation=percentage,
            relative_share_percent=current_share,
            sample_count=len(items),
            valid_rss_samples=len(valid),
            window_start=items[0].timestamp if items else None,
            window_end=items[-1].timestamp if items else None,
            window_duration_seconds=duration,
            persistence_ratio=persistence,
        )
        limitations: list[str] = []
        if len(valid) < len(items):
            limitations.append("RSS ausente ou inacessível não foi tratado como zero")
        if len(valid) < self.config.min_samples or current is None:
            limitations.append(
                f"dados insuficientes: mínimo de {self.config.min_samples} amostras RSS válidas"
            )
            return self._result(
                key,
                items,
                CLASS_INSUFFICIENT_DATA,
                metrics,
                ("não há evidência suficiente para classificar",),
                limitations,
            )
        matching: list[str] = []
        if current >= self.config.high_memory_kb:
            matching.append(CLASS_HIGH_MEMORY_USAGE)
        if (
            current_share is not None
            and current_share >= self.config.significant_share_percent
        ):
            matching.append(CLASS_SIGNIFICANT_MEMORY_SHARE)
        growing = (
            variation is not None
            and percentage is not None
            and variation >= self.config.growth_absolute_kb
            and percentage >= self.config.growth_percent
            and persistence is not None
            and persistence >= self.config.persistence_ratio
        )
        if growing:
            matching.append(CLASS_GROWING_MEMORY_USAGE)
        if (
            percentage is not None
            and percentage <= self.config.stable_variation_percent
        ):
            matching.append(CLASS_STABLE_MEMORY_USAGE)
        if CLASS_HIGH_MEMORY_USAGE in matching:
            category = CLASS_HIGH_MEMORY_USAGE
        elif CLASS_GROWING_MEMORY_USAGE in matching:
            category = CLASS_GROWING_MEMORY_USAGE
        elif CLASS_STABLE_MEMORY_USAGE in matching:
            category = CLASS_STABLE_MEMORY_USAGE
        elif CLASS_SIGNIFICANT_MEMORY_SHARE in matching:
            category = CLASS_SIGNIFICANT_MEMORY_SHARE
        else:
            category = CLASS_UNCLASSIFIED
        evidence = (
            f"RSS atual: {current:.1f} kB",
            f"variação absoluta: {variation:.1f} kB",
            (
                f"variação percentual: {percentage:.1f}%"
                if percentage is not None
                else "variação percentual indefinida"
            ),
            (
                f"participação no snapshot atual: {current_share:.1f}%"
                if current_share is not None
                else "participação indisponível"
            ),
        )
        return self._result(
            key, items, category, metrics, evidence, limitations, tuple(matching)
        )

    @staticmethod
    def _persistence(valid: list[tuple[ProcessObservation, float]]) -> float | None:
        if len(valid) < 2:
            return None
        positive = sum(new > old for (_, old), (_, new) in pairwise(valid))
        return positive / (len(valid) - 1)

    @staticmethod
    def _result(key, items, category, metrics, evidence, limitations, categories=None):
        return ProcessClassification(
            key,
            items[-1].name if items else "",
            category,
            tuple(categories or (category,)),
            metrics,
            tuple(evidence),
            tuple(limitations),
        )
