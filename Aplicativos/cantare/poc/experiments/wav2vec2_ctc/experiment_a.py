"""
Experimento A: wav2vec2 CTC + Viterbi Forced Alignment.

Pipeline:
1. Áudio → VAD (Silero) → Segmentos de voz
2. Segmentos → wav2vec2 (ONNX) → Logits CTC (T x V)
3. Letra → Lexicon → Tokens alvo
4. CTC Logits + Tokens alvo → Viterbi Aligner → Timestamps por token
5. Tokens → Linhas da letra → Posição atual + Confiança

Requisitos:
- wav2vec2-base-pt ONNX (exportado de jonatasgrosman/wav2vec2-large-xlsr-53-portuguese)
- Silero VAD ONNX
- Lexicon PT-BR (vocab do modelo)

NOTA: Este experimento requer o modelo wav2vec2-base-pt.onnx em models/.
      Para exportar: pip install optimum[onnx] && optimum-cli export onnx --model jonatasgrosman/wav2vec2-large-xlsr-53-portuguese models/
      O modelo NÃO está incluído no repositório devido ao tamanho.
"""

import numpy as np
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
import json
import time
from enum import Enum

class InferenceMode(Enum):
    """Modo de inferência utilizado."""
    REAL = "real"           # Inferência real com modelo carregado
    SIMULATED = "simulated" # Simulação para testes sem modelo
    UNAVAILABLE = "unavailable"  # Modelo não disponível

# Import opcional do onnxruntime
try:
    import onnxruntime as ort
    ORT_AVAILABLE = True
except ImportError:
    ort = None
    ORT_AVAILABLE = False

# Imports locais
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
from alignment.forced_aligner.viterbi_aligner import ViterbiAligner, LexiconConverter
from audio.capture.audio_capture import AudioConfig, AudioChunk, DesktopAudioCapture, AudioPreprocessor, VADProcessor


class InferenceMode(Enum):
    """Modo de inferência utilizado."""
    REAL = "real"           # Inferência real com modelo carregado
    SIMULATED = "simulated" # Simulação para testes sem modelo
    UNAVAILABLE = "unavailable"  # Modelo não disponível


@dataclass
class ExperimentAConfig:
    """Configuração do Experimento A."""
    wav2vec2_model_path: str = "models/wav2vec2-base-pt.onnx"
    vad_model_path: str = "models/silero-vad.onnx"
    vocab_path: str = "models/vocab.json"
    sample_rate: int = 16000
    chunk_duration_ms: float = 1600.0  # 1.6s chunks
    overlap_ms: float = 400.0          # 0.4s overlap
    vad_threshold: float = 0.5
    confidence_threshold: float = 0.6


