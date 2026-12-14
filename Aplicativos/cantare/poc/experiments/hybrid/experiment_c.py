"""
Experimento C: Abordagem Híbrida - DSP + DTW + FA Fallback.

Pipeline:
1. Áudio → VAD → Segmentos de voz
2. Cada segmento → DSP Features:
   - Onset Detection (inícios de sílabas/notas)
   - Pitch Tracking (YIN) - F0 por frame
   - MFCC (timbre)
3. Features → DTW com template da letra (MFCC/pitch esperados)
4. Se DTW confidence baixo → Fallback para wav2vec2 FA (Experimento A)
5. Fusão: posição final = combinação ponderada DTW + FA

Vantagens:
- DSP próprio (sem Essentia AGPLv3)
- Robusto a fermatas, rubato, ruído
- FA como backup para precisão lexical
"""

import numpy as np
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, asdict
import json
import time

# Imports locais
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
from alignment.dtw_fallback.dsp_utils import (
    detect_onsets, yin_pitch, compute_mfcc, dtw_distance, dtw_align_with_lyrics,
    normalize_audio, resample
)
from audio.capture.audio_capture import AudioPreprocessor, VADProcessor


@dataclass
class ExperimentCConfig:
    """Configuração do Experimento C."""
    sample_rate: int = 16000
    chunk_duration_ms: float = 1600.0
    overlap_ms: float = 400.0
    vad_threshold: float = 0.5
    # Pesos para fusão
    weight_dtw: float = 0.6
    weight_fa: float = 0.4
    dtw_confidence_threshold: float = 0.6  # Abaixo disso, usa FA
    # DTW params
    dtw_metric: str = "cosine"  # "euclidean", "cosine", "manhattan"


