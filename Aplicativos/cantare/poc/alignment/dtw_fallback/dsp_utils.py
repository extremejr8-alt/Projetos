"""
Utilitários DSP próprios para o experimento híbrido (Experimento C).

Implementação própria de:
- Onset Detection (detecção de início de notas/sílabas)
- Pitch Tracking via YIN (estimativa de frequência fundamental)
- MFCC (coeficientes cepstrais de frequência mel)
- DTW (Dynamic Time Warping) para alinhamento de sequências

Tudo implementado em Python/NumPy puro, sem dependências AGPL (Essentia).
Licença: Apache-2.0 (compatível com o projeto Cantare).
"""

import numpy as np
from typing import List, Tuple, Optional
from dataclasses import dataclass
import math


@dataclass
class OnsetResult:
    """Resultado de detecção de onset."""
    onset_frames: np.ndarray      # Frames onde onsets foram detectados
    onset_times_ms: np.ndarray    # Tempos em ms
    strength: np.ndarray          # Força do onset (0-1)


@dataclass
class PitchResult:
    """Resultado de pitch tracking."""
    f0_hz: np.ndarray             # Frequência fundamental por frame (Hz)
    confidence: np.ndarray        # Confiança por frame (0-1)
    voiced: np.ndarray            # Boolean: frame é vozeado


@dataclass
class DTWResult:
    """Resultado de DTW."""
    path: List[Tuple[int, int]]   # Caminho de alinhamento (idx_seq1, idx_seq2)
    distance: float               # Distância total normalizada
    cost_matrix: np.ndarray       # Matriz de custo completa


# ============================================================
# ONSET DETECTION
# ============================================================

