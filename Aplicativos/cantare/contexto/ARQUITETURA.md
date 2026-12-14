# ARQUITETURA.md — Cantare

## Estado Atual

**PoC implementada (Etapa 3 em andamento).** Arquitetura validada em `docs/PESQUISA-TECNICA.md`. Estrutura experimental `poc/` criada com 3 experimentos. Decisões DEC-009 a DEC-014 aprovadas.

---

## Decisões de Alto Nível — Confirmadas

### 1. Plataforma Inicial

| Opção | Vantagens | Desvantagens | Status |
|-------|-----------|--------------|--------|
| **Android nativo (Kotlin + C++ JNI)** | Acesso direto AAudio/Oboe, thread áudio priority, JNI zero-overhead, NNAPI/GPU delegate, whisper.cpp/NeMo-Speech.cpp prontos | Apenas Android | ✅ **DEC-009 APROVADA** |
| iOS nativo (Swift) | AudioToolbox/Core ML, performance | Requer Mac, apenas iOS | ⏳ Futuro |
| Flutter (Dart + FFI) | Single codebase, AOT, `dart:ffi` para C++ | Thread áudio real-time menos controle | 🔄 Alternativa |
| React Native | JS/TS, CodePush | Bridge/JSI overhead, áudio low-level complexo | 🚫 Não recomendado |
| Kotlin Multiplatform | Compartilha lógica, UI nativa | Ecossistema áudio/ML imaturo | ⏳ Observar |

**Critério decisivo:** Pipeline áudio (captura → processamento → inferência) com menor latência e maior confiabilidade offline.

---

### 2. Processamento de Áudio Local

| Abordagem | Descrição | Considerações | Status |
|-----------|-----------|---------------|--------|
| **Pipeline nativo C++ (JNI)** | whisper.cpp / NeMo-Speech.cpp + DSP próprio + FA custom | Máximo controle, performance, portabilidade | ✅ **DEC-009, DEC-012** |
| **TFLite / MediaPipe / ONNX Runtime** | Inferência modelos ML no dispositivo | Tamanho modelo, latência, ops áudio limitadas | 🔄 Fallback |
| **DSP próprio (Apache-2.0)** | Onset, pitch, MFCC, DTW — reimplementado | Zero risco AGPL, controle total, <500 LOC | ✅ **DEC-014** |
| **Híbrido: DSP + ML leve** | Onset/pitch (DSP) + embedding (wav2vec2) + FA/DTW | Melhor equilíbrio precisão/latência/tamanho | ✅ **Arquitetura PoC** |

**Requisito:** Processamento 100% no dispositivo, sem rede (DEC-006).

---

### 3. Reconhecimento / Alinhamento Vocal

| Abordagem | Descrição | Exemplos / Referências | Adequação Cantare |
|-----------|-----------|------------------------|-------------------|
| **Forced Alignment (FA) guiado por letra** | Alinha letra conhecida (importada) ao áudio → timestamps por token | wav2vec2 CTC + Viterbi, WhisperX, MFA | ✅ **DEC-010 PRIMÁRIA** |
| **ASR Streaming Nativo** | FastConformer-RNNT com cache → tokens incrementais | Nemotron 3.5 ASR Streaming 0.6B | 🥈 **DEC-011 SECUNDÁRIA** |
| **ASR cantado end-to-end** | Modelo único áudio → texto/posição | Whisper adaptado, Singing Whisper | 🚫 Não — WER alto em canto |
| **Pitch/Note Tracking + DTW** | Extrai melodia (YIN) → DTW com template | CREPE, Essentia, YIN próprio | 🔄 **Experimento C** |
| **Keyword/Phrase Spotting** | Detecta frases-chave da letra | Vosk, custom | 🔄 Auxiliar |

**Restrição (DEC-007):** Letra conhecida previamente → **Forced Alignment / Lyric-Guided Alignment** é abordagem correta.

---

### 4. Alinhamento entre Áudio e Letras — Técnicas na PoC

