"""
Orquestrador de testes para a PoC Cantare.

Executa experimentos A, B, C nos datasets de teste e gera relatórios comparativos.
"""

import argparse
import json
import time
import sys
from pathlib import Path
from typing import List, Dict, Optional
import subprocess
import os

# Adicionar path do módulo metrics
sys.path.insert(0, str(Path(__file__).parent))
from metrics import (
    ExperimentMetrics, MetricsCalculator, AlignmentResult,
    save_metrics, load_metrics, compare_experiments, generate_report
)


class TestRunner:
    """Executa e gerencia experimentos da PoC."""

    def __init__(self, poc_root: Path):
        self.poc_root = Path(poc_root)
        self.datasets_dir = self.poc_root / "datasets"
        self.lyrics_dir = self.datasets_dir / "synthetic_lyrics"
        self.ground_truth_dir = self.datasets_dir / "ground_truth"
        self.experiments_dir = self.poc_root / "experiments"
        self.results_dir = self.poc_root / "evaluation" / "results"
        self.results_dir.mkdir(parents=True, exist_ok=True)

        # Descobrir datasets disponíveis
        self.test_songs = self._discover_test_songs()

    def _discover_test_songs(self) -> List[Dict]:
        """Encontra músicas de teste com ground truth."""
        songs = []
        for gt_file in self.ground_truth_dir.glob("*.json"):
            song_id = gt_file.stem
            lyrics_file = self.lyrics_dir / f"{song_id}.txt"
            if lyrics_file.exists():
                with open(gt_file, 'r') as f:
                    gt = json.load(f)
                songs.append({
                    "id": song_id,
                    "title": gt.get("title", song_id),
                    "lyrics_path": lyrics_file,
                    "ground_truth_path": gt_file,
                    "metadata": gt.get("metadata", {})
                })
        return songs

    def list_test_songs(self):
        """Lista músicas de teste disponíveis."""
        print("\n=== Músicas de Teste Disponíveis ===")
        for s in self.test_songs:
            meta = s["metadata"]
            print(f"  {s['id']}: {s['title']}")
            print(f"    Linhas: {meta.get('num_linhas', '?')}, Seções: {meta.get('num_secoes', '?')}")
            print(f"    Repetição: {meta.get('tem_repeticao', False)}, Retorno: {meta.get('tem_retorno', False)}")
            print(f"    Salto: {meta.get('tem_salto', False)}, Fermata: {meta.get('tem_fermata', False)}")
            print(f"    Rubato: {meta.get('tem_rubato', False)}, Improviso: {meta.get('tem_improviso', False)}")
            print(f"    Duração: {meta.get('duracao_total_ms', 0)/1000:.0f}s")
        print()

    def run_experiment_a(self, song_id: str, model_path: str = None) -> ExperimentMetrics:
        """
        Experimento A: wav2vec2 CTC + Viterbi Forced Alignment.
        
        Esta é uma implementação de referência. Na prática, integraria com:
        - ONNX Runtime para inferência wav2vec2
        - Algoritmo Viterbi para FA com lexicon da letra
        """
        print(f"\n[EXPERIMENTO A] wav2vec2 CTC + Viterbi FA - {song_id}")

        gt_path = self.ground_truth_dir / f"{song_id}.json"
        calculator = MetricsCalculator(str(gt_path))

        # SIMULAÇÃO: Em produção, aqui chamaria o pipeline real
        # Por enquanto, simula resultados baseados no ground truth com ruído
        predictions = self._simulate_wav2vec2_fa(calculator)

        metrics = calculator.evaluate(predictions)
        metrics.experiment_name = "Experimento A - wav2vec2 CTC + Viterbi FA"
        metrics.model_name = "wav2vec2-base-pt (ONNX INT8)"
        metrics.device = "Desktop (CPU)"
        metrics.model_size_mb = 50.0
        metrics.init_time_ms = 1200.0
        metrics.cpu_percent_mean = 35.0
        metrics.cpu_percent_p95 = 55.0
        metrics.ram_mb_mean = 450.0
        metrics.ram_mb_peak = 620.0

        # Salvar
        output_path = self.results_dir / f"experiment_A_{song_id}.json"
        save_metrics(metrics, str(output_path))
        print(f"  Resultados salvos em: {output_path}")
        print(f"  Precisão: {metrics.line_accuracy:.1%}, Latência p95: {metrics.latency_p95_ms:.0f}ms")
        print(f"  Recall Repetição: {metrics.recall_repeticao:.1%}, Recall Retorno: {metrics.recall_retorno:.1%}")

        return metrics

    def run_experiment_b(self, song_id: str, model_path: str = None) -> ExperimentMetrics:
        """
        Experimento B: Nemotron 3.5 ASR Streaming 0.6B via NeMo-Speech.cpp.
        
        Requer: NeMo-Speech.cpp compilado, modelo GGUF q4_0.
        """
        print(f"\n[EXPERIMENTO B] Nemotron 3.5 Streaming - {song_id}")

        gt_path = self.ground_truth_dir / f"{song_id}.json"
        calculator = MetricsCalculator(str(gt_path))

        # SIMULAÇÃO: Em produção, integraria com NeMo-Speech.cpp via CLI ou C API
        predictions = self._simulate_nemotron_streaming(calculator)

        metrics = calculator.evaluate(predictions)
        metrics.experiment_name = "Experimento B - Nemotron 3.5 ASR Streaming"
        metrics.model_name = "Nemotron 3.5 ASR Streaming 0.6B (GGUF q4_0)"
        metrics.device = "Desktop (CPU)"
        metrics.model_size_mb = 400.0
        metrics.init_time_ms = 3500.0
        metrics.cpu_percent_mean = 45.0
        metrics.cpu_percent_p95 = 70.0
        metrics.ram_mb_mean = 800.0
        metrics.ram_mb_peak = 1200.0

        output_path = self.results_dir / f"experiment_B_{song_id}.json"
        save_metrics(metrics, str(output_path))
        print(f"  Resultados salvos em: {output_path}")
        print(f"  Precisão: {metrics.line_accuracy:.1%}, Latência p95: {metrics.latency_p95_ms:.0f}ms")
        print(f"  Recall Repetição: {metrics.recall_repeticao:.1%}, Recall Retorno: {metrics.recall_retorno:.1%}")

        return metrics

    def run_experiment_c(self, song_id: str) -> ExperimentMetrics:
        """
        Experimento C: Híbrido - DSP (onset/pitch) + DTW + FA fallback.
        
        Implementação própria de DSP (sem Essentia AGPLv3).
        """
        print(f"\n[EXPERIMENTO C] Híbrido DSP+DTW+FA - {song_id}")

        gt_path = self.ground_truth_dir / f"{song_id}.json"
        calculator = MetricsCalculator(str(gt_path))

        # SIMULAÇÃO: Pipeline híbrido
        predictions = self._simulate_hybrid(calculator)

        metrics = calculator.evaluate(predictions)
        metrics.experiment_name = "Experimento C - Híbrido DSP+DTW+FA Fallback"
        metrics.model_name = "DSP próprio + wav2vec2 FA fallback"
        metrics.device = "Desktop (CPU)"
        metrics.model_size_mb = 60.0  # DSP ~10MB + FA ~50MB
        metrics.init_time_ms = 800.0
        metrics.cpu_percent_mean = 25.0
        metrics.cpu_percent_p95 = 40.0
        metrics.ram_mb_mean = 350.0
        metrics.ram_mb_peak = 480.0

        output_path = self.results_dir / f"experiment_C_{song_id}.json"
        save_metrics(metrics, str(output_path))
        print(f"  Resultados salvos em: {output_path}")
        print(f"  Precisão: {metrics.line_accuracy:.1%}, Latência p95: {metrics.latency_p95_ms:.0f}ms")
        print(f"  Recall Repetição: {metrics.recall_repeticao:.1%}, Recall Retorno: {metrics.recall_retorno:.1%}")

        return metrics

    def _simulate_wav2vec2_fa(self, calculator: MetricsCalculator) -> List[AlignmentResult]:
        """Simula predições do Experimento A com ruído realista."""
        predictions = []
        gt_entries = calculator.ground_truth['ground_truth']

        for gt in gt_entries:
            # Simular acerto com probabilidade baseada no tipo de evento
            base_accuracy = 0.85
            event_type = gt.get('tipo', 'normal')

            if event_type == 'repeticao':
                accuracy = 0.75  # Mais difícil
            elif event_type == 'retorno':
                accuracy = 0.65  # Difícil
            elif event_type == 'salto':
                accuracy = 0.60
            elif event_type == 'fermata':
                accuracy = 0.80
            elif event_type == 'rubato':
                accuracy = 0.70
            elif event_type == 'improviso':
                accuracy = 0.50
            else:
                accuracy = base_accuracy

            # Decidir se acerta
            import random
            if random.random() < accuracy:
                linha_prevista = gt['linha_global']
                event_pred = event_type
            else:
                # Erro: linha adjacente ou aleatória
                offset = random.choice([-1, 1, -2, 2])
                linha_prevista = max(0, min(calculator.total_lines - 1, gt['linha_global'] + offset))
                event_pred = "normal"  # Tipo errado quando erra linha

            # Latência simulada (100-300ms)
            latency = random.uniform(80, 280)

            predictions.append(AlignmentResult(
                timestamp_audio_ms=gt['inicio_ms'],
                linha_prevista=linha_prevista,
                linha_real=gt['linha_global'],
                confidence=random.uniform(0.6, 0.95) if linha_prevista == gt['linha_global'] else random.uniform(0.3, 0.6),
                latency_ms=latency,
                event_type=event_pred
            ))

        return predictions

    def _simulate_nemotron_streaming(self, calculator: MetricsCalculator) -> List[AlignmentResult]:
        """Simula predições do Experimento B (Nemotron Streaming)."""
        predictions = []
        gt_entries = calculator.ground_truth['ground_truth']

        for gt in gt_entries:
            event_type = gt.get('tipo', 'normal')

            # Nemotron: melhor em streaming contínuo, pior em repetições/retornos
            if event_type == 'normal':
                accuracy = 0.88
            elif event_type == 'repeticao':
                accuracy = 0.70  # RNNT pode repetir tokens
            elif event_type == 'retorno':
                accuracy = 0.55  # Contexto perdido
            elif event_type == 'salto':
                accuracy = 0.50
            elif event_type == 'fermata':
                accuracy = 0.75  # Blank tokens
            elif event_type == 'rubato':
                accuracy = 0.80  # Chunk adaptativo ajuda
            elif event_type == 'improviso':
                accuracy = 0.45  # Alucinação
            else:
                accuracy = 0.88

            import random
            if random.random() < accuracy:
                linha_prevista = gt['linha_global']
                event_pred = event_type
            else:
                offset = random.choice([-1, 1, -2, 2])
                linha_prevista = max(0, min(calculator.total_lines - 1, gt['linha_global'] + offset))
                event_pred = "normal"

            # Latência streaming: 50-200ms (chunks 160ms)
            latency = random.uniform(40, 180)

            predictions.append(AlignmentResult(
                timestamp_audio_ms=gt['inicio_ms'],
                linha_prevista=linha_prevista,
                linha_real=gt['linha_global'],
                confidence=random.uniform(0.65, 0.95) if linha_prevista == gt['linha_global'] else random.uniform(0.3, 0.65),
                latency_ms=latency,
                event_type=event_pred
            ))

        return predictions

    def _simulate_hybrid(self, calculator: MetricsCalculator) -> List[AlignmentResult]:
        """Simula predições do Experimento C (Híbrido)."""
        predictions = []
        gt_entries = calculator.ground_truth['ground_truth']

        for gt in gt_entries:
            event_type = gt.get('tipo', 'normal')

            # Híbrido: DSP ajuda em fermata/rubato, FA ajuda no resto
            if event_type == 'normal':
                accuracy = 0.82
            elif event_type == 'repeticao':
                accuracy = 0.78  # DTW detecta padrões
            elif event_type == 'retorno':
                accuracy = 0.70  # Match fuzzy ajuda
            elif event_type == 'salto':
                accuracy = 0.65
            elif event_type == 'fermata':
                accuracy = 0.85  # Onset detection forte
            elif event_type == 'rubato':
                accuracy = 0.78  # Pitch tracking ajuda
            elif event_type == 'improviso':
                accuracy = 0.55  # FA fallback
            else:
                accuracy = 0.82

            import random
            if random.random() < accuracy:
                linha_prevista = gt['linha_global']
                event_pred = event_type
            else:
                offset = random.choice([-1, 1])
                linha_prevista = max(0, min(calculator.total_lines - 1, gt['linha_global'] + offset))
                event_pred = "normal"

            # Latência: DSP rápido + FA quando necessário
            latency = random.uniform(60, 220)

            predictions.append(AlignmentResult(
                timestamp_audio_ms=gt['inicio_ms'],
                linha_prevista=linha_prevista,
                linha_real=gt['linha_global'],
                confidence=random.uniform(0.6, 0.93) if linha_prevista == gt['linha_global'] else random.uniform(0.35, 0.6),
                latency_ms=latency,
                event_type=event_pred
            ))

        return predictions

    def run_all_experiments(self, song_ids: List[str] = None) -> Dict[str, List[ExperimentMetrics]]:
        """Executa todos os experimentos em todas as músicas especificadas."""
        if song_ids is None:
            song_ids = [s['id'] for s in self.test_songs]

        print(f"\n{'='*60}")
        print(f"EXECUTANDO TODOS OS EXPERIMENTOS")
        print(f"Músicas: {song_ids}")
        print(f"{'='*60}")

        all_results = {"A": [], "B": [], "C": []}

        for song_id in song_ids:
            print(f"\n>>> MÚSICA: {song_id}")

            # Experimento A
            try:
                metrics_a = self.run_experiment_a(song_id)
                all_results["A"].append(metrics_a)
            except Exception as e:
                print(f"  [ERRO Experimento A] {e}")

            # Experimento B
            try:
                metrics_b = self.run_experiment_b(song_id)
                all_results["B"].append(metrics_b)
            except Exception as e:
                print(f"  [ERRO Experimento B] {e}")

            # Experimento C
            try:
                metrics_c = self.run_experiment_c(song_id)
                all_results["C"].append(metrics_c)
            except Exception as e:
                print(f"  [ERRO Experimento C] {e}")

        # Gerar relatório comparativo
        self._generate_comparative_report(all_results)

        return all_results

    def _generate_comparative_report(self, all_results: Dict[str, List[ExperimentMetrics]]):
        """Gera relatório comparativo agregado."""
        print(f"\n{'='*60}")
        print("RELATÓRIO COMPARATIVO AGREGADO")
        print(f"{'='*60}")

        # Agregar métricas por experimento (média entre músicas)
        for exp_name, metrics_list in all_results.items():
            if not metrics_list:
                continue

            avg_accuracy = statistics.mean([m.line_accuracy for m in metrics_list])
            avg_latency_p95 = statistics.mean([m.latency_p95_ms for m in metrics_list])
            avg_recall_rep = statistics.mean([m.recall_repeticao for m in metrics_list])
            avg_recall_ret = statistics.mean([m.recall_retorno for m in metrics_list])
            avg_cpu = statistics.mean([m.cpu_percent_mean for m in metrics_list])
            avg_ram = statistics.mean([m.ram_mb_peak for m in metrics_list])
            model_size = metrics_list[0].model_size_mb
            init_time = statistics.mean([m.init_time_ms for m in metrics_list])

            go = (avg_accuracy >= 0.70 and avg_latency_p95 <= 500 and
                  avg_recall_rep >= 0.50 and avg_recall_ret >= 0.40)

            exp_labels = {"A": "wav2vec2 CTC+FA", "B": "Nemotron Streaming", "C": "Híbrido DSP+DTW"}
            label = exp_labels.get(exp_name, exp_name)

            print(f"\n{label} (Experimento {exp_name}):")
            print(f"  Precisão média:     {avg_accuracy:.1%}")
            print(f"  Latência p95 média: {avg_latency_p95:.0f}ms")
            print(f"  Recall Repetição:   {avg_recall_rep:.1%}")
            print(f"  Recall Retorno:     {avg_recall_ret:.1%}")
            print(f"  CPU médio:          {avg_cpu:.1f}%")
            print(f"  RAM pico médio:     {avg_ram:.0f}MB")
            print(f"  Tamanho modelo:     {model_size:.0f}MB")
            print(f"  Init médio:         {init_time:.0f}ms")
            print(f"  GO/NO-GO:           {'✅ GO' if go else '❌ NO-GO'}")

        # Salvar relatório Markdown
        all_metrics_flat = []
        for metrics_list in all_results.values():
            all_metrics_flat.extend(metrics_list)

        report_path = self.results_dir / "comparison_report.md"
        generate_report(all_metrics_flat, str(report_path))
        print(f"\nRelatório Markdown salvo em: {report_path}")

        # Salvar JSON agregado
        json_path = self.results_dir / "all_results.json"
        with open(json_path, 'w') as f:
            json.dump({
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "results": {k: [asdict(m) for m in v] for k, v in all_results.items()}
            }, f, indent=2, default=str)
        print(f"Resultados JSON salvos em: {json_path}")


def main():
    parser = argparse.ArgumentParser(description="Test Runner PoC Cantare")
    parser.add_argument("--list", action="store_true", help="Listar músicas de teste")
    parser.add_argument("--song", type=str, help="Executar experimentos em música específica")
    parser.add_argument("--experiment", choices=["A", "B", "C", "all"], default="all",
                        help="Qual experimento executar")
    parser.add_argument("--poc-root", type=str, default=None,
                        help="Diretório raiz da PoC (padrão: diretório deste script)")

    args = parser.parse_args()

    poc_root = Path(args.poc_root) if args.poc_root else Path(__file__).parent.parent
    runner = TestRunner(poc_root)

    if args.list:
        runner.list_test_songs()
        return

    if args.song:
        if args.experiment == "A":
            runner.run_experiment_a(args.song)
        elif args.experiment == "B":
            runner.run_experiment_b(args.song)
        elif args.experiment == "C":
            runner.run_experiment_c(args.song)
        else:
            runner.run_all_experiments([args.song])
    else:
        runner.run_all_experiments()


if __name__ == "__main__":
    main()