def detect_onsets(signal: np.ndarray,
                  sr: int = 16000,
                  hop_length: int = 512,
                  threshold: float = 0.3,
                  min_distance_ms: float = 50.0) -> OnsetResult:
    """
    Detecção de onset baseada em energia espectral (Spectral Flux).
    
    Implementação simplificada do algoritmo de Bello et al. (2005).
    """
    # STFT
    n_fft = 2048
    window = np.hanning(n_fft)
    
    # Calcular magnitude espectral
    n_frames = 1 + (len(signal) - n_fft) // hop_length
    spec = np.zeros((n_frames, n_fft // 2 + 1), dtype=np.float32)
    
    for i in range(n_frames):
        start = i * hop_length
        end = start + n_fft
        if end <= len(signal):
            frame = signal[start:end] * window
            spec[i] = np.abs(np.fft.rfft(frame))
    
    # Spectral Flux (diferença de magnitude entre frames consecutivos)
    flux = np.zeros(n_frames)
    flux[1:] = np.sum(np.maximum(0, spec[1:] - spec[:-1]), axis=1)
    
    # Normalizar
    if np.max(flux) > 0:
        flux = flux / np.max(flux)
    
    # Peak picking
    min_distance_frames = int(min_distance_ms * sr / 1000 / hop_length)
    onset_frames = []
    
    for i in range(1, n_frames - 1):
        if flux[i] > threshold and flux[i] > flux[i-1] and flux[i] > flux[i+1]:
            if not onset_frames or (i - onset_frames[-1]) >= min_distance_frames:
                onset_frames.append(i)
    
    onset_frames = np.array(onset_frames, dtype=int)
    onset_times_ms = onset_frames * hop_length * 1000 / sr
    strength = flux[onset_frames] if len(onset_frames) > 0 else np.array([])
    
    return OnsetResult(onset_frames, onset_times_ms, strength)


def detect_onsets_complex(signal: np.ndarray,
                          sr: int = 16000,
                          hop_length: int = 512) -> OnsetResult:
    """
    Detecção de onset usando domínio complexo (phase + magnitude).
    Mais robusto para sinais vocais.
    """
    n_fft = 2048
    window = np.hanning(n_fft)
    
    n_frames = 1 + (len(signal) - n_fft) // hop_length
    stft = np.zeros((n_frames, n_fft // 2 + 1), dtype=np.complex64)
    
    for i in range(n_frames):
        start = i * hop_length
        end = start + n_fft
        if end <= len(signal):
            frame = signal[start:end] * window
            stft[i] = np.fft.rfft(frame)
    
    # Phase deviation + magnitude (Complex Domain Onset Detection)
    magnitude = np.abs(stft)
    phase = np.angle(stft)
    
    # Predicted phase (linear extrapolation)
    phase_diff = np.diff(phase, axis=0, prepend=phase[0:1])
    # Unwrap
    phase_diff = np.unwrap(phase_diff, axis=0)
    
    # Expected phase based on frequency bins
    freqs = np.fft.rfftfreq(n_fft, 1/sr)
    expected_phase_diff = 2 * np.pi * freqs * hop_length / sr
    
    # Phase deviation
    phase_dev = np.abs(phase_diff - expected_phase_diff)
    phase_dev = np.minimum(phase_dev, 2*np.pi - phase_dev)  # Wrap
    
    # Combine magnitude change + phase deviation
    mag_flux = np.sum(np.maximum(0, magnitude[1:] - magnitude[:-1]), axis=1)
    phase_flux = np.sum(phase_dev[1:], axis=1)
    
    # Normalize and combine
    if np.max(mag_flux) > 0:
        mag_flux = mag_flux / np.max(mag_flux)
    if np.max(phase_flux) > 0:
        phase_flux = phase_flux / np.max(phase_flux)
    
    combined_flux = 0.5 * mag_flux + 0.5 * phase_flux
    
    # Peak picking
    threshold = 0.25
    min_distance_frames = int(50 * sr / 1000 / hop_length)
    onset_frames = []
    
    for i in range(1, len(combined_flux) - 1):
        if (combined_flux[i] > threshold and 
            combined_flux[i] > combined_flux[i-1] and 
            combined_flux[i] > combined_flux[i+1]):
            if not onset_frames or (i - onset_frames[-1]) >= min_distance_frames:
                onset_frames.append(i)
    
    onset_frames = np.array(onset_frames, dtype=int)
    onset_times_ms = onset_frames * hop_length * 1000 / sr
    strength = combined_flux[onset_frames] if len(onset_frames) > 0 else np.array([])
    
    return OnsetResult(onset_frames, onset_times_ms, strength)


# ============================================================
# PITCH TRACKING (YIN Algorithm)
# ============================================================

def yin_pitch(signal: np.ndarray,
              sr: int = 16000,
              hop_length: int = 512,
              fmin: float = 50.0,
              fmax: float = 1000.0,
              threshold: float = 0.1) -> PitchResult:
    """
    Implementação simplificada do algoritmo YIN para estimativa de F0.
    
    Referência: de Cheveigné & Kawahara (2002) - "YIN, a fundamental frequency estimator"
    """
    n_fft = 2048
    window = np.hanning(n_fft)
    frame_length = n_fft
    
    n_frames = 1 + (len(signal) - frame_length) // hop_length
    f0_hz = np.zeros(n_frames)
    confidence = np.zeros(n_frames)
    voiced = np.zeros(n_frames, dtype=bool)
    
    # Pré-calcular tau range
    tau_min = int(sr / fmax)
    tau_max = int(sr / fmin)
    
    for i in range(n_frames):
        start = i * hop_length
        end = start + frame_length
        if end > len(signal):
            break
            
        frame = signal[start:end] * np.hanning(frame_length)
        
        # Diferença quadrática cumulativa (CMNDF)
        cmndf = np.zeros(tau_max - tau_min + 1)
        
        for tau in range(tau_min, tau_max + 1):
            if tau < len(frame):
                diff = frame[:-tau] - frame[tau:]
                cmndf[tau - tau_min] = np.sum(diff * diff)
        
        # Normalização cumulativa
        cmndf_norm = np.zeros_like(cmndf)
        cmndf_norm[0] = 1
        cumsum = np.cumsum(cmndf[1:])
        cmndf_norm[1:] = cmndf[1:] * np.arange(1, len(cmndf)) / (cumsum + 1e-10)
        
        # Encontrar mínimo abaixo do threshold
        min_idx = np.argmin(cmndf_norm)
        min_val = cmndf_norm[min_idx]
        
        if min_val < threshold and (min_idx + tau_min) > 0:
            # Interpolação parabólica para precisão sub-amostra
            if min_idx > 0 and min_idx < len(cmndf_norm) - 1:
                y1, y2, y3 = cmndf_norm[min_idx-1], cmndf_norm[min_idx], cmndf_norm[min_idx+1]
                denom = 2 * (y1 - 2*y2 + y3)
                if abs(denom) > 1e-10:
                    offset = (y1 - y3) / denom
                    tau_est = tau_min + min_idx + offset
                else:
                    tau_est = tau_min + min_idx
            else:
                tau_est = tau_min + min_idx
            
            f0 = sr / tau_est
            f0_hz[i] = f0
            confidence[i] = 1.0 - min_val
            voiced[i] = (min_val < threshold) and (fmin <= f0 <= fmax)
        else:
            f0_hz[i] = 0
            confidence[i] = 0
            voiced[i] = False
    
    return PitchResult(f0_hz, confidence, voiced)


# ============================================================
# MFCC
# ============================================================

def compute_mfcc(signal: np.ndarray,
                 sr: int = 16000,
                 hop_length: int = 512,
                 n_mfcc: int = 13,
                 n_fft: int = 2048,
                 n_mels: int = 40) -> np.ndarray:
    """
    Computa MFCCs (Mel-Frequency Cepstral Coefficients).
    """
    # STFT magnitude
    window = np.hanning(n_fft)
    n_frames = 1 + (len(signal) - n_fft) // hop_length
    
    mag_spec = np.zeros((n_frames, n_fft // 2 + 1))
    for i in range(n_frames):
        start = i * hop_length
        end = start + n_fft
        if end <= len(signal):
            frame = signal[start:end] * window
            mag_spec[i] = np.abs(np.fft.rfft(frame)) ** 2
    
    # Mel filterbank
    mel_basis = _create_mel_filterbank(sr, n_fft, n_mels)
    mel_spec = np.dot(mag_spec, mel_basis.T)
    
    # Log
    log_mel = np.log(mel_spec + 1e-10)
    
    # DCT
    mfcc = _dct(log_mel, n_mfcc)
    
    return mfcc  # (n_frames, n_mfcc)


def _create_mel_filterbank(sr: int, n_fft: int, n_mels: int) -> np.ndarray:
    """Cria banco de filtros Mel."""
    # Frequências em Hz
    f_min = 0
    f_max = sr / 2
    
    # Converter para escala Mel
    mel_min = 2595 * np.log10(1 + f_min / 700)
    mel_max = 2595 * np.log10(1 + f_max / 700)
    
    # Pontos Mel igualmente espaçados
    mel_points = np.linspace(mel_min, mel_max, n_mels + 2)
    hz_points = 700 * (10**(mel_points / 2595) - 1)
    bin_points = np.floor((n_fft + 1) * hz_points / sr).astype(int)
    
    # Filtros triangulares
    fbank = np.zeros((n_mels, n_fft // 2 + 1))
    for m in range(1, n_mels + 1):
        f_m_minus = bin_points[m - 1]
        f_m = bin_points[m]
        f_m_plus = bin_points[m + 1]
        
        for k in range(f_m_minus, f_m):
            fbank[m - 1, k] = (k - f_m_minus) / (f_m - f_m_minus)
        for k in range(f_m, f_m_plus):
            fbank[m - 1, k] = (f_m_plus - k) / (f_m_plus - f_m)
    
    return fbank


def _dct(x: np.ndarray, n_coeffs: int) -> np.ndarray:
    """Discrete Cosine Transform tipo II."""
    n_frames, n_mels = x.shape
    n = n_mels
    coeffs = np.zeros((n_frames, n_coeffs))
    
    for k in range(n_coeffs):
        for n in range(n):
            coeffs[:, k] += x[:, n] * np.cos(np.pi * k * (n + 0.5) / n)
        coeffs[:, k] *= np.sqrt(2.0 / n)
        if k == 0:
            coeffs[:, k] /= np.sqrt(2)
    
    return coeffs


# ============================================================
# DYNAMIC TIME WARPING (DTW)
# ============================================================

def dtw_distance(seq1: np.ndarray,
                 seq2: np.ndarray,
                 distance_metric: str = "euclidean") -> DTWResult:
    """
    Dynamic Time Warping para alinhamento de duas sequências de features.
    
    Args:
        seq1: (N1, D) - primeira sequência
        seq2: (N2, D) - segunda sequência
        distance_metric: "euclidean", "cosine", "manhattan"
        
    Returns:
        DTWResult com caminho, distância e matriz de custo
    """
    N1, D1 = seq1.shape
    N2, D2 = seq2.shape
    assert D1 == D2, "Dimensões de features devem ser iguais"
    
    # Matriz de custo local
    if distance_metric == "euclidean":
        local_cost = np.zeros((N1, N2))
        for i in range(N1):
            for j in range(N2):
                local_cost[i, j] = np.sqrt(np.sum((seq1[i] - seq2[j]) ** 2))
    elif distance_metric == "cosine":
        # Normalizar para cosseno
        norm1 = np.linalg.norm(seq1, axis=1, keepdims=True) + 1e-10
        norm2 = np.linalg.norm(seq2, axis=1, keepdims=True).T + 1e-10
        sim = np.dot(seq1, seq2.T) / (norm1 * norm2)
        local_cost = 1 - sim
    elif distance_metric == "manhattan":
        local_cost = np.zeros((N1, N2))
        for i in range(N1):
            for j in range(N2):
                local_cost[i, j] = np.sum(np.abs(seq1[i] - seq2[j]))
    else:
        raise ValueError(f"Métrica desconhecida: {distance_metric}")
    
    # DP para DTW
    dtw_cost = np.full((N1 + 1, N2 + 1), np.inf)
    dtw_cost[0, 0] = 0
    
    # Backpointers
    backtrack = np.zeros((N1 + 1, N2 + 1, 2), dtype=int)
    
    for i in range(1, N1 + 1):
        for j in range(1, N2 + 1):
            # Três movimentos possíveis: diagonal, cima, esquerda
            costs = [
                dtw_cost[i-1, j-1],  # diagonal
                dtw_cost[i-1, j],    # cima
                dtw_cost[i, j-1]     # esquerda
            ]
            min_idx = np.argmin(costs)
            dtw_cost[i, j] = local_cost[i-1, j-1] + costs[min_idx]
            
            if min_idx == 0:
                backtrack[i, j] = [i-1, j-1]
            elif min_idx == 1:
                backtrack[i, j] = [i-1, j]
            else:
                backtrack[i, j] = [i, j-1]
    
    # Backtrack para encontrar caminho
    path = []
    i, j = N1, N2
    while i > 0 and j > 0:
        path.append((i-1, j-1))
        i, j = backtrack[i, j]
    
    path.reverse()
    
    # Distância normalizada pelo comprimento do caminho
    path_length = len(path)
    total_distance = dtw_cost[N1, N2] / path_length if path_length > 0 else np.inf
    
    return DTWResult(
        path=path,
        distance=total_distance,
        cost_matrix=local_cost
    )


def dtw_align_with_lyrics(audio_features: np.ndarray,
                          lyrics_features: np.ndarray,
                          lyrics_line_boundaries: List[int]) -> List[Tuple[int, int, float]]:
    """
    Alinha features de áudio a features de letra (ex: MFCC vs embeddings de texto)
    e mapeia para linhas da letra.
    
    Args:
        audio_features: (T, D) - features do áudio (MFCC, pitch, etc.)
        lyrics_features: (L, D) - features da letra (embeddings, one-hot, etc.)
        lyrics_line_boundaries: índices onde cada linha começa em lyrics_features
        
    Returns:
        Lista de (linha_idx, frame_audio_idx, confidence)
    """
    dtw_result = dtw_distance(audio_features, lyrics_features)
    
    # Mapear cada frame de áudio para linha da letra
    alignments = []
    for audio_idx, lyric_idx in dtw_result.path:
        # Encontrar qual linha da letra corresponde a lyric_idx
        line_idx = 0
        for i, boundary in enumerate(lyrics_line_boundaries):
            if lyric_idx < boundary:
                line_idx = i
                break
        else:
            line_idx = len(lyrics_line_boundaries) - 1
        
        # Confiança baseada no custo local (inverso)
        cost = dtw_result.cost_matrix[audio_idx, lyric_idx]
        confidence = 1.0 / (1.0 + cost)
        
        alignments.append((line_idx, audio_idx, confidence))
    
    return alignments


# ============================================================
# UTILITÁRIOS DE ÁUDIO
# ============================================================

def resample(signal: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    """Resample simples usando interpolação linear."""
    if orig_sr == target_sr:
        return signal
    ratio = target_sr / orig_sr
    new_length = int(len(signal) * ratio)
    return np.interp(
        np.linspace(0, len(signal), new_length),
        np.arange(len(signal)),
        signal
    )


def normalize_audio(signal: np.ndarray, target_rms: float = 0.1) -> np.ndarray:
    """Normaliza áudio para RMS alvo."""
    rms = np.sqrt(np.mean(signal ** 2))
    if rms > 0:
        return signal * (target_rms / rms)
    return signal


def frame_signal(signal: np.ndarray, frame_length: int, hop_length: int) -> np.ndarray:
    """Enquadra sinal em frames sobrepostos."""
    n_frames = 1 + (len(signal) - frame_length) // hop_length
    frames = np.zeros((n_frames, frame_length))
    for i in range(n_frames):
        start = i * hop_length
        end = start + frame_length
        if end <= len(signal):
            frames[i] = signal[start:end]
    return frames


# ============================================================
# TESTE RÁPIDO
# ============================================================

if __name__ == "__main__":
    print("DSP Utils carregado.")
    print("Funções disponíveis:")
    print("  Onset: detect_onsets(), detect_onsets_complex()")
    print("  Pitch: yin_pitch()")
    print("  MFCC: compute_mfcc()")
    print("  DTW: dtw_distance(), dtw_align_with_lyrics()")
    print("  Audio: resample(), normalize_audio(), frame_signal()")
    
    # Teste rápido com sinal sintético
    sr = 16000
    t = np.arange(sr) / sr
    signal = 0.5 * np.sin(2 * np.pi * 440 * t)  # 440Hz por 1s
    
    # Testar pitch
    pitch = yin_pitch(signal, sr=sr, hop_length=512)
    print(f"\nTeste pitch: F0 médio vozeado = {np.mean(pitch.f0_hz[pitch.voiced]):.1f}Hz")
    
    # Testar onset
    onset = detect_onsets(signal, sr=sr)
    print(f"Teste onset: {len(onset.onset_frames)} onsets detectados")
    
    # Testar MFCC
    mfcc = compute_mfcc(signal, sr=sr)
    print(f"Teste MFCC: shape = {mfcc.shape}")
    
    # Testar DTW
    seq1 = np.random.randn(100, 13)
    seq2 = np.random.randn(120, 13)
    dtw = dtw_distance(seq1, seq2)
    print(f"Teste DTW: distância = {dtw.distance:.3f}, caminho = {len(dtw.path)}")