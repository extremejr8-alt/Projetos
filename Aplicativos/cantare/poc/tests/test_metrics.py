"""
Testes unitários para o módulo de métricas.
"""

import pytest
import numpy as np
from pathlib import Path
import sys
import tempfile
import json

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from evaluation.metrics import (
    ExperimentMetrics,
    MetricsCalculator,
    AlignmentResult,
    compare_experiments,
    generate_report,
)


class TestExperimentMetrics:
    """Testes para a dataclass ExperimentMetrics."""

    def test_experiment_metrics_creation(self):
        """Testa criação de ExperimentMetrics."""
        metrics = ExperimentMetrics(
            experiment_name="Test",
            model_name="TestModel",
            device="CPU",
            timestamp="2024-01-01 00:00:00",
            total_lines=10,
            correct_lines=8,
        )
        assert metrics.experiment_name == "Test"
        assert metrics.total_lines == 10
        assert metrics.correct_lines == 8

    def test_compute_derived_accuracy(self):
        """Testa cálculo de precisão derivada."""
        metrics = ExperimentMetrics(
            experiment_name="Test",
            model_name="TestModel",
            device="CPU",
            timestamp="2024-01-01 00:00:00",
            total_lines=10,
            correct_lines=8,
        )
        metrics.compute_derived()
        assert metrics.line_accuracy == 0.8

    def test_compute_derived_latency_percentiles(self):
        """Testa cálculo de percentis de latência."""
        metrics = ExperimentMetrics(
            experiment_name="Test",
            model_name="TestModel",
            device="CPU",
            timestamp="2024-01-01 00:00:00",
            total_lines=5,
            correct_lines=5,
            latencies_ms=[100.0, 150.0, 200.0, 250.0, 300.0],
        )
        metrics.compute_derived()
        assert metrics.latency_p50_ms == 200.0
        assert metrics.latency_p95_ms == 290.0  # 95th percentile
        assert metrics.latency_p99_ms == 298.0
        assert metrics.latency_mean_ms == 200.0

    def test_compute_derived_recall(self):
        """Testa cálculo de recall por tipo de evento."""
        metrics = ExperimentMetrics(
            experiment_name="Test",
            model_name="TestModel",
            device="CPU",
            timestamp="2024-01-01 00:00:00",
            total_lines=10,
            correct_lines=8,
            event_counts={"normal": 5, "repeticao": 3, "retorno": 2},
            event_correct={"normal": 5, "repeticao": 2, "retorno": 1},
        )
        metrics.compute_derived()
        assert metrics.recall_normal == 1.0
        assert metrics.recall_repeticao == pytest.approx(2/3)
        assert metrics.recall_retorno == 0.5


class TestAlignmentResult:
    """Testes para a dataclass AlignmentResult."""

    def test_alignment_result_creation(self):
        """Testa criação de AlignmentResult."""
        result = AlignmentResult(
            timestamp_audio_ms=1000.0,
            linha_prevista=5,
            linha_real=5,
            confidence=0.9,
            latency_ms=150.0,
            event_type="normal"
        )
        assert result.timestamp_audio_ms == 1000.0
        assert result.linha_prevista == 5
        assert result.linha_real == 5
        assert result.confidence == 0.9
        assert result.latency_ms == 150.0
        assert result.event_type == "normal"


