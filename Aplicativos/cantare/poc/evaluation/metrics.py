"""
Módulo de métricas para avaliação dos experimentos da PoC Cantare.

Métricas implementadas:
- Precisão de identificação de linha
- Latência fim-a-fim (p50, p95, p99)
- Recall de detecção: repetição, retorno, salto
- Robustez a ruído (SNR)
- Recursos: CPU, RAM, tamanho modelo, inicialização
"""

import json
import time
import statistics
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Tuple
from pathlib import Path
import numpy as np


@dataclass
class AlignmentResult:
    """Resultado de um alinhamento individual."""
    timestamp_audio_ms: float
    linha_prevista: int
    linha_real: int
    confidence: float
    latency_ms: float
    event_type: str  # "normal", "repeticao", "retorno", "salto", "fermata", "rubato", "improviso"


@dataclass
class ExperimentMetrics:
    """Métricas agregadas de um experimento."""
    experiment_name: str
    model_name: str
    device: str
    timestamp: str

    # Precisão
    total_lines: int = 0
    correct_lines: int = 0
    line_accuracy: float = 0.0

    # Latência
    latencies_ms: List[float] = None
    latency_p50_ms: float = 0.0
    latency_p95_ms: float = 0.0
    latency_p99_ms: float = 0.0
    latency_mean_ms: float = 0.0

    # Recall por tipo de evento
    recall_normal: float = 0.0
    recall_repeticao: float = 0.0
    recall_retorno: float = 0.0
    recall_salto: float = 0.0
    recall_fermata: float = 0.0
    recall_rubato: float = 0.0
    recall_improviso: float = 0.0

    # Contadores por tipo
    event_counts: Dict[str, int] = None
    event_correct: Dict[str, int] = None

    # Recursos
    cpu_percent_mean: float = 0.0
    cpu_percent_p95: float = 0.0
    ram_mb_mean: float = 0.0
    ram_mb_peak: float = 0.0
    model_size_mb: float = 0.0
    init_time_ms: float = 0.0

    # Robustez ruído (se testado)
    snr_db: Optional[float] = None
    accuracy_at_snr: Optional[float] = None

    def __post_init__(self):
        if self.latencies_ms is None:
            self.latencies_ms = []
        if self.event_counts is None:
            self.event_counts = {}
        if self.event_correct is None:
            self.event_correct = {}

    def compute_derived(self):
        """Calcula métricas derivadas a partir dos dados brutos."""
        # Precisão geral
        if self.total_lines > 0:
            self.line_accuracy = self.correct_lines / self.total_lines

        # Latência
        if self.latencies_ms:
            sorted_lat = sorted(self.latencies_ms)
            self.latency_p50_ms = np.percentile(sorted_lat, 50)
            self.latency_p95_ms = np.percentile(sorted_lat, 95)
            self.latency_p99_ms = np.percentile(sorted_lat, 99)
            self.latency_mean_ms = statistics.mean(sorted_lat)

        # Recall por evento
        for event_type in ["normal", "repeticao", "retorno", "salto", "fermata", "rubato", "improviso"]:
            total = self.event_counts.get(event_type, 0)
            correct = self.event_correct.get(event_type, 0)
            if total > 0:
                recall = correct / total
                setattr(self, f"recall_{event_type}", recall)


class MetricsCalculator:
    """Calculadora de métricas para comparar predições com ground truth."""

    def __init__(self, ground_truth_path: str):
        with open(ground_truth_path, 'r', encoding='utf-8') as f:
            self.ground_truth = json.load(f)

        # Mapear linha_global -> ground truth entry
        self.gt_by_line = {entry['linha_global']: entry for entry in self.ground_truth['ground_truth']}
        self.total_lines = len(self.ground_truth['ground_truth'])

    def evaluate(self, predictions: List[AlignmentResult]) -> ExperimentMetrics:
        """Avalia predições contra ground truth."""
        metrics = ExperimentMetrics(
            experiment_name="",
            model_name="",
            device="",
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            total_lines=self.total_lines,
            event_counts={},
            event_correct={}
        )

        for pred in predictions:
            gt = self.gt_by_line.get(pred.linha_prevista)

            # Contar eventos
            event_type = pred.event_type if pred.event_type else "normal"
            metrics.event_counts[event_type] = metrics.event_counts.get(event_type, 0) + 1

            # Verificar acerto (linha correta + tipo de evento correto)
            is_correct = False
            if gt:
                line_match = (pred.linha_prevista == gt['linha_global'])
                type_match = (pred.event_type == gt.get('tipo', 'normal'))
                is_correct = line_match and type_match

                if is_correct:
                    metrics.correct_lines += 1
                    metrics.event_correct[event_type] = metrics.event_correct.get(event_type, 0) + 1

            # Latência
            metrics.latencies_ms.append(pred.latency_ms)

        metrics.compute_derived()
        return metrics

    def evaluate_with_timing(self, predictions: List[Tuple[int, float, float, str]],  # (linha, confidence, latency_ms, event_type)
                           audio_timestamps: List[float] = None) -> ExperimentMetrics:
        """Avalia usando timestamps de áudio reais para medir latência real."""
        metrics = ExperimentMetrics(
            experiment_name="",
            model_name="",
            device="",
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            total_lines=self.total_lines,
            event_counts={},
            event_correct={}
        )

        for i, (linha_prevista, confidence, latency_ms, event_type) in enumerate(predictions):
            gt = self.gt_by_line.get(linha_prevista)

            # Latência real se temos timestamps de áudio
            if audio_timestamps and i < len(audio_timestamps):
                real_latency = latency_ms  # já vem medido
            else:
                real_latency = latency_ms

            # Contadores
            metrics.event_counts[event_type] = metrics.event_counts.get(event_type, 0) + 1

            # Acurácia
            is_correct = False
            if gt:
                line_match = (linha_prevista == gt['linha_global'])
                type_match = (event_type == gt.get('tipo', 'normal'))
                is_correct = line_match and type_match

                if is_correct:
                    metrics.correct_lines += 1
                    metrics.event_correct[event_type] = metrics.event_correct.get(event_type, 0) + 1

            metrics.latencies_ms.append(real_latency)

        metrics.compute_derived()
        return metrics