| Técnica | Implementação | Experimento | Status |
|---------|---------------|-------------|--------|
| **wav2vec2 CTC + Viterbi FA** | Logits CTC → Viterbi com lexicon fixo (letra) | **Experimento A** | ✅ Implementado |
| **Nemotron Streaming RNNT** | FastConformer-RNNT cache-aware → tokens streaming | **Experimento B** | ✅ Implementado (wrapper) |
| **DSP + DTW + FA Fallback** | Onset/YIN/MFCC → DTW → FA se confidence baixo | **Experimento C** | ✅ Implementado |
| **Whisper + wav2vec2 Alignment** | Whisper transcreve → wav2vec2 alinha fonemas | Desktop PoC apenas | 🔄 Referência |

---

### 5. Processamento em Tempo Real — Arquitetura Streaming

| Arquitetura | Implementação | Latência Alvo | Status |
|-------------|---------------|---------------|--------|
| **Thread áudio dedicada (AAudio/Oboe)** | Captura → buffer circular lock-free → inferência → callback UI | **< 50ms (áudio)** | ✅ **DEC-012** |
| **Buffer circular lock-free** | Escrita não-bloqueante, leitura por chunks stride | Overlap 0.4s / 1.6s | ✅ Implementado |
| **Worker dedicado VAD/Inferência** | Thread separada para Silero VAD + ONNX/GGUF | < 200ms total | ✅ Implementado |
| **Nemotron Cache-Aware Streaming** | FastConformer-RNNT + cache atenção → chunks 80–1120ms | 80–1120ms configurável | 🥈 Wrapper pronto |

**Requisito:** Latência < 200ms fim-a-fim (meta ideal < 100ms). PoC mínimo: < 500ms.

---

### 6. Funcionamento Offline

| Aspecto | Solução Escolhida |
|---------|-------------------|
| **Modelos** | GGUF quantizados (Nemotron q4_0 ~400MB) + ONNX INT8 (wav2vec2 ~50MB) + Silero VAD (1MB) em `assets/models/` |
| **Dados** | Room/SQLite local, zero sync obrigatório |
| **Atualizações modelo** | Opcional: download background (Wi-Fi) → verifica SHA-256 → fallback versão embutida |
| **Logs/Telemetria** | Local only; exportação manual; opt-in agregado (crashes, latência média) |

---

### 7. Estrutura de Módulos — Implementada na PoC

```
poc/
├── audio/
│   ├── capture/
│   │   └── audio_capture.py      # Desktop (sounddevice) + Android stub
│   └── preprocessing/
│       └── audio_capture.py      # AudioPreprocessor, VADProcessor
├── alignment/
│   ├── forced_aligner/
│   │   └── viterbi_aligner.py    # ViterbiAligner, LexiconConverter
│   ├── nemotron_wrapper/
│   │   └── experiment_b.py       # NemotronStreamingExperiment
│   └── dtw_fallback/
│       └── dsp_utils.py          # Onset, YIN Pitch, MFCC, DTW
├── experiments/
│   ├── wav2vec2_ctc/
│   │   └── experiment_a.py       # Wav2Vec2CTCExperiment
│   ├── nemotron_streaming/
│   │   └── experiment_b.py       # NemotronStreamingExperiment
│   └── hybrid/
│       └── experiment_c.py       # HybridExperiment
├── evaluation/
│   ├── metrics.py                # ExperimentMetrics, MetricsCalculator
│   └── test_runner.py            # TestRunner orchestration
├── datasets/
│   ├── synthetic_lyrics/         # 7 músicas teste (.txt)
│   └── ground_truth/             # 7 JSONs com timestamps
├── download_models.py            # Baixador de modelos (HF, GitHub)
├── run_all_experiments.py        # Runner principal
└── requirements.txt              # Dependências Python
```

**Arquitetura Android (Futura - Pós-PoC Go):**

```
app/
├── src/main/
│   ├── cpp/                    # Core C++ (JNI)
│   │   ├── audio_capture.cpp   # AAudio/Oboe thread alta prioridade
│   │   ├── circular_buffer.hpp # Lock-free ring buffer
│   │   ├── vad.cpp             # Silero VAD ONNX
│   │   ├── preprocessing.hpp   # Resample, gain, denoise
│   │   ├── alignment_engine.cpp # FA/DTW/streaming logic
│   │   ├── model_inference.cpp # whisper.cpp / nemo-speech.cpp wrapper
│   │   └── jni_bridge.cpp      # JNI bindings
│   ├── java/com/cantare/
│   │   ├── AudioManager.kt     # Lifecycle, permissions
│   │   ├── AlignmentService.kt # Foreground service
│   │   └── PresentationView.kt # UI thread communication
│   └── assets/models/          # GGUF/TFLite models
```

