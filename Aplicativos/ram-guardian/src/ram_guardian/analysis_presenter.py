from __future__ import annotations

import json
from dataclasses import fields, is_dataclass
from typing import Any

from .analysis_service import AnalysisResult
from .recommendation_engine import RecommendationEngine


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return {
            field.name: _plain(getattr(value, field.name)) for field in fields(value)
        }
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    return value


def to_dict(result: AnalysisResult) -> dict[str, Any]:
    latest = result.memory_latest
    recommendation_result = RecommendationEngine().generate(result)
    memory = {
        "sample_count": result.memory_sample_count,
        "latest": _plain(latest),
    }
    swap = {"configured": False, "latest": None}
    if latest is not None and latest.swap_total_kb > 0:
        used_kb = latest.swap_total_kb - latest.swap_free_kb
        swap = {
            "configured": True,
            "latest": {
                "timestamp": latest.timestamp,
                "total_kb": latest.swap_total_kb,
                "free_kb": latest.swap_free_kb,
                "used_kb": used_kb,
                "used_percent": used_kb / latest.swap_total_kb * 100.0,
            },
        }
    requested_duration = max(0.0, result.requested_end - result.requested_start)
    observed_duration = (
        max(0.0, result.observed_end - result.observed_start)
        if result.observed_start is not None and result.observed_end is not None
        else 0.0
    )
    coverage_percent = result.observed_span_coverage_percent
    limitations = list(result.limitations)
    if result.memory_sample_count and coverage_percent < 99.999:
        limitations.append(
            "cobertura temporal parcial: "
            f"{coverage_percent:.2f}% da janela solicitada entre a primeira e a última "
            "amostra válida; isso não comprova amostragem contínua"
        )
    return {
        "period": {
            "requested_start": result.requested_start,
            "requested_end": result.requested_end,
            "observed_start": result.observed_start,
            "observed_end": result.observed_end,
            "requested_duration_seconds": requested_duration,
            "observed_span_seconds": observed_duration,
            "observed_span_coverage_percent": coverage_percent,
            "coverage_method": "span_between_first_and_last_valid_memory_sample",
        },
        "status": result.status,
        "history_sufficient": result.history_sufficient,
        "counts": {
            "memory_samples": result.memory_sample_count,
            "process_samples": result.process_sample_count,
            "process_identities": result.process_identity_count,
            "process_classifications": len(result.process_classifications),
            "anomalies": len(result.anomalies),
        },
        "memory": memory,
        "swap": swap,
        "process_identities": _plain(result.process_identities),
        "process_classifications": _plain(result.process_classifications),
        "anomalies": _plain(result.anomalies),
        "evidence": list(result.evidence),
        "limitations": list(dict.fromkeys(limitations)),
        "recommendations": _plain(recommendation_result.recommendations),
        "recommendation_limitations": list(recommendation_result.limitations),
    }


def render_json(result: AnalysisResult) -> str:
    return json.dumps(to_dict(result), ensure_ascii=False, sort_keys=True, indent=2)


def render_terminal(result: AnalysisResult) -> str:
    data = to_dict(result)
    period = data["period"]
    counts = data["counts"]
    lines = [
        "=== RAM Guardian - Análise histórica ===",
        f"Período solicitado: {period['requested_start']:.3f} — {period['requested_end']:.3f}",
        f"Período observado: {period['observed_start']} — {period['observed_end']}",
        f"Situação da análise: {data['status']}",
        f"Suficiência por quantidade de amostras: {'sim' if data['history_sufficient'] else 'não'}",
        f"Cobertura do intervalo observado: {period['observed_span_coverage_percent']:.2f}% "
        "(span entre primeira e última amostra; não comprova continuidade)",
        f"Amostras: memória={counts['memory_samples']}, processos={counts['process_samples']}, identidades={counts['process_identities']}",
    ]
    latest = data["memory"]["latest"]
    if latest is None:
        lines.append("Memória: sem amostra válida")
    else:
        lines.append(
            f"Memória: total={latest['total_kb']:,} kB, disponível={latest['available_kb']:,} kB, usada={latest['ram_used_percent']:.1f}%"
        )
    swap = data["swap"]
    if not swap["configured"]:
        lines.append("Swap: não configurada ou sem amostra válida")
    else:
        current = swap["latest"]
        lines.append(
            f"Swap: usada={current['used_kb']:,} kB ({current['used_percent']:.1f}%)"
        )

    lines.append("Processos:")
    if not data["process_classifications"]:
        lines.append("  nenhum processo no período")
    else:
        for item in data["process_classifications"]:
            identity = item["identity"]
            lines.append(
                f"  {identity['pid']}/{identity['starttime_jiffies']}: {item['category']} — {item['observed_name']}"
            )

    lines.append("Anomalias:")
    if not data["anomalies"]:
        lines.append("  nenhuma detectada")
    else:
        for item in data["anomalies"]:
            lines.append(f"  {item['kind']}: {'; '.join(item['evidence'])}")

    lines.append("Recomendações:")
    if not data["recommendations"]:
        lines.append("  nenhuma recomendação gerada")
    else:
        for item in data["recommendations"]:
            subject = f" [{item['subject']}]" if item["subject"] else ""
            lines.append(f"  [{item['severity'].upper()}] {item['title']}{subject}")
            lines.append(f"    {item['summary']}")
            lines.append(f"    Justificativa: {item['rationale']}")
            for step in item["suggested_steps"]:
                lines.append(f"    - {step}")
    all_limitations = list(
        dict.fromkeys(data["limitations"] + data["recommendation_limitations"])
    )
    if all_limitations:
        lines.append("Limitações:")
        lines.extend(f"  - {item}" for item in all_limitations)
    return "\n".join(lines)
