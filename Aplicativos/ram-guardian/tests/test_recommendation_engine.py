from types import SimpleNamespace

from ram_guardian.anomaly_detector import (
    ANOMALY_GROWING_MEMORY_USAGE,
    ANOMALY_MEMORY_PRESSURE,
    Anomaly,
)
from ram_guardian.process_classifier import (
    CLASS_GROWING_MEMORY_USAGE,
    ProcessClassification,
    ProcessIdentityKey,
    ProcessMemoryMetrics,
)
from ram_guardian.recommendation_engine import RecommendationEngine


def analysis(
    anomalies=(),
    classifications=(),
    sufficient=True,
    status="no_anomalies_detected",
    limitations=(),
):
    return SimpleNamespace(
        anomalies=tuple(anomalies),
        process_classifications=tuple(classifications),
        history_sufficient=sufficient,
        status=status,
        limitations=tuple(limitations),
    )


def test_anomaly_generates_explainable_recommendation():
    result = RecommendationEngine().generate(
        analysis(
            anomalies=(
                Anomaly(ANOMALY_MEMORY_PRESSURE, ("RAM disponível: 4%",), 4, 1.0, 4.0),
            )
        )
    )
    assert len(result.recommendations) == 1
    item = result.recommendations[0]
    assert item.code == "memory_pressure"
    assert item.severity == "critical"
    assert item.evidence == ("RAM disponível: 4%",)
    assert item.rationale
    assert item.suggested_steps


def test_process_recommendation_keeps_pid_start_identity_and_no_name_inference():
    metrics = ProcessMemoryMetrics(
        100000, 102400000, 50000, 100000, 50000, 100.0, 30.0, 3, 3, 1.0, 3.0, 2.0, 1.0
    )
    process = ProcessClassification(
        ProcessIdentityKey(42, 1234),
        "system-looking-name",
        CLASS_GROWING_MEMORY_USAGE,
        (CLASS_GROWING_MEMORY_USAGE,),
        metrics,
        ("RSS cresceu persistentemente",),
        (),
    )
    result = RecommendationEngine().generate(analysis(classifications=(process,)))
    item = result.recommendations[0]
    assert item.subject == "pid=42/start=1234"
    assert "system-looking-name" not in item.rationale
    assert "não comprova vazamento" in item.rationale


def test_insufficient_history_generates_only_data_collection_guidance():
    result = RecommendationEngine().generate(
        analysis(sufficient=False, status="insufficient_history")
    )
    assert [item.code for item in result.recommendations] == ["insufficient_history"]
    assert result.recommendations[0].severity == "info"


def test_sufficient_clean_analysis_generates_no_recommendations():
    result = RecommendationEngine().generate(analysis())
    assert result.recommendations == ()


def test_unknown_anomaly_is_reported_as_limitation_not_guessed():
    anomaly = Anomaly("unmapped_kind", ("raw evidence",), 3, 1.0, 3.0)
    result = RecommendationEngine().generate(analysis(anomalies=(anomaly,)))
    assert result.recommendations == ()
    assert any("sem regra" in item for item in result.limitations)


def test_duplicate_recommendations_are_consolidated_deterministically():
    anomaly = Anomaly(ANOMALY_GROWING_MEMORY_USAGE, ("a",), 3, 1.0, 3.0)
    result = RecommendationEngine().generate(analysis(anomalies=(anomaly, anomaly)))
    assert len(result.recommendations) == 1
    assert result.recommendations[0].evidence == ("a",)


def test_process_categories_can_emit_more_than_one_distinct_rule():
    metrics = ProcessMemoryMetrics(
        300000, 307200000, 100000, 300000, 200000, 200.0, 35.0, 3, 3, 1.0, 3.0, 2.0, 1.0
    )
    process = ProcessClassification(
        ProcessIdentityKey(8, 90),
        "app",
        CLASS_GROWING_MEMORY_USAGE,
        (CLASS_GROWING_MEMORY_USAGE, "high_memory_usage"),
        metrics,
        ("growth evidence",),
        (),
    )
    result = RecommendationEngine().generate(analysis(classifications=(process,)))
    assert {item.code for item in result.recommendations} == {
        "process_growth",
        "process_high_rss",
    }