class HybridExperiment:
    """Experimento C: Híbrido DSP + DTW + FA Fallback."""

    def __init__(self, config: ExperimentCConfig = None):
        self.config = config or ExperimentCConfig()
        self.vad = None
        self.preprocessor = None
        self.fa_experiment = None  # Referência ao Experimento A para fallback

    def initialize(self, fa_experiment=None) -> bool:
        """Inicializa componentes."""
        print("Inicializando Experimento C (Híbrido)...")

        self.vad = VADProcessor(None, self.config.vad_threshold)
        print(f"  VAD: Energy Fallback")

        self.preprocessor = AudioPreprocessor(self.config.sample_rate)
        
        # Referência ao Experimento A para FA fallback
        self.fa_experiment = fa_experiment
        if fa_experiment:
            print(f"  FA Fallback: Experimento A disponível")
        else:
            print(f"  FA Fallback: NÃO DISPONÍVEL (usar apenas DTW)")

        return True

    def extract_features(self, audio: np.ndarray) -> Dict[str, np.ndarray]:
        """Extrai features DSP do áudio."""
        # Normalizar
        audio = normalize_audio(audio)
        
        # Resample se necessário (assumir 16kHz já)
        
        # 1. Onset Detection
        onset_result = detect_onsets(audio, sr=self.config.sample_rate)
        
        # 2. Pitch Tracking (YIN)
        pitch_result = yin_pitch(audio, sr=self.config.sample_rate)
        
        # 3. MFCC
        mfcc = compute_mfcc(audio, sr=self.config.sample_rate)
        
        return {
            "onsets": onset_result,
            "pitch": pitch_result,
            "mfcc": mfcc,
            "audio_length": len(audio)
        }

    def create_lyrics_template(self, lyrics_lines: List[str]) -> Dict:
        """
        Cria template esperado da letra para DTW.
        Usa síntese simples: duração proporcional a nº de sílabas.
        """
        # Estimativa simples: ~200ms por sílaba, 2 sílabas por palavra média
        templates = []
        boundaries = [0]
        
        for line in lyrics_lines:
            words = line.split()
            n_syllables = sum(max(1, len(w) // 3) for w in words)  # Heurística PT-BR
            duration_frames = max(10, n_syllables * 5)  # ~5 frames/sílaba @ 20ms
            
            # Template: repetir padrão MFCC/pitch genérico para a linha
            template = {
                "text": line,
                "n_syllables": n_syllables,
                "expected_duration_frames": duration_frames,
                "start_boundary": boundaries[-1],
                "end_boundary": boundaries[-1] + duration_frames
            }
            templates.append(template)
            boundaries.append(template["end_boundary"])
        
        return {
            "lines": templates,
            "boundaries": boundaries,
            "total_frames": boundaries[-1]
        }

    def dtw_align(self, audio_features: Dict, lyrics_template: Dict) -> Dict:
        """
        Alinha features de áudio ao template da letra via DTW.
        """
        # Usar MFCC como feature principal para DTW
        audio_mfcc = audio_features["mfcc"]  # (T, 13)
        
        # Criar sequência alvo baseada no template
        # Para cada linha, criar vetor representativo
        target_seq = []
        for line_tmpl in lyrics_template["lines"]:
            # Vetor médio genérico para a linha (placeholder)
            # Em produção: usar embeddings de texto ou MFCC sintetizado
            n_frames = line_tmpl["expected_duration_frames"]
            # Vetor zeros com ruído pequeno
            line_vec = np.random.randn(n_frames, 13) * 0.1
            target_seq.append(line_vec)
        
        target_seq = np.vstack(target_seq) if target_seq else np.zeros((1, 13))
        
        # DTW
        dtw_result = dtw_distance(audio_mfcc, target_seq, self.config.dtw_metric)
        
        # Mapear caminho DTW para linhas
        alignments = dtw_align_with_lyrics(
            audio_mfcc,
            target_seq,
            lyrics_template["boundaries"]
        )
        
        # Calcular confiança por segmento
        confidences = []
        for line_idx, frame_idx, conf in alignments:
            confidences.append({
                "line_idx": line_idx,
                "frame_idx": frame_idx,
                "confidence": conf,
                "time_ms": frame_idx * 20.0  # 20ms/frame
            })
        
        # Confiança média do DTW
        avg_confidence = np.mean([c["confidence"] for c in confidences]) if confidences else 0.0
        
        return {
            "dtw_distance": dtw_result.distance,
            "path_length": len(dtw_result.path),
            "alignments": confidences,
            "avg_confidence": avg_confidence,
            "use_fallback": avg_confidence < self.config.dtw_confidence_threshold
        }

    def fa_fallback(self, audio: np.ndarray, lyrics_lines: List[str]) -> Optional[Dict]:
        """Fallback para Forced Alignment (Experimento A)."""
        if not self.fa_experiment:
            return None

        print("  [FALLBACK] Usando Experimento A (wav2vec2 FA)...")
        try:
            # Salvar áudio temporário
            import tempfile
            import soundfile as sf
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
                sf.write(tmp.name, audio, self.config.sample_rate)
                temp_audio = tmp.name
            
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as tmp:
                tmp.write('\n'.join(lyrics_lines))
                temp_lyrics = tmp.name
            
            result = self.fa_experiment.process_audio_file(temp_audio, temp_lyrics)
            
            # Limpar temp files
            Path(temp_audio).unlink(missing_ok=True)
            Path(temp_lyrics).unlink(missing_ok=True)
            
            return result
        except Exception as e:
            print(f"  [FALLBACK ERRO] {e}")
            return None

    def fuse_results(self, dtw_result: Dict, fa_result: Optional[Dict]) -> Dict:
        """Funde resultados DTW + FA com pesos configuráveis."""
        if not fa_result:
            return {
                "source": "dtw_only",
                "alignments": dtw_result["alignments"],
                "confidence": dtw_result["avg_confidence"]
            }

        # Alinhar timestamps e fundir
        dtw_alignments = dtw_result["alignments"]
        fa_predictions = fa_result.get("predictions", [])

        fused = []
        # Simplificação: usar FA onde DTW confidence baixo
        for dtw_align in dtw_alignments:
            if dtw_align["confidence"] >= self.config.dtw_confidence_threshold:
                fused.append({
                    **dtw_align,
                    "source": "dtw",
                    "final_confidence": dtw_align["confidence"]
                })
            else:
                # Buscar predição FA mais próxima no tempo
                dtw_time = dtw_align["time_ms"]
                best_fa = min(fa_predictions, 
                    key=lambda p: abs(p.get("start_ms", 0) - dtw_time),
                    default=None)
                if best_fa:
                    fused.append({
                        "line_idx": best_fa.get("token_index", dtw_align["line_idx"]),
                        "time_ms": dtw_time,
                        "confidence": best_fa.get("confidence", 0.5),
                        "source": "fa_fallback"
                    })
                else:
                    fused.append({
                        **dtw_align,
                        "source": "dtw_low_conf",
                        "final_confidence": dtw_align["confidence"]
                    })

        avg_conf = np.mean([f.get("final_confidence", f.get("confidence", 0)) for f in fused]) if fused else 0

        return {
            "source": "hybrid_fused",
            "alignments": fused,
            "confidence": avg_conf,
            "dtw_weight": self.config.weight_dtw,
            "fa_weight": self.config.weight_fa
        }

    def process_audio_file(self, audio_path: str, lyrics_path: str) -> Dict:
        """Processa arquivo completo."""
        import soundfile as sf

        print(f"  Processando: {audio_path}")
        
        # Carregar áudio
        audio, sr = sf.read(audio_path)
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)
        audio = audio.astype(np.float32)

        if sr != self.config.sample_rate:
            audio = resample(audio, sr, self.config.sample_rate)

        # Carregar letra
        with open(lyrics_path, 'r', encoding='utf-8') as f:
            lyrics_lines = [l.strip() for l in f if l.strip() and not l.startswith('[')]

        # VAD
        segments = self.vad.process(audio, self.config.sample_rate)
        print(f"  VAD: {len(segments)} segmentos")

        all_results = []

        for seg_start_ms, seg_end_ms in segments:
            seg_start = int(seg_start_ms * self.config.sample_rate / 1000)
            seg_end = int(seg_end_ms * self.config.sample_rate / 1000)
            segment_audio = audio[seg_start:seg_end]

            if len(segment_audio) < self.config.sample_rate * 0.5:  # < 500ms
                continue

            # 1. Features DSP
            features = self.extract_features(segment_audio)

            # 2. Template da letra
            template = self.create_lyrics_template(lyrics_lines)

            # 3. DTW
            dtw_result = self.dtw_align(features, template)

            # 4. FA Fallback se necessário
            fa_result = None
            if dtw_result["use_fallback"] and self.fa_experiment:
                fa_result = self.fa_fallback(segment_audio, lyrics_lines)

            # 5. Fusão
            fused = self.fuse_results(dtw_result, fa_result)

            all_results.append({
                "segment_ms": (seg_start_ms, seg_end_ms),
                "dtw": dtw_result,
                "fa_fallback": fa_result is not None,
                "fused": fused
            })

        return {
            "experiment": "C",
            "model": "Hybrid DSP+DTW+FA",
            "config": asdict(self.config),
            "segments": all_results,
            "lyrics_lines": len(lyrics_lines),
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        }

    def run_comparison(self, audio_path: str, lyrics_path: str) -> Dict:
        """Executa experimento completo."""
        print(f"\n=== Experimento C: Híbrido DSP+DTW+FA ===")
        return self.process_audio_file(audio_path, lyrics_path)


def run_experiment_c_cli():
    """CLI para Experimento C."""
    import argparse

    parser = argparse.ArgumentParser(description="Experimento C: Híbrido DSP+DTW+FA")
    parser.add_argument("--audio", required=True, help="Arquivo de áudio (WAV)")
    parser.add_argument("--lyrics", required=True, help="Arquivo de letra (TXT)")
    parser.add_argument("--output", default="results/experiment_c_results.json", help="Arquivo de saída")
    parser.add_argument("--weight-dtw", type=float, default=0.6, help="Peso DTW na fusão")
    parser.add_argument("--weight-fa", type=float, default=0.4, help="Peso FA na fusão")
    parser.add_argument("--dtw-threshold", type=float, default=0.6, help="Threshold confiança DTW para fallback")
    parser.add_argument("--metric", choices=["euclidean", "cosine", "manhattan"], default="cosine")

    args = parser.parse_args()

    config = ExperimentCConfig(
        weight_dtw=args.weight_dtw,
        weight_fa=args.weight_fa,
        dtw_confidence_threshold=args.dtw_threshold,
        dtw_metric=args.metric
    )

    exp = HybridExperiment(config)
    exp.initialize(fa_experiment=None)  # Sem FA fallback por padrão

    result = exp.run_comparison(args.audio, args.lyrics)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2, default=str)

    print(f"Resultados salvos em: {output_path}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(run_experiment_c_cli())