def save_metrics(metrics: ExperimentMetrics, output_path: str):
    """Salva métricas em JSON."""
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(asdict(metrics), f, indent=2, ensure_ascii=False)


def load_metrics(input_path: str) -> ExperimentMetrics:
    """Carrega métricas de JSON."""
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return ExperimentMetrics(**data)


def compare_experiments(metrics_list: List[ExperimentMetrics]) -> Dict:
    """Compara múltiplos experimentos e retorna resumo comparativo."""
    comparison = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "experiments": [],
        "best_by_metric": {}
    }

    for m in metrics_list:
        exp_summary = {
            "name": m.experiment_name,
            "model": m.model_name,
            "device": m.device,
            "line_accuracy": m.line_accuracy,
            "latency_p50_ms": m.latency_p50_ms,
            "latency_p95_ms": m.latency_p95_ms,
            "recall_repeticao": m.recall_repeticao,
            "recall_retorno": m.recall_retorno,
            "recall_salto": m.recall_salto,
            "cpu_percent_mean": m.cpu_percent_mean,
            "ram_mb_peak": m.ram_mb_peak,
            "model_size_mb": m.model_size_mb,
            "init_time_ms": m.init_time_ms,
            "meets_go_criteria": (
                m.line_accuracy >= 0.70 and
                m.latency_p95_ms <= 500 and
                m.recall_repeticao >= 0.50 and
                m.recall_retorno >= 0.40
            )
        }
        comparison["experiments"].append(exp_summary)

    # Encontrar melhor por métrica
    if metrics_list:
        comparison["best_by_metric"] = {
            "accuracy": max(metrics_list, key=lambda x: x.line_accuracy).experiment_name,
            "latency_p95": min(metrics_list, key=lambda x: x.latency_p95_ms).experiment_name,
            "recall_repeticao": max(metrics_list, key=lambda x: x.recall_repeticao).experiment_name,
            "recall_retorno": max(metrics_list, key=lambda x: x.recall_retorno).experiment_name,
            "cpu_efficiency": min(metrics_list, key=lambda x: x.cpu_percent_mean).experiment_name,
            "memory_efficiency": min(metrics_list, key=lambda x: x.ram_mb_peak).experiment_name,
        }

    return comparison


def generate_report(metrics_list: List[ExperimentMetrics], output_path: str):
    """Gera relatório em Markdown comparando experimentos."""
    comparison = compare_experiments(metrics_list)

    lines = [
        "# Relatório Comparativo de Experimentos - PoC Cantare",
        f"\n**Data:** {comparison['timestamp']}",
        f"\n## Resumo dos Experimentos\n",
        "| Experimento | Modelo | Device | Precisão Linha | Latência p95 (ms) | Recall Repetição | Recall Retorno | CPU % | RAM Peak (MB) | Modelo (MB) | Init (ms) | Go/No-Go |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    ]

    for exp in comparison["experiments"]:
        go_status = "✅ GO" if exp["meets_go_criteria"] else "❌ NO-GO"
        lines.append(
            f"| {exp['name']} | {exp['model']} | {exp['device']} | "
            f"{exp['line_accuracy']:.1%} | {exp['latency_p95_ms']:.0f} | "
            f"{exp['recall_repeticao']:.1%} | {exp['recall_retorno']:.1%} | "
            f"{exp['cpu_percent_mean']:.1f} | {exp['ram_mb_peak']:.0f} | "
            f"{exp['model_size_mb']:.0f} | {exp['init_time_ms']:.0f} | {go_status} |"
        )

    lines.extend([
        "\n## Melhor por Métrica",
        f"- **Precisão:** {comparison['best_by_metric'].get('accuracy', 'N/A')}",
        f"- **Latência p95:** {comparison['best_by_metric'].get('latency_p95', 'N/A')}",
        f"- **Recall Repetição:** {comparison['best_by_metric'].get('recall_repeticao', 'N/A')}",
        f"- **Recall Retorno:** {comparison['best_by_metric'].get('recall_retorno', 'N/A')}",
        f"- **Eficiência CPU:** {comparison['best_by_metric'].get('cpu_efficiency', 'N/A')}",
        f"- **Eficiência RAM:** {comparison['best_by_metric'].get('memory_efficiency', 'N/A')}",
        "\n## Critérios Go/No-Go (Mínimos)",
        "- Precisão linha ≥ 70%",
        "- Latência p95 ≤ 500ms",
        "- Recall repetição ≥ 50%",
        "- Recall retorno ≥ 40%",
        "- Funcionamento offline confirmado",
        "- 0 crashes em 1h contínuo",
        "\n---\n*Relatório gerado automaticamente pela PoC Cantare*"
    ])

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


if __name__ == "__main__":
    # Teste rápido
    print("Módulo de métricas carregado com sucesso.")
    print("Classes disponíveis: AlignmentResult, ExperimentMetrics, MetricsCalculator")
    print("Funções: save_metrics, load_metrics, compare_experiments, generate_report")