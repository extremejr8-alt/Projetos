"""
Módulo de captura de áudio para PoC Cantare.

Suporta:
- Desktop (Python): sounddevice, pyaudio
- Android (C++ JNI): Oboe/AAudio (implementação separada em C++)

Interface unificada para captura contínua com buffer circular.
"""

import numpy as np
import threading
import time
from typing import Optional, Callable, List
from dataclasses import dataclass
from collections import deque
import queue


@dataclass
class AudioConfig:
    """Configuração de captura de áudio."""
    sample_rate: int = 16000
    channels: int = 1
    dtype: str = 'float32'
    block_size: int = 512  # frames por callback
    buffer_duration_sec: float = 5.0  # buffer circular


@dataclass
class AudioChunk:
    """Chunk de áudio capturado."""
    data: np.ndarray              # (n_samples, channels)
    timestamp_ms: float           # Timestamp de captura (monotonic)
    sample_rate: int
    channels: int


class CircularAudioBuffer:
    """
    Buffer circular thread-safe para áudio contínuo.
    Otimizado para baixa latência: escrita não-bloqueante, leitura por chunks.
    """
    
    def __init__(self, capacity_samples: int, channels: int = 1, dtype=np.float32):
        self.capacity = capacity_samples
        self.channels = channels
        self.dtype = dtype
        self.buffer = np.zeros((capacity_samples, channels), dtype=dtype)
        self.write_pos = 0
        self.read_pos = 0
        self.frames_available = 0
        self.lock = threading.Lock()
        self._overrun_count = 0

    def write(self, data: np.ndarray) -> bool:
        """
        Escreve dados no buffer. Retorna False se overrun (buffer cheio).
        Thread-safe.
        """
        n_samples = len(data)
        if n_samples > self.capacity:
            # Dado maior que buffer - truncar
            data = data[-self.capacity:]
            n_samples = self.capacity

        with self.lock:
            if self.frames_available + n_samples > self.capacity:
                # Overrun - avançar read_pos para abrir espaço
                self._overrun_count += 1
                self.read_pos = (self.read_pos + n_samples) % self.capacity
                self.frames_available = self.capacity - n_samples

            # Escrita circular
            end_pos = self.write_pos + n_samples
            if end_pos <= self.capacity:
                self.buffer[self.write_pos:end_pos] = data
            else:
                first_part = self.capacity - self.write_pos
                self.buffer[self.write_pos:] = data[:first_part]
                self.buffer[:n_samples - first_part] = data[first_part:]

            self.write_pos = end_pos % self.capacity
            self.frames_available += n_samples
            return True

    def read(self, n_samples: int) -> Optional[np.ndarray]:
        """
        Lê n_samples do buffer. Retorna None se não há dados suficientes.
        Thread-safe.
        """
        with self.lock:
            if self.frames_available < n_samples:
                return None

            end_pos = self.read_pos + n_samples
            if end_pos <= self.capacity:
                data = self.buffer[self.read_pos:end_pos].copy()
            else:
                first_part = self.capacity - self.read_pos
                data = np.vstack([
                    self.buffer[self.read_pos:],
                    self.buffer[:n_samples - first_part]
                ])

            self.read_pos = end_pos % self.capacity
            self.frames_available -= n_samples
            return data

    def peek(self, n_samples: int) -> Optional[np.ndarray]:
        """Lê sem remover do buffer."""
        with self.lock:
            if self.frames_available < n_samples:
                return None

            end_pos = self.read_pos + n_samples
            if end_pos <= self.capacity:
                return self.buffer[self.read_pos:end_pos].copy()
            else:
                first_part = self.capacity - self.read_pos
                return np.vstack([
                    self.buffer[self.read_pos:],
                    self.buffer[:n_samples - first_part]
                ])

    def clear(self):
        """Limpa buffer."""
        with self.lock:
            self.read_pos = 0
            self.write_pos = 0
            self.frames_available = 0

    @property
    def available_ms(self, sample_rate: int) -> float:
        """Frames disponíveis em ms."""
        return (self.frames_available / sample_rate) * 1000

    @property
    def overrun_count(self) -> int:
        return self._overrun_count