class Wav2Vec2CTCExperiment:
    """Experimento A: wav2vec2 CTC + Viterbi FA."""

    def __init__(self, config: ExperimentAConfig = None):
        self.config = config or ExperimentAConfig()
        self.session = None
        self.vad = None
        self.aligner = None
        self.lexicon = None
        self.preprocessor = None
        self.audio_capture = None
        self.inference_mode = InferenceMode.UNAVAILABLE

    def initialize(self) -> bool:
        """Inicializa modelos e componentes.
        
        Returns:
            True se inicialização bem-sucedida (modelo real ou simulação),
            False se falha crítica.
        """
        print("Inicializando Experimento A...")

        # 1. wav2vec2 ONNX - tentar carregar modelo real
        model_path = Path(self.config.wav2vec2_model_path)
        if model_path.exists() and ORT_AVAILABLE:
            try:
                self.session = ort.InferenceSession(
                    str(model_path),
                    providers=['CPUExecutionProvider']
                )
                print(f"  wav2vec2 carregado (REAL): {model_path}")
                self.inference_mode = InferenceMode.REAL
            except Exception as e:
                print(f"  ERRO ao carregar wav2vec2 real: {e}")
                print(f"  Fallback para modo SIMULADO")
                self.inference_mode = InferenceMode.SIMULATED
        else:
            if not ORT_AVAILABLE:
                print(f"  onnxruntime não disponível (não instalado ou incompatível com a plataforma)")
            else:
                print(f"  Modelo não encontrado: {model_path}")
            print(f"  Modo SIMULADO ativado (para testes de estrutura)")
            self.inference_mode = InferenceMode.SIMULATED

        # 2. VAD
        self.vad = VADProcessor(self.config.vad_model_path, self.config.vad_threshold)
        print(f"  VAD: {'Silero ONNX' if self.vad.use_silero else 'Energy Fallback'}")

        # 3. Aligner & Lexicon
        self.aligner = ViterbiAligner()
        self.lexicon = LexiconConverter(self.config.vocab_path)
        print(f"  Lexicon: {'custom' if Path(self.config.vocab_path).exists() else 'default'}")

        # 4. Preprocessor
        self.preprocessor = AudioPreprocessor(self.config.sample_rate)

        # 5. Audio Capture (Desktop)
        audio_config = AudioConfig(
            sample_rate=self.config.sample_rate,
            channels=1,
            block_size=512
        )
        self.audio_capture = DesktopAudioCapture(audio_config)

        return True

    def load_lyrics(self, lyrics_path: str) -> Tuple[List[str], List[int]]:
        """Carrega letra e converte para tokens alvo."""
        with open(lyrics_path, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f if line.strip() and not line.startswith('[')]

        # Filtrar marcadores de seção
        clean_lines = []
        for line in lines:
            if not line.startswith('['):
                clean_lines.append(line)

        target_tokens = self.lexicon.lyrics_to_token_sequence(clean_lines)
        return clean_lines, target_tokens

    def process_audio_file(self, audio_path: str, lyrics_path: str) -> Dict:
        """
        Processa arquivo de áudio completo (modo batch para validação).
        
        Returns:
            Dict com predições, metadados e modo de inferência utilizado.
        """
        import soundfile as sf

        # Carregar áudio
        audio, sr = sf.read(audio_path)
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)
        audio = audio.astype(np.float32)

        # Resample se necessário
        if sr != self.config.sample_rate:
            from audio.capture.audio_capture import AudioPreprocessor
            preprocessor = AudioPreprocessor(self.config.sample_rate)
            class MockChunk:
                def __init__(self, data, sr):
                    self.data = data.reshape(-1, 1)
                    self.sample_rate = sr
            mock = MockChunk(audio, sr)
            audio = preprocessor.process(mock)

        # Carregar letra
        lyrics_lines, target_tokens = self.load_lyrics(lyrics_path)

        # VAD
        segments = self.vad.process(audio, self.config.sample_rate)
        print(f"  VAD: {len(segments)} segmentos de voz detectados")

        # Processar cada segmento
        all_predictions = []

        for seg_start_ms, seg_end_ms in segments:
            seg_start = int(seg_start_ms * self.config.sample_rate / 1000)
            seg_end = int(seg_end_ms * self.config.sample_rate / 1000)
            segment_audio = audio[seg_start:seg_end]

            # Chunking com overlap
            chunk_samples = int(self.config.chunk_duration_ms * self.config.sample_rate / 1000)
            overlap_samples = int(self.config.overlap_ms * self.config.sample_rate / 1000)
            stride = chunk_samples - overlap_samples

            for chunk_start in range(0, len(segment_audio) - chunk_samples + 1, stride):
                chunk = segment_audio[chunk_start:chunk_start + chunk_samples]
                if len(chunk) < chunk_samples:
                    chunk = np.pad(chunk, (0, chunk_samples - len(chunk)))

                # Inferência wav2vec2 (real ou simulada)
                if self.inference_mode == InferenceMode.REAL:
                    ctc_logits = self._run_wav2vec2(chunk)
                else:
                    ctc_logits = self._simulate_wav2vec2_logits(chunk)
                
                ctc_probs = self._logits_to_probs(ctc_logits)

                # Viterbi Alignment
                path = self.aligner.align(ctc_probs, target_tokens)

                # Converter para predições por timestamp
                chunk_offset_ms = seg_start_ms + (chunk_start * 1000 / self.config.sample_rate)
                predictions = self._path_to_predictions(path, chunk_offset_ms)
                all_predictions.extend(predictions)

        return {
            "predictions": all_predictions,
            "lyrics_lines": lyrics_lines,
            "target_tokens": target_tokens,
            "num_segments": len(segments),
            "inference_mode": self.inference_mode.value,
            "model_path": str(Path(self.config.wav2vec2_model_path)) if self.inference_mode == InferenceMode.REAL else "SIMULATED"
        }

    def _run_wav2vec2(self, audio_chunk: np.ndarray) -> np.ndarray:
        """Executa inferência wav2vec2 ONNX real.
        
        Requer que self.session esteja inicializada (InferenceMode.REAL).
        """
        if self.session is None:
            raise RuntimeError("Sessão ONNX não inicializada. Verifique se o modelo foi carregado.")
        
        # wav2vec2 espera (batch, sequence)
        input_data = audio_chunk.reshape(1, -1).astype(np.float32)
        outputs = self.session.run(None, {'input': input_data})
        # Retorna logits (T, V) - assumindo output shape (1, T, V)
        return outputs[0][0]

    def _simulate_wav2vec2_logits(self, audio_chunk: np.ndarray) -> np.ndarray:
        """Simula logits do wav2vec2 para testes sem modelo real.
        
        Gera logits aleatórios com estrutura compatível (T frames x V vocab).
        """
        # Estimar número de frames (assumindo 20ms por frame)
        frame_duration_ms = 20.0
        chunk_duration_ms = len(audio_chunk) / self.config.sample_rate * 1000
        n_frames = max(1, int(chunk_duration_ms / frame_duration_ms))
        
        # Vocabulário típico do wav2vec2: ~1000-3000 tokens
        vocab_size = 1024
        
        # Gerar logits com alguma estrutura (não puramente aleatórios)
        # Simular que alguns tokens têm probabilidade maior
        logits = np.random.randn(n_frames, vocab_size).astype(np.float32) * 0.5
        
        # Adicionar viés para blank token (id 0) ser mais provável
        logits[:, 0] += 2.0
        
        return logits

    def _logits_to_probs(self, logits: np.ndarray) -> np.ndarray:
        """Converte logits para probabilidades (softmax)."""
        # Numerical stability
        logits = logits - np.max(logits, axis=-1, keepdims=True)
        exp_logits = np.exp(logits)
        return exp_logits / np.sum(exp_logits, axis=-1, keepdims=True)

    def _path_to_predictions(self, path, chunk_offset_ms: float) -> List[Dict]:
        """Converte AlignmentPath para lista de predições com timestamps."""
        predictions = []
        frame_duration = 20.0  # ms (padrão wav2vec2)

        for token_idx, (start_ms, end_ms) in path.token_timestamps.items():
            abs_start = chunk_offset_ms + start_ms
            abs_end = chunk_offset_ms + end_ms
            predictions.append({
                "token_index": token_idx,
                "start_ms": abs_start,
                "end_ms": abs_end,
                "confidence": 0.8  # Placeholder - calcular do log_prob
            })

        return predictions

    def run_realtime(self, lyrics_path: str, duration_sec: float = 30.0) -> List[Dict]:
        """
        Executa captura em tempo real por duration_sec segundos.
        Retorna predições em tempo real.
        """
        if not self.audio_capture:
            print("Audio capture não inicializado")
            return []

        # Carregar letra
        lyrics_lines, target_tokens = self.load_lyrics(lyrics_path)
        print(f"Letra carregada: {len(lyrics_lines)} linhas, {len(target_tokens)} tokens")
        print(f"Modo de inferência: {self.inference_mode.value}")

        # Iniciar captura
        if not self.audio_capture.start():
            print("Falha ao iniciar captura")
            return []

        print(f"Capturando por {duration_sec}s... (Ctrl+C para parar)")

        all_predictions = []
        chunk_samples = int(self.config.chunk_duration_ms * self.config.sample_rate / 1000)
        overlap_samples = int(self.config.overlap_ms * self.config.sample_rate / 1000)
        stride = chunk_samples - overlap_samples

        start_time = time.time()
        buffer = np.zeros(chunk_samples, dtype=np.float32)
        buffer_fill = 0

        try:
            while time.time() - start_time < duration_sec:
                # Ler do buffer circular
                chunk = self.audio_capture.read_chunk(stride)
                if chunk is None:
                    time.sleep(0.01)
                    continue

                audio_data = chunk.data.squeeze()
                
                # Acumular no buffer
                remaining = chunk_samples - buffer_fill
                take = min(len(audio_data), remaining)
                buffer[buffer_fill:buffer_fill + take] = audio_data[:take]
                buffer_fill += take

                if buffer_fill >= chunk_samples:
                    # Processar chunk completo
                    if self.inference_mode == InferenceMode.REAL:
                        ctc_logits = self._run_wav2vec2(buffer)
                    else:
                        ctc_logits = self._simulate_wav2vec2_logits(buffer)
                    ctc_probs = self._logits_to_probs(ctc_logits)
                    path = self.aligner.align(ctc_probs, target_tokens)

                    chunk_offset_ms = (time.time() - start_time) * 1000
                    predictions = self._path_to_predictions(path, chunk_offset_ms)
                    all_predictions.extend(predictions)

                    # Shift buffer (overlap)
                    buffer = np.roll(buffer, -stride)
                    buffer[-stride:] = 0
                    buffer_fill = chunk_samples - stride

        except KeyboardInterrupt:
            print("\nInterrompido pelo usuário")
        finally:
            self.audio_capture.stop()

        return all_predictions