---

## Critérios de Avaliação para Decisão Final (Pós-PoC)

| Critério | Peso | Como Medir na PoC | Limiar Go/No-Go |
|----------|------|-------------------|-----------------|
| **Latência fim-a-fim** | Crítico | Timestamp áudio → timestamp posição UI | < 500ms (mín) / < 200ms (ideal) |
| **Precisão posição na letra** | Crítico | % linhas corretas vs ground truth anotado | > 70% (mín) / > 90% (ideal) |
| **Funcionamento offline** | Obrigatório | Teste modo avião + sem Wi-Fi | Funciona 100% |
| **Tamanho binário + modelos** | Alto | `apkanalyzer` / `du -sh assets/models/` | < 150MB total |
| **Consumo bateria/CPU** | Alto | `adb shell dumpsys batterystats` / `cpuinfo` 1h | < 50% CPU / < 20% bat/h |
| **Robustez ruído (SNR 10dB)** | Alto | Testes com backing track mixado | > 60% precisão |
| **Detecção repetição/retorno** | Médio | Recall em ground truth com marcadores | > 50% recall |
| **Complexidade manutenção** | Médio | Estimativa linhas código C++/Kotlin | < 15k LOC core |
| **Time-to-MVP** | Médio | Cronograma realista pós-PoC | < 6 meses |

---

## Tecnologias na PoC (Ordem de Prioridade)

### 🥇 **Experimento A — Primário: wav2vec2 CTC + Forced Alignment (Viterbi)**
- **Modelos:** `wav2vec2-base-pt.onnx` (ONNX INT8 ~50MB) + `silero-vad.onnx` (1MB)
- **Pipeline:** Áudio → VAD (Silero) → Chunks 1.6s (overlap 0.4s) → wav2vec2 ONNX → Logits CTC → Viterbi Aligner → Timestamps por token
- **Vantagens:** Menor tamanho, FA preciso com letra conhecida, ONNX roda Android via NNAPI, ecossistema maduro
- **Riscos:** wav2vec2 FA PT-BR precisa validação; modelo base pode não generalizar bem para canto

### 🥈 **Experimento B — Secundário: Nemotron 3.5 ASR Streaming 0.6B**
- **Modelo:** `nemotron-3.5-asr-streaming-0.6b.q4_0.gguf` (~400MB) via NeMo-Speech.cpp
- **Pipeline:** Áudio → Nemotron Streaming (chunks 160ms cache-aware) → Tokens RNRT + timestamps
- **Vantagens:** Streaming nativo, PT-BR pronto, arquitetura feita para baixa latência, NeMo-Speech.cpp C++
- **Riscos:** Modelo maior, não validado em canto, RNRT pode alucinar em silêncio/ruído

### 🥉 **Experimento C — Híbrido: DSP Próprio + DTW + FA Fallback**
- **Componentes:** YIN Pitch (próprio) + Onset Detection (próprio) + MFCC + DTW (cosine) → FA se confidence < 0.6
- **Licença:** DSP próprio Apache-2.0 (sem Essentia AGPLv3) — **DEC-014**
- **Uso:** Robustez a fermata, rubato, ruído; FA fallback para precisão lexical
- **Vantagens:** Zero risco jurídico, controle total DSP, robusto a variações musicais

---

## Próximos Passos (Pós-PoC Go)

1. **Gravar dataset real** — 10 gravações cantora PT-BR com ground truth JSON (1 semana)
2. **Build Android JNI** — whisper.cpp + wav2vec2 ONNX + VAD, medir em device real (2 semanas)
3. **Decisão Go/No-Go final** — Registrar em DECISOES.md, iniciar Etapa 4 (Desenvolvimento App)
4. **Configurar CI/CD** — GitHub Actions (lint, test, assembleDebug)
5. **Iniciar Etapa 4** — Desenvolvimento App Android nativo