class DesktopAudioCapture:
    """
    Captura de áudio para desktop usando sounddevice.
    Para Android, usar implementação C++ via JNI (Oboe/AAudio).
    """

    def __init__(self, config: AudioConfig = None):
        self.config = config or AudioConfig()
        self.buffer = CircularAudioBuffer(
            capacity_samples=int(self.config.sample_rate * self.config.buffer_duration_sec),
            channels=self.config.channels,
            dtype=getattr(np, self.config.dtype)
        )
        self.stream = None
        self.is_running = False
        self.callback_queue: queue.Queue = queue.Queue(maxsize=100)
        self._stream = None

    def start(self) -> bool:
        """Inicia captura de áudio."""
        try:
            import sounddevice as sd
        except ImportError:
            print("sounddevice não instalado. Instale: pip install sounddevice")
            return False

        self.is_running = True

        def audio_callback(indata, frames, time_info, status):
            if status:
                print(f"Audio callback status: {status}")
            if self.is_running:
                # Copiar dados para evitar problemas de referência
                chunk_data = indata.copy()
                timestamp = time.monotonic() * 1000  # ms
                try:
                    self.callback_queue.put_nowait((chunk_data, timestamp))
                except queue.Full:
                    pass  # Drop se fila cheia

            # Escrever no buffer circular
            self.buffer.write(chunk_data)

        self._stream = sd.InputStream(
            samplerate=self.config.sample_rate,
            channels=self.config.channels,
            dtype=self.config.dtype,
            blocksize=self.config.block_size,
            callback=audio_callback
        )
        self._stream.start()
        return True

    def stop(self):
        """Para captura."""
        self.is_running = False
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def read_chunk(self, n_samples: int) -> Optional[AudioChunk]:
        """Lê chunk do buffer circular."""
        data = self.buffer.read(n_samples)
        if data is None:
            return None

        return AudioChunk(
            data=data,
            timestamp_ms=time.monotonic() * 1000,
            sample_rate=self.config.sample_rate,
            channels=self.config.channels
        )

    def get_callback_chunk(self, timeout: float = 0.1) -> Optional[Tuple[np.ndarray, float]]:
        """Pega chunk da fila de callback (para processamento em thread separada)."""
        try:
            return self.callback_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    @property
    def latency_ms(self) -> float:
        """Latência estimada do buffer em ms."""
        return self.buffer.available_ms(self.config.sample_rate)


