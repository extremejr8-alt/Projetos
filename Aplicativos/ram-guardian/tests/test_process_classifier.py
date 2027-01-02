from __future__ import annotations

import pytest

from ram_guardian.config import Config, ConfigError
from ram_guardian.process_classifier import (
    CLASS_GROWING_MEMORY_USAGE,
    CLASS_HIGH_MEMORY_USAGE,
    CLASS_INSUFFICIENT_DATA,
    CLASS_SIGNIFICANT_MEMORY_SHARE,
    CLASS_STABLE_MEMORY_USAGE,
    CLASS_UNCLASSIFIED,
    ClassificationConfig,
    ProcessClassifier,
    ProcessObservation,
)


def obs(i, t, pid, start, pages, name="app"):
    return ProcessObservation(i, float(t), pid, name, start, pages)


def test_high_rss_and_metrics_are_typed():
    result = ProcessClassifier().classify(
        [
            obs(1, 1, 10, 100, 70000),
            obs(2, 2, 10, 100, 70000),
            obs(3, 3, 10, 100, 70000),
        ]
    )[0]
    assert result.category == CLASS_HIGH_MEMORY_USAGE
    assert result.metrics.current_rss_kb == 280000
    assert result.metrics.minimum_rss_kb == 280000
    assert result.metrics.maximum_rss_kb == 280000
    assert result.metrics.absolute_variation_kb == 0
    assert result.metrics.window_start == 1.0
    assert result.metrics.window_end == 3.0
    assert result.metrics.window_duration_seconds == 2.0
    assert CLASS_STABLE_MEMORY_USAGE in result.categories


def test_relative_share_uses_same_timestamp_snapshot():
    rows = [
        obs(1, 1, 10, 100, 30000),
        obs(2, 1, 11, 200, 70000),
        obs(3, 2, 10, 100, 30000),
        obs(4, 2, 11, 200, 70000),
        obs(5, 3, 10, 100, 30000),
        obs(6, 3, 11, 200, 70000),
    ]
    result = ProcessClassifier().classify(rows)
    first = next(item for item in result if item.identity.pid == 10)
    assert first.metrics.relative_share_percent == pytest.approx(30.0)
    assert first.category == CLASS_STABLE_MEMORY_USAGE
    assert CLASS_SIGNIFICANT_MEMORY_SHARE in first.categories


def test_persistent_growth_is_distinct_from_isolated_growth():
    persistent = ProcessClassifier().classify(
        [
            obs(1, 1, 10, 100, 10000),
            obs(2, 2, 10, 100, 20000),
            obs(3, 3, 10, 100, 30000),
        ]
    )[0]
    isolated = ProcessClassifier().classify(
        [
            obs(1, 1, 10, 100, 10000),
            obs(2, 2, 10, 100, 10000),
            obs(3, 3, 10, 100, 30000),
        ]
    )[0]
    assert persistent.category == CLASS_GROWING_MEMORY_USAGE
    assert persistent.metrics.persistence_ratio == 1.0
    assert isolated.category != CLASS_GROWING_MEMORY_USAGE
    assert CLASS_GROWING_MEMORY_USAGE not in isolated.categories


def test_stable_process():
    result = ProcessClassifier().classify(
        [
            obs(1, 1, 10, 100, 10000),
            obs(2, 2, 10, 100, 10100),
            obs(3, 3, 10, 100, 10050),
        ]
    )[0]
    assert result.category == CLASS_STABLE_MEMORY_USAGE
    assert result.metrics.percentage_variation < 10


def test_pid_reuse_creates_two_identities_and_deterministic_order():
    result = ProcessClassifier().classify(
        [
            obs(3, 3, 7, 200, 10000, "new"),
            obs(1, 1, 7, 100, 10000, "old"),
            obs(2, 2, 7, 100, 10000, "old"),
        ]
    )
    assert [
        (item.identity.pid, item.identity.starttime_jiffies) for item in result
    ] == [(7, 100), (7, 200)]
    assert [item.observed_name for item in result] == ["old", "new"]


def test_missing_rss_is_not_zero():
    result = ProcessClassifier().classify(
        [obs(1, 1, 10, 100, None), obs(2, 2, 10, 100, 10000), obs(3, 3, 10, 100, None)]
    )[0]
    assert result.category == CLASS_INSUFFICIENT_DATA
    assert result.metrics.minimum_rss_kb == 40000
    assert "zero" in " ".join(result.limitations)


def test_too_few_samples_and_no_processes():
    assert ProcessClassifier().classify([]) == []
    result = ProcessClassifier().classify(
        [obs(1, 1, 10, 100, 10000), obs(2, 2, 10, 100, 20000)]
    )[0]
    assert result.category == CLASS_INSUFFICIENT_DATA


def test_unclassified_behavior_has_no_strong_signal():
    rows = [
        obs(1, 1, 10, 100, 10000),
        obs(2, 1, 11, 200, 190000),
        obs(3, 2, 10, 100, 15000),
        obs(4, 2, 11, 200, 185000),
        obs(5, 3, 10, 100, 10000),
        obs(6, 3, 11, 200, 190000),
    ]
    result = next(
        item for item in ProcessClassifier().classify(rows) if item.identity.pid == 10
    )
    assert result.category == CLASS_UNCLASSIFIED


@pytest.mark.parametrize(
    "field,value",
    [
        ("high_memory_kb", 0),
        ("significant_share_percent", 0.0),
        ("growth_absolute_kb", 0),
        ("growth_percent", 0.0),
        ("min_samples", 1),
        ("persistence_ratio", 0.0),
        ("page_size_bytes", 0),
    ],
)
def test_invalid_classifier_config(field, value):
    values = ClassificationConfig().__dict__
    values[field] = value
    with pytest.raises(ValueError):
        ClassificationConfig(**values)


def test_invalid_yaml_classifier_config(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("read_only: true\nclassification:\n  min_samples: 1\n")
    with pytest.raises(ConfigError, match="min_samples"):
        Config(path)
