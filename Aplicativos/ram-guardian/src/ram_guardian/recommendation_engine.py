"""Rule-based, explainable recommendations derived from historical analysis.

This module is deliberately advisory: it never executes commands, changes process
state, modifies configuration, or writes to the monitoring database.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .anomaly_detector import (
    ANOMALY_GROWING_MEMORY_USAGE,
    ANOMALY_GROWING_SWAP_USAGE,
    ANOMALY_HIGH_MEMORY_USAGE,
    ANOMALY_HIGH_SWAP_USAGE,
    ANOMALY_MEMORY_PRESSURE,
    ANOMALY_PROCESS_MEMORY_BEHAVIOR,
    ANOMALY_PROGRESSIVE_MEMORY_DEGRADATION,
)
from .process_classifier import (
    CLASS_GROWING_MEMORY_USAGE,
    CLASS_HIGH_MEMORY_USAGE,
    CLASS_SIGNIFICANT_MEMORY_SHARE,
)


@dataclass(frozen=True)
class Recommendation:
    code: str
    severity: str
    title: str
    summary: str
    rationale: str
    suggested_steps: tuple[str, ...]
    evidence: tuple[str, ...]
    limitations: tuple[str, ...]
    subject: str | None = None


@dataclass(frozen=True)
class RecommendationResult:
    recommendations: tuple[Recommendation, ...]
    source_status: str
    limitations: tuple[str, ...]


_ANOMALY_RULES = {
    ANOMALY_MEMORY_PRESSURE: (
        "memory_pressure",
        "critical",
        "Pressão de memória",
        "A análise encontrou pouca RAM disponível junto de uso elevado de RAM ou Swap.",
        "A combinação dos indicadores atuais atende aos critérios configurados de pressão.",
        (
            "Confira quais atividades e aplicativos estão em uso.",
            "Salve trabalhos importantes e acompanhe novas amostras para verificar se a pressão persiste.",
        ),
    ),
    ANOMALY_HIGH_MEMORY_USAGE: (
        "high_memory_usage",
        "high",
        "Uso elevado de RAM",
        "A proporção de RAM usada está elevada e a memória disponível está baixa.",
        "Os dois limites configurados para uso e disponibilidade foram ultrapassados.",
        (
            "Observe se o cenário coincide com uma atividade específica.",
            "Compare novas amostras antes de concluir que existe um problema persistente.",
        ),
    ),
    ANOMALY_GROWING_MEMORY_USAGE: (
        "growing_memory_usage",
        "high",
        "Crescimento do uso de RAM",
        "O histórico indica crescimento persistente da RAM usada.",
        "A variação absoluta, percentual e persistência atenderam aos limites configurados.",
        (
            "Compare a tendência com o período de uso e os aplicativos abertos.",
            "Colete mais histórico para verificar se o crescimento continua.",
        ),
    ),
    ANOMALY_PROGRESSIVE_MEMORY_DEGRADATION: (
        "progressive_memory_degradation",
        "high",
        "Queda progressiva de RAM disponível",
        "A memória disponível apresentou queda persistente no período analisado.",
        "A queda absoluta, percentual e persistência atenderam aos limites configurados.",
        (
            "Verifique se houve aumento gradual de atividades em execução.",
            "Acompanhe a recuperação ou continuidade da tendência em novas amostras.",
        ),
    ),
    ANOMALY_HIGH_SWAP_USAGE: (
        "high_swap_usage",
        "medium",
        "Uso elevado de Swap",
        "A utilização de Swap está acima dos limites configurados.",
        "Os limites percentual e absoluto de Swap foram atendidos.",
        (
            "Observe se o uso de Swap coincide com baixa disponibilidade de RAM.",
            "Compare a utilização em diferentes períodos de atividade.",
        ),
    ),
    ANOMALY_GROWING_SWAP_USAGE: (
        "growing_swap_usage",
        "medium",
        "Crescimento do uso de Swap",
        "O histórico indica crescimento persistente de Swap utilizada.",
        "A variação e a persistência atenderam aos limites configurados.",
        (
            "Acompanhe simultaneamente RAM disponível e Swap utilizada.",
            "Verifique se o crescimento se mantém em novas amostras.",
        ),
    ),
    ANOMALY_PROCESS_MEMORY_BEHAVIOR: (
        "process_memory_behavior",
        "medium",
        "Crescimento persistente de RSS em processo",
        "Um processo apresentou crescimento persistente de memória residente e participação relevante na RAM.",
        "A classificação e os limites absolutos e relativos do detector foram atendidos; isso não comprova vazamento.",
        (
            "Confira manualmente a identidade e o contexto do processo.",
            "Compare a tendência em outra janela antes de atribuir causa.",
        ),
    ),
}

_CLASS_RULES = {
    CLASS_GROWING_MEMORY_USAGE: (
        "process_growth",
        "medium",
        "Crescimento de memória em processo",
        "O RSS do processo apresentou crescimento persistente no período.",
        "A classificação descritiva identificou crescimento persistente; isso não comprova vazamento.",
        (
            "Confira o processo pelo PID e horário de início, sem assumir sua função pelo nome.",
            "Compare novas amostras para confirmar a tendência.",
        ),
    ),
    CLASS_HIGH_MEMORY_USAGE: (
        "process_high_rss",
        "medium",
        "RSS elevado em processo",
        "O RSS atual do processo ultrapassou o limite configurado.",
        "A classificação usa o limite absoluto de RSS configurado.",
        (
            "Verifique manualmente se o consumo é esperado para a atividade realizada.",
            "Compare com o histórico do mesmo PID e horário de início.",
        ),
    ),
    CLASS_SIGNIFICANT_MEMORY_SHARE: (
        "process_memory_share",
        "info",
        "Participação relevante na memória observada",
        "O processo representou parcela relevante do RSS observado no snapshot.",
        "A participação é calculada entre processos observados no mesmo timestamp, não sobre toda a RAM do sistema.",
        ("Use esta informação para priorizar uma inspeção manual.",),
    ),
}


class RecommendationEngine:
    """Produces deterministic, explainable, non-executing recommendations."""

    def generate(self, analysis: Any) -> RecommendationResult:
        candidates: list[Recommendation] = []
        limitations = list(getattr(analysis, "limitations", ()) or ())
        anomalies = tuple(getattr(analysis, "anomalies", ()) or ())
        classifications = tuple(getattr(analysis, "process_classifications", ()) or ())

        for anomaly in anomalies:
            rule = _ANOMALY_RULES.get(getattr(anomaly, "kind", None))
            if rule is None:
                limitations.append(
                    f"anomalia sem regra de recomendação: {getattr(anomaly, 'kind', 'desconhecida')}"
                )
                continue
            code, severity, title, summary, rationale, steps = rule
            candidates.append(
                Recommendation(
                    code=code,
                    severity=severity,
                    title=title,
                    summary=summary,
                    rationale=rationale,
                    suggested_steps=steps,
                    evidence=tuple(
                        str(item) for item in (getattr(anomaly, "evidence", ()) or ())
                    ),
                    limitations=(),
                    subject=None,
                )
            )

        for item in classifications:
            categories = set(getattr(item, "categories", ()) or ())
            category = getattr(item, "category", None)
            applicable = [
                name
                for name in (
                    CLASS_GROWING_MEMORY_USAGE,
                    CLASS_HIGH_MEMORY_USAGE,
                    CLASS_SIGNIFICANT_MEMORY_SHARE,
                )
                if name == category or name in categories
            ]
            identity = getattr(item, "identity", None)
            if identity is None:
                limitations.append("classificação sem identidade de processo ignorada")
                continue
            subject = f"pid={getattr(identity, 'pid', '?')}/start={getattr(identity, 'starttime_jiffies', '?')}"
            for classification in applicable:
                rule = _CLASS_RULES[classification]
                code, severity, title, summary, rationale, steps = rule
                evidence = tuple(
                    str(value) for value in (getattr(item, "evidence", ()) or ())
                )
                item_limits = tuple(
                    str(value) for value in (getattr(item, "limitations", ()) or ())
                )
                candidates.append(
                    Recommendation(
                        code=code,
                        severity=severity,
                        title=title,
                        summary=summary,
                        rationale=rationale,
                        suggested_steps=steps,
                        evidence=evidence,
                        limitations=item_limits,
                        subject=subject,
                    )
                )

        if not candidates and not bool(getattr(analysis, "history_sufficient", False)):
            candidates.append(
                Recommendation(
                    code="insufficient_history",
                    severity="info",
                    title="Histórico insuficiente",
                    summary="Ainda não há histórico suficiente para avaliar tendências com segurança.",
                    rationale="A análise não atingiu o mínimo de amostras válidas configurado.",
                    suggested_steps=(
                        "Mantenha a coleta habilitada e repita a análise após acumular mais amostras.",
                    ),
                    evidence=(),
                    limitations=tuple(limitations),
                    subject=None,
                )
            )

        unique: dict[tuple[str, str | None], Recommendation] = {}
        for item in candidates:
            key = (item.code, item.subject)
            previous = unique.get(key)
            if previous is None:
                unique[key] = item
            else:
                unique[key] = Recommendation(
                    code=item.code,
                    severity=item.severity,
                    title=item.title,
                    summary=item.summary,
                    rationale=item.rationale,
                    suggested_steps=item.suggested_steps,
                    evidence=tuple(dict.fromkeys(previous.evidence + item.evidence)),
                    limitations=tuple(
                        dict.fromkeys(previous.limitations + item.limitations)
                    ),
                    subject=item.subject,
                )

        order = {"critical": 0, "high": 1, "medium": 2, "info": 3}
        recommendations = tuple(
            sorted(
                unique.values(),
                key=lambda item: (
                    order.get(item.severity, 4),
                    item.code,
                    item.subject or "",
                ),
            )
        )
        return RecommendationResult(
            recommendations=recommendations,
            source_status=str(getattr(analysis, "status", "unknown")),
            limitations=tuple(dict.fromkeys(str(item) for item in limitations)),
        )