class AudioPreprocessor:
    """
    Pré-processamento de áudio para pipeline de alinhamento.
    """

    def __init__(self, target_sr: int = 16000):
        self.target_sr = target_sr

    def process(self, chunk: AudioChunk) -> np.ndarray:
        """Processa chunk de áudio: resample, normalize, mono."""
        audio = chunk.data

        # Converter para mono se estéreo
        if audio.shape[1] > 1:
            audio = np.mean(audio, axis=1, keepdims=True)

        # Resample se necessário
        if chunk.sample_rate != self.target_sr:
            audio = self._resample(audio, chunk.sample_rate, self.target_sr)

        # Normalizar RMS
        audio = self._normalize_rms(audio)

        return audio.squeeze()  # (n_samples,)

    def _resample(self, audio: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
        """Resample simples via interpolação."""
        if orig_sr == target_sr:
            return audio

        ratio = target_sr / orig_sr
        n_channels = audio.shape[1]
        resampled = np.zeros((int(audio.shape[0] * ratio), n_channels), dtype=audio.dtype)

        for ch in range(n_channels):
            resampled[:, ch] = np.interp(
                np.linspace(0, audio.shape[0], resampled.shape[0]),
                np.arange(audio.shape[0]),
                audio[:, ch]
            )
        return resampled

    def _normalize_rms(self, audio: np.ndarray, target_rms: float = 0.1) -> np.ndarray:
        """Normaliza para RMS alvo."""
        rms = np.sqrt(np.mean(audio ** 2))
        if rms > 1e-10:
            return audio * (target_rms / rms)
        return audio


class VADProcessor:
    """
    Voice Activity Detection usando Silero VAD (ONNX) ou fallback simples.
    """

    def __init__(self, model_path: str = None, threshold: float = 0.5):
        self.threshold = threshold
        self.model = None
        self.use_silero = False

        if model_path:
            try:
                import onnxruntime as ort
                self.model = ort.InferenceSession(model_path)
                self.use_silero = True
                print(f"Silero VAD carregado: {model_path}")
            except Exception as e:
                print(f"Falha ao carregar Silero VAD: {e}. Usando fallback.")

    def process(self, audio: np.ndarray, sr: int = 16000) -> List[Tuple[float, float]]:
        """
        Detecta segmentos de voz no áudio.
        Retorna lista de (inicio_ms, fim_ms).
        """
        if self.use_silero and self.model:
            return self._silero_vad(audio, sr)
        else:
            return self._energy_vad(audio, sr)

    def _silero_vad(self, audio: np.ndarray, sr: int) -> List[Tuple[float, float]]:
        """VAD usando Silero ONNX."""
        # Silero espera chunks de 512 samples (32ms @ 16kHz)
        chunk_size = 512
        n_chunks = len(audio) // chunk_size
        
        segments = []
        in_speech = False
        speech_start = 0

        for i in range(n_chunks):
            chunk = audio[i * chunk_size:(i + 1) * chunk_size].astype(np.float32)
            if len(chunk) < chunk_size:
                chunk = np.pad(chunk, (0, chunk_size - len(chunk)))

            # Inferência ONNX
            input_data = chunk.reshape(1, 1, -1)
            try:
                prob = self.model.run(None, {'input': input_data})[0][0][0]
            except:
                prob = 0.0

            is_speech = prob > self.threshold

            if is_speech and not in_speech:
                in_speech = True
                speech_start = i * chunk_size * 1000 / 16000
            elif not is_speech and in_speech:
                in_speech = False
                speech_end = i * chunk_size * 1000 / 16000
                if speech_end - speech_start > 100:  # Mínimo 100ms
                    segments.append((speech_start, speech_end))

        if in_speech:
            speech_end = len(audio) * 1000 / sr
            if speech_end - speech_start > 100:
                segments.append((speech_start, speech_end))

        return segments

    def _energy_vad(self, audio: np.ndarray, sr: int, 
                    frame_ms: int = 30, threshold_db: float = -40) -> List[Tuple[float, float]]:
        """VAD simples baseado em energia (fallback)."""
        frame_size = int(sr * frame_ms / 1000)
        hop_size = frame_size // 2
        
        n_frames = (len(audio) - frame_size) // hop_size + 1
        if n_frames <= 0:
            return []

        # Calcular energia por frame
        energy = np.zeros(n_frames)
        for i in range(n_frames):
            start = i * hop_size
            end = start + frame_size
            frame = audio[start:end]
            energy[i] = np.mean(frame ** 2)

        # Converter para dB
        energy_db = 10 * np.log10(energy + 1e-10)
        
        # Threshold adaptativo (percentil 30)
        adaptive_thresh = np.percentile(energy_db, 30)
        threshold = max(adaptive_thresh, threshold_db)

        # Detectar segmentos
        is_speech = energy_db > threshold
        
        segments = []
        in_speech = False
        speech_start = 0

        for i, speech in enumerate(is_speech):
            time_ms = i * hop_size * 1000 / sr
            if speech and not in_speech:
                in_speech = True
                speech_start = time_ms
            elif not speech and in_speech:
                in_speech = False
                if time_ms - speech_start > 100:
                    segments.append((speech_start, time_ms))

        if in_speech:
            time_ms = len(audio) * 1000 / sr
            if time_ms - speech_start > 100:
                segments.append((speech_start, time_ms))

        return segments


# ============================================================
# TESTE RÁPIDO
# ============================================================

if __name__ == "__main__":
    print("Audio Capture module loaded.")
    print("Classes:")
    print("  AudioConfig, AudioChunk")
    print("  CircularAudioBuffer")
    print("  DesktopAudioCapture")
    print("  AudioPreprocessor")
    print("  VADProcessor")
    
    # Teste rápido buffer circular
    print("\nTeste CircularAudioBuffer:")
    buf = CircularAudioBuffer(1000, 1)
    test_data = np.random.randn(100, 1).astype(np.float32)
    buf.write(test_data)
    read_data = buf.read(50)
    print(f"  Escrito: 100, Lido: {len(read_data) if read_data is not None else 0}")
    print(f"  Disponível: {buf.frames_available}")
    
    # Teste VAD fallback
    print("\nTeste VAD Energy Fallback:")
    vad = VADProcessor()
    sr = 16000
    t = np.arange(sr) / sr
    signal = 0.5 * np.sin(2 * np.pi * 440 * t)
    segments = vad._energy_vad(signal, sr)
    print(f"  Segmentos detectados: {len(segments)}")
    for s in segments:
        print(f"    {s[0]:.0f}ms - {s[1]:.0f}ms")