class TestMetricsCalculator:
    """Testes para a classe MetricsCalculator."""

    def setup_method(self):
        """Cria ground truth temporário para testes."""
        self.ground_truth = {
            "ground_truth": [
                {"inicio_ms": 0, "fim_ms": 2000, "linha_global": 0, "secao": "verse", "linha_secao": 0, "tipo": "normal", "texto": "Linha 1"},
                {"inicio_ms": 2000, "fim_ms": 4000, "linha_global": 1, "secao": "verse", "linha_secao": 1, "tipo": "normal", "texto": "Linha 2"},
                {"inicio_ms": 4000, "fim_ms": 6000, "linha_global": 2, "secao": "chorus", "linha_secao": 0, "tipo": "repeticao", "texto": "Refrão 1"},
                {"inicio_ms": 6000, "fim_ms": 8000, "linha_global": 3, "secao": "chorus", "linha_secao": 1, "tipo": "repeticao", "texto": "Refrão 2"},
                {"inicio_ms": 8000, "fim_ms": 10000, "linha_global": 4, "secao": "verse", "linha_secao": 2, "tipo": "retorno", "texto": "Volta verso"},
            ]
        }
        self.temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
        json.dump(self.ground_truth, self.temp_file)
        self.temp_file.close()
        self.calculator = MetricsCalculator(self.temp_file.name)

    def teardown_method(self):
        """Remove arquivo temporário."""
        import os
        os.unlink(self.temp_file.name)

    def test_calculator_initialization(self):
        """Testa inicialização do calculador."""
        assert self.calculator.total_lines == 5
        assert len(self.calculator.gt_by_line) == 5

    def test_evaluate_perfect_predictions(self):
        """Testa avaliação com predições perfeitas."""
        predictions = [
            AlignmentResult(0, 0, 0, 0.9, 100, "normal"),
            AlignmentResult(2000, 1, 1, 0.9, 100, "normal"),
            AlignmentResult(4000, 2, 2, 0.9, 100, "repeticao"),
            AlignmentResult(6000, 3, 3, 0.9, 100, "repeticao"),
            AlignmentResult(8000, 4, 4, 0.9, 100, "retorno"),
        ]
        metrics = self.calculator.evaluate(predictions)

        assert metrics.correct_lines == 5
        assert metrics.line_accuracy == 1.0
        assert metrics.total_lines == 5

    def test_evaluate_partial_predictions(self):
        """Testa avaliação com predições parciais.
        
        O avaliador verifica se a linha prevista existe no ground truth
        e se o tipo de evento corresponde. Não verifica timestamps.
        """
        # Ground truth:
        # linha 0: normal, linha 1: normal, linha 2: repeticao, linha 3: repeticao, linha 4: retorno
        predictions = [
            AlignmentResult(0, 0, 0, 0.9, 100, "normal"),      # Correto: linha 0 existe e é normal
            AlignmentResult(2000, 1, 1, 0.5, 150, "normal"),    # Correto: linha 1 existe e é normal
            AlignmentResult(4000, 0, 2, 0.5, 150, "normal"),    # Correto: linha 0 existe e é normal (mesmo que timestamp errado)
            AlignmentResult(6000, 3, 3, 0.9, 100, "repeticao"), # Correto: linha 3 existe e é repeticao
            AlignmentResult(8000, 3, 4, 0.5, 150, "normal"),    # Incorreto: linha 3 existe mas é repeticao, não normal
        ]
        metrics = self.calculator.evaluate(predictions)

        assert metrics.correct_lines == 4
        assert metrics.line_accuracy == 0.8
        assert metrics.total_lines == 5

    def test_evaluate_with_timing(self):
        """Testa avaliação com timestamps de áudio."""
        predictions = [
            (0, 0.9, 100, "normal"),
            (1, 0.9, 100, "normal"),
            (2, 0.9, 100, "repeticao"),
            (3, 0.9, 100, "repeticao"),
            (4, 0.9, 100, "retorno"),
        ]
        audio_timestamps = [0, 2000, 4000, 6000, 8000]
        metrics = self.calculator.evaluate_with_timing(predictions, audio_timestamps)

        assert metrics.correct_lines == 5
        assert metrics.line_accuracy == 1.0

    def test_evaluate_event_counts(self):
        """Testa contagem de eventos por tipo."""
        # Ground truth: linha 0=normal, 1=normal, 2=repeticao, 3=repeticao, 4=retorno
        predictions = [
            AlignmentResult(0, 0, 0, 0.9, 100, "normal"),      # Correto: linha 0, tipo normal
            AlignmentResult(2000, 0, 1, 0.5, 150, "normal"),    # Erro linha mas tipo normal (gt linha 0 é normal)
            AlignmentResult(4000, 2, 2, 0.9, 100, "repeticao"), # Correto: linha 2, tipo repeticao
            AlignmentResult(6000, 3, 3, 0.9, 100, "repeticao"), # Correto: linha 3, tipo repeticao
            AlignmentResult(8000, 4, 4, 0.9, 100, "retorno"),   # Correto: linha 4, tipo retorno
        ]
        metrics = self.calculator.evaluate(predictions)

        assert metrics.event_counts["normal"] == 2
        assert metrics.event_counts["repeticao"] == 2
        assert metrics.event_counts["retorno"] == 1
        assert metrics.event_correct["normal"] == 2  # Ambos corretos para linha 0 e 1
        assert metrics.event_correct["repeticao"] == 2
        assert metrics.event_correct["retorno"] == 1


class TestCompareExperiments:
    """Testes para a função compare_experiments."""

    def test_compare_experiments(self):
        """Testa comparação de múltiplos experimentos."""
        metrics_list = [
            ExperimentMetrics(
                experiment_name="Exp A",
                model_name="Model A",
                device="CPU",
                timestamp="2024-01-01",
                total_lines=10,
                correct_lines=8,
                latencies_ms=[100, 150, 200],
                event_counts={"normal": 5, "repeticao": 3},
                event_correct={"normal": 5, "repeticao": 2},
                cpu_percent_mean=30.0,
                ram_mb_peak=500,
                model_size_mb=50,
                init_time_ms=1000,
            ),
            ExperimentMetrics(
                experiment_name="Exp B",
                model_name="Model B",
                device="CPU",
                timestamp="2024-01-01",
                total_lines=10,
                correct_lines=9,
                latencies_ms=[80, 120, 160],
                event_counts={"normal": 5, "repeticao": 3},
                event_correct={"normal": 5, "repeticao": 3},
                cpu_percent_mean=40.0,
                ram_mb_peak=600,
                model_size_mb=400,
                init_time_ms=3000,
            ),
        ]

        # Calcular derivadas
        for m in metrics_list:
            m.compute_derived()

        comparison = compare_experiments(metrics_list)

        assert len(comparison["experiments"]) == 2
        assert comparison["best_by_metric"]["accuracy"] == "Exp B"
        assert comparison["best_by_metric"]["latency_p95"] == "Exp B"
        assert comparison["best_by_metric"]["recall_repeticao"] == "Exp B"

    def test_compare_empty_list(self):
        """Testa comparação com lista vazia."""
        comparison = compare_experiments([])
        assert comparison["experiments"] == []
        assert comparison["best_by_metric"] == {}


class TestGenerateReport:
    """Testes para a função generate_report."""

    def test_generate_report(self):
        """Testa geração de relatório em Markdown."""
        metrics_list = [
            ExperimentMetrics(
                experiment_name="Test",
                model_name="TestModel",
                device="CPU",
                timestamp="2024-01-01",
                total_lines=10,
                correct_lines=8,
                latencies_ms=[100, 150, 200],
            )
        ]
        metrics_list[0].compute_derived()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            temp_path = f.name

        try:
            generate_report(metrics_list, temp_path)

            with open(temp_path, 'r') as f:
                content = f.read()

            assert "# Relatório Comparativo de Experimentos" in content
            assert "Test" in content
            assert "TestModel" in content
        finally:
            import os
            os.unlink(temp_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])