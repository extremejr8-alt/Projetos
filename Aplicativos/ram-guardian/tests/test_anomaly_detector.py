from __future__ import annotations

from types import SimpleNamespace

import pytest

from ram_guardian.anomaly_detector import (
    ANOMALY_GROWING_MEMORY_USAGE,
    ANOMALY_GROWING_SWAP_USAGE,
    ANOMALY_HIGH_MEMORY_USAGE,
    ANOMALY_HIGH_SWAP_USAGE,
    ANOMALY_MEMORY_PRESSURE,
    ANOMALY_PROCESS_MEMORY_BEHAVIOR,
    ANOMALY_PROGRESSIVE_MEMORY_DEGRADATION,
    AnomalyConfig,
    AnomalyDetector,
    MemoryObservation,
)


def row(i, timestamp, total=1_000_000, available=500_000, swap_total=0, swap_free=0):
    return MemoryObservation(
        i, float(timestamp), total, available, swap_total, swap_free
    )


def kinds(result):
    return {item.kind for item in result.anomalies}


def test_high_ram_and_pressure_use_total_memory_context():
    result = AnomalyDetector().detect([row(1, 1, available=50_000)])
    assert ANOMALY_HIGH_MEMORY_USAGE in kinds(result)
    assert ANOMALY_MEMORY_PRESSURE in kinds(result)


def test_normal_memory_has_no_false_positive():
    result = AnomalyDetector().detect([row(1, 1, available=400_000)])
    assert result.anomalies == ()
    assert result.limitations


def test_empty_history_is_safe_and_explicit():
    result = AnomalyDetector().detect([])
    assert result.anomalies == ()
    assert result.sample_count == 0
    assert result.window_start is None
    assert any("nenhuma amostra" in item for item in result.limitations)


def test_config_object_supplies_detector_thresholds(tmp_path):
    from ram_guardian.config import Config

    path = tmp_path / "guardian.yaml"
    path.write_text("read_only: true\nanomaly_detection:\n  min_samples: 4\n")
    config = Config(path)
    assert AnomalyDetector(config).config.min_samples == 4


def test_invalid_yaml_anomaly_config_is_rejected(tmp_path):
    from ram_guardian.config import Config, ConfigError

    path = tmp_path / "guardian.yaml"
    path.write_text("read_only: true\nanomaly_detection:\n  min_samples: 1\n")
    with pytest.raises(ConfigError, match="min_samples"):
        Config(path)


def test_same_percentages_work_across_memory_capacities():
    small = AnomalyDetector().detect([row(1, 1, total=1_000_000, available=50_000)])
    large = AnomalyDetector().detect([row(1, 1, total=10_000_000, available=500_000)])
    assert kinds(small) == kinds(large)


def test_small_swap_is_not_high_by_absolute_threshold():
    result = AnomalyDetector().detect([row(1, 1, swap_total=100_000, swap_free=20_000)])
    assert ANOMALY_HIGH_SWAP_USAGE not in kinds(result)


@pytest.mark.parametrize(
    "field,value",
    [
        ("min_samples", 1),
        ("growth_absolute_kb", 0),
        ("growth_persistence_ratio", 0.0),
        ("high_ram_used_percent", 101.0),
    ],
)
def test_invalid_anomaly_config_is_rejected(field, value):
    values = AnomalyConfig().__dict__
    values[field] = value
    with pytest.raises(ValueError):
        AnomalyConfig(**values)


def test_process_growth_can_be_reported_from_categories():
    metrics = SimpleNamespace(current_rss_kb=100_000)
    process = SimpleNamespace(
        category="high_memory_usage",
        categories=("high_memory_usage", "growing_memory_usage"),
        identity="pid=42/start=7",
        metrics=metrics,
    )
    result = AnomalyDetector().detect([row(1, 1), row(2, 2), row(3, 3)], [process])
    assert ANOMALY_PROCESS_MEMORY_BEHAVIOR in kinds(result)


def test_none_inputs_are_safe():
    result = AnomalyDetector().detect(None, None)
    assert result.anomalies == ()
    assert result.sample_count == 0


def test_persistent_ram_growth_and_progressive_degradation():
    rows = [
        row(1, 1, available=800_000),
        row(2, 2, available=600_000),
        row(3, 3, available=300_000),
        row(4, 4, available=150_000),
    ]
    result = AnomalyDetector().detect(rows)
    assert ANOMALY_GROWING_MEMORY_USAGE in kinds(result)
    assert ANOMALY_PROGRESSIVE_MEMORY_DEGRADATION in kinds(result)


def test_isolated_ram_peak_is_not_growth_anomaly():
    rows = [
        row(1, 1, available=800_000),
        row(2, 2, available=200_000),
        row(3, 3, available=800_000),
    ]
    result = AnomalyDetector().detect(rows)
    assert ANOMALY_GROWING_MEMORY_USAGE not in kinds(result)
    assert ANOMALY_PROGRESSIVE_MEMORY_DEGRADATION not in kinds(result)


def test_high_swap_requires_percent_and_absolute_context():
    result = AnomalyDetector().detect(
        [row(1, 1, swap_total=1_000_000, swap_free=200_000)]
    )
    assert ANOMALY_HIGH_SWAP_USAGE in kinds(result)


def test_swap_growth_requires_history_and_persistence():
    rows = [
        row(1, 1, swap_total=1_000_000, swap_free=900_000),
        row(2, 2, swap_total=1_000_000, swap_free=800_000),
        row(3, 3, swap_total=1_000_000, swap_free=600_000),
        row(4, 4, swap_total=1_000_000, swap_free=400_000),
    ]
    result = AnomalyDetector().detect(rows)
    assert ANOMALY_GROWING_SWAP_USAGE in kinds(result)


def test_no_swap_is_explicit_and_does_not_crash():
    result = AnomalyDetector().detect([row(1, 1), row(2, 2), row(3, 3)])
    assert ANOMALY_HIGH_SWAP_USAGE not in kinds(result)
    assert any("Swap não configurada" in item for item in result.limitations)


def test_insufficient_history_skips_trends_but_detects_current_state():
    result = AnomalyDetector().detect([row(1, 1, available=50_000)])
    assert ANOMALY_HIGH_MEMORY_USAGE in kinds(result)
    assert ANOMALY_GROWING_MEMORY_USAGE not in kinds(result)
    assert any("histórico insuficiente" in item for item in result.limitations)


def test_invalid_data_is_ignored_without_interrupting():
    invalid = [row(1, 1, total=0), row(2, float("nan")), SimpleNamespace(id=3)]
    result = AnomalyDetector().detect(invalid + [row(4, 4, available=400_000)])
    assert result.sample_count == 1
    assert any("3 amostra(s) inválida(s)" in item for item in result.limitations)


def test_extreme_values_remain_deterministic():
    huge = 10**30
    result = AnomalyDetector().detect(
        [
            row(1, 1, total=huge, available=huge // 2),
            row(2, 2, total=huge, available=huge // 2),
            row(3, 3, total=huge, available=huge // 2),
        ]
    )
    assert result.anomalies == ()
    assert result.sample_count == 3


def test_process_growth_can_be_reported_as_potential_behavior():
    metrics = SimpleNamespace(current_rss_kb=100_000)
    process = SimpleNamespace(
        category="growing_memory_usage", identity="pid=42/start=7", metrics=metrics
    )
    result = AnomalyDetector().detect([row(1, 1), row(2, 2), row(3, 3)], [process])
    assert ANOMALY_PROCESS_MEMORY_BEHAVIOR in kinds(result)