def run_experiment_a_cli():
    """CLI para executar Experimento A."""
    import argparse

    parser = argparse.ArgumentParser(description="Experimento A: wav2vec2 CTC + Viterbi FA")
    parser.add_argument("--audio", required=True, help="Arquivo de áudio (WAV)")
    parser.add_argument("--lyrics", required=True, help="Arquivo de letra (TXT)")
    parser.add_argument("--model", default="models/wav2vec2-base-pt.onnx", help="Modelo ONNX")
    parser.add_argument("--vad", default="models/silero-vad.onnx", help="VAD ONNX")
    parser.add_argument("--vocab", default="models/vocab.json", help="Vocabulário JSON")
    parser.add_argument("--realtime", action="store_true", help="Modo tempo real (microfone)")
    parser.add_argument("--duration", type=float, default=30.0, help="Duração (s) modo realtime")
    parser.add_argument("--output", default="results/experiment_a_results.json", help="Arquivo de saída")

    args = parser.parse_args()

    config = ExperimentAConfig(
        wav2vec2_model_path=args.model,
        vad_model_path=args.vad,
        vocab_path=args.vocab
    )

    exp = Wav2Vec2CTCExperiment(config)
    if not exp.initialize():
        print("Falha na inicialização")
        return 1

    print(f"\nModo de inferência: {exp.inference_mode.value}")

    if args.realtime:
        predictions = exp.run_realtime(args.lyrics, args.duration)
        result_data = {"predictions": predictions, "inference_mode": exp.inference_mode.value}
    else:
        result = exp.process_audio_file(args.audio, args.lyrics)
        predictions = result["predictions"]
        result_data = result

    # Salvar resultados
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump({
            "experiment": "A",
            "config": asdict(config),
            "inference_mode": exp.inference_mode.value,
            "result": result_data,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        }, f, indent=2, default=str)

    print(f"Resultados salvos em: {args.output}")
    return 0


if __name__ == "__main__":
    import sys
    from dataclasses import asdict
    sys.exit(run_experiment_a_cli())