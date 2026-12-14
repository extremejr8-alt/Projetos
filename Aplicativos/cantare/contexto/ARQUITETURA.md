# ARQUITETURA.md — Cantare

## Estado Atual

**Pesquisa técnica concluída (ROADMAP etapa 2).** Arquitetura recomendada baseada em evidências documentadas em `docs/PESQUISA-TECNICA.md`. Nenhuma tecnologia escolhida definitivamente — aguarda validação em Prova de Conceito (etapa 3).

---

## Decisões de Alto Nível — Avaliação Atualizada

### 1. Plataforma Inicial

| Opção | Vantagens | Desvantagens | Status | Avaliação |
|-------|-----------|--------------|--------|-----------|
| **Android nativo (Kotlin + C++ JNI)** | Acesso direto AAudio/Oboe, thread áudio priority, JNI zero-overhead, NNAPI/GPU delegate, whisper.cpp/NeMo-Speech.cpp prontos | Apenas Android | ✅ **Recomendada** | Melhor para pipeline áudio/ML real-time offline |
| iOS nativo (Swift) | AudioToolbox/Core ML, performance | Requer Mac, apenas iOS | ⏳ Futuro | Portar core C++ via Objective-C++ |
| Flutter (Dart + FFI) | Single codebase, AOT, `dart:ffi` para C++ | Thread áudio real-time menos controle, ecossistema áudio/ML menos maduro | 🔄 Alternativa | Viável se multiplataforma prioritário |
| React Native | JS/TS, CodePush | Bridge/JSI overhead, áudio low-level complexo | 🚫 Não recomendado | Latência/overhead inadequados para core |
| Kotlin Multiplatform | Compartilha lógica, UI nativa | Ecossistema áudio/ML imaturo | ⏳ Observar | Reavaliar quando estável |
| Tauri/Rust + WebView | Rust para áudio | Complexidade, maturidade mobile baixa | 🚫 Não recomendado | Overhead WebView inadequado |

**Critério decisivo:** Pipeline áudio (captura → processamento → inferência) com menor latência e maior confiabilidade offline.
**Recomendação:** **Android nativo (Kotlin) + Core C++ via JNI** — controle total de thread áudio, integração direta whisper.cpp/NeMo-Speech.cpp/Essentia, NNAPI/GPU delegate.

---

### 2. Processamento de Áudio Local

| Abordagem | Descrição | Considerações | Status |
|-----------|-----------|---------------|--------|
| **Pipeline nativo C++ (JNI)** | whisper.cpp / NeMo-Speech.cpp + Essentia DSP + FA custom | Máximo controle, performance, portabilidade | ✅ **Escolhida** |
| **TFLite / MediaPipe / ONNX Runtime** | Inferência modelos ML no dispositivo | Tamanho modelo, latência, ops áudio limitadas | 🔄 Fallback |
| **Essentia (C++ DSP/ML)** | Onset, pitch, chroma, MFCC, VAD | AGPLv3 — **cuidado licença**; usar apenas algoritmos DSP via wrapper LGPL ou reimplementar | ⚠️ Parcial |
| **Híbrido: DSP clássico + ML leve** | Onset detection (Essentia) + embedding (wav2vec2) + FA/DTW | Melhor equilíbrio precisão/latência/tamanho | ✅ **Arquitetura recomendada** |

**Requisito:** Processamento 100% no dispositivo, sem rede.

---

### 3. Reconhecimento Automático de Fala Cantada / Alinhamento Língua-Áudio

| Abordagem | Descrição | Exemplos / Referências | Adequação Cantare |
|-----------|-----------|------------------------|-------------------|
| **Forced Alignment (FA) guiado por letra** | Alinha letra conhecida (importada) ao áudio → timestamps por palavra/sílaba | MFA (Kaldi), WhisperX (wav2vec2), FA custom (wav2vec2 CTC + Viterbi) | ✅ **Primária** — aproveita DEC-007 |
| **ASR cantado end-to-end** | Modelo único áudio → texto/posição | Whisper (adaptado), Singing Whisper (community) | 🚫 **Não** — WER alto em canto, alucinações |
| **Pitch/Note Tracking + Lyric Matching** | Extrai melodia (CREPE/pYIN) → DTW com template | CREPE (ICASSP 2018), Essentia PitchMelodia | 🔄 **Complementar** — fallback para melismas |
| **Hybrid: ASR falado + adaptação melódica** | Whisper + regras musicais pós-processamento | WhisperX pipeline | ⚠️ **Limitado** — Whisper não treinado em canto |
| **Keyword/Phrase Spotting** | Detecta frases-chave da letra | Modelos leves (Vosk, custom) | 🔄 **Auxiliar** — confirmação de posição |

**Restrição (DEC-007):** Letra conhecida previamente → **Forced Alignment / Lyric-Guided Alignment** é abordagem correta.

---

### 4. Alinhamento entre Áudio e Letras — Técnicas Comparadas

| Técnica | Funcionamento | Vantagens | Desvantagens | Uso Recomendado |
|---------|---------------|-----------|--------------|-----------------|
| **wav2vec2 CTC + FA (Viterbi)** | Modelo acústico CTC → decode com lexicon fixo (letra) | Preciso, probabilístico, streaming possível | Requer modelo acústico PT-BR | ✅ **Primária** |
| **Whisper + wav2vec2 Alignment (WhisperX)** | Whisper transcreve → wav2vec2 alinha fonemas | SOTA timestamps em fala, multilíngue | Whisper não streaming nativo, GPU para velocidade | 🔄 **Desktop PoC** |
| **DTW (Dynamic Time Warping)** | Alinha features (MFCC/chroma) à sequência esperada | Leve, interpretável, offline | Sensível a ruído, tempo variável | 🔄 **Fallback** |
| **HMM/Viterbi (MFA/Kaldi)** | GMM-HMM/TDNN + lexicon + G2P | Maduro, multi-idioma | Kaldi pesado para mobile | 🚫 **Não mobile** |
| **Attention-based (Whisper cross-attn)** | Attention do decoder como alignment | Integrado no modelo | Modelo grande, latência alta | 🚫 **Não mobile** |
| **Onset Detection + Fuzzy Match** | Detecta inícios de sílabas → match textual | Muito leve, DSP puro | Menos preciso em melismas/vibrato | 🔄 **Complementar** |

---

### 5. Processamento em Tempo Real — Arquitetura Streaming

| Arquitetura | Descrição | Latência | Complexidade | Status |
|-------------|-----------|----------|--------------|--------|
| **Thread áudio dedicada (AAudio/Oboe)** | Captura → buffer circular lock-free → inferência → callback UI | **< 50ms** (áudio) | Alta (concorrência) | ✅ **Core** |
| **Nemotron Cache-Aware Streaming** | FastConformer-RNNT + cache atenção → chunks 80–1120ms não-overlapping | **80–1120ms** configurável | Média (C++) | 🥈 **Candidata** |
| **Streaming CTC (wav2vec2)** | CTC emite probs/frame → prefix search incremental | ~50–100ms | Média | 🥇 **Primária** |
| **Pipeline assíncrono com buffer** | Produtor (mic) → fila → consumidor (modelo) → UI | ~100–200ms | Baixa | 🔄 **Simplificada** |
| **Whisper chunked (30s janelas)** | Janelas 30s com overlap → merge | > 1s | Baixa | 🚫 **Não streaming** |

**Requisito:** Latência < 200ms fim-a-fim.
**Arquitetura recomendada:** **Thread áudio dedicada (AAudio high priority) + Streaming CTC FA (wav2vec2) ou Nemotron Streaming** — ambos permitem chunks incrementais.

---

### 6. Funcionamento Offline

| Aspecto | Solução Escolhida |
|---------|-------------------|
| **Modelos** | GGUF quantizados (whisper.cpp q4_0/q5_0, NeMo-Speech.cpp q4_0) embutidos no APK (`assets/models/`) |
| **Dados** | Room/SQLite local, zero sync obrigatório |
| **Atualizações modelo** | Opcional: download background (Wi-Fi) → verifica SHA-256 → fallback versão embutida |
| **Logs/Telemetria** | Local only; exportação manual pelo usuário; opt-in agregado (crashes, latência média) |

---

### 7. Estrutura de Módulos — Definitiva para PoC

```
cantare/
├── audio/                    # Captura, buffer, pré-processamento (C++ via JNI)
│   ├── AudioCapture.cpp      # AAudio/Oboe thread alta prioridade
│   ├── CircularBuffer.hpp    # Lock-free ring buffer
│   ├── VAD.cpp               # Silero VAD ONNX (~1MB)
│   └── Preprocessing.hpp     # Resample, gain, denoise (RNNoise opcional)
├── alignment/                # Motor de alinhamento áudio-letra (C++)
│   ├── ForcedAligner.hpp     # Interface abstrata
│   ├── CTCAligner.cpp        # wav2vec2 CTC + Viterbi (primário)
│   ├── NemotronAligner.cpp   # Nemotron Streaming wrapper (secundário)
│   ├── DTWAligner.cpp        # DTW fallback (features Essentia)
│   └── AlignmentResult.hpp   # Posição (linha, palavra, offset, confidence)
├── models/                   # Modelos ML embutidos + inferência
│   ├── ModelManager.cpp      # Load/unload, quantização, NNAPI/GPU delegate
│   ├── WhisperCppWrapper.cpp # whisper.cpp C API
│   ├── NeMoSpeechWrapper.cpp # NeMo-Speech.cpp C API
│   └── Wav2Vec2Wrapper.cpp   # ONNX Runtime / TFLite
├── library/                  # Importação, parsing, persistência (Kotlin)
│   ├── parser/               # Text, ChordPro, PDF, MusicXML
│   ├── repository/           # Room DAOs
│   └── model/                # Music, Section, Line, SyncPoint
├── presentation/             # UI modo apresentação (Kotlin/Compose)
│   ├── SyncViewModel.kt      # Estado sincronização
│   ├── LyricsRenderer.kt     # Highlight linha/palavra, scroll
│   └── PresentationActivity.kt
├── settings/                 # Configurações, calibração
├── core/                     # Tipos compartilhados, eventos, utilidades
│   ├── events/               # AudioChunk, AlignmentUpdate, SyncEvent
│   └── constants/
└── platform/                 # Abstrações Android (JNI bridges)
    ├── jni/                  # JNI bindings (auto-gerados via cppgen)
    └── android/              # Foreground Service, permissions, NNAPI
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

## Tecnologias Candidatas para PoC (Ordem de Prioridade)

### 🥇 **Primária: wav2vec2 CTC + Forced Alignment (Viterbi) + Whisper.cpp tiny para VAD/transcrição bruta**
- **Modelos:** `wav2vec2-large-xlsr-53-pt` (ONNX/TFLite) + `whisper.cpp tiny.q5_0` (75MB)
- **Pipeline:** Áudio → VAD (Silero) → Chunks 1.6s → Whisper tiny (utterance timestamps) → wav2vec2 FA (word alignment com letra)
- **Vantagens:** Menor tamanho, FA preciso com letra conhecida, whisper.cpp roda Android nativo, ecossistema maduro
- **Riscos:** wav2vec2 FA PT-BR precisa validação; Whisper tiny WER alto em canto (mitigado por FA)

### 🥈 **Secundária: Nemotron 3.5 ASR Streaming 0.6B via NeMo-Speech.cpp (GGUF q4_0)**
- **Modelo:** `nvidia/nemotron-3.5-asr-streaming-0.6b` quantizado q4_0 (~400MB)
- **Pipeline:** Áudio → Nemotron Streaming (chunks 160ms cache-aware) → Posição via timestamps RNNT
- **Vantagens:** Streaming nativo, PT-BR pronto, arquitetura feita para baixa latência, NeMo-Speech.cpp C++
- **Riscos:** Modelo maior, não validado em canto, RNNT pode alucinar em silêncio/ruído

### 🥉 **Fallback/Complementar: Híbrido DSP + DTW (Essentia onset/pitch + DTW)**
- **Componentes:** Essentia (OnsetDetection, PitchYinFFT) + DTW custom (MFCC/chroma)
- **Uso:** Quando FA falha (improvisação, ruído alto) ou como confirmação cruzada
- **Licença:** Usar apenas algoritmos DSP via reimplementação ou wrapper LGPL (Essentia é AGPLv3)

---

## Próximos Passos (Pós-Aprovação Pesquisa)

1. **Aprovar esta arquitetura** — Confirmar direção técnica com usuário
2. **Gravar dataset validação** — 10 gravações reais cantora PT-BR com ground truth JSON (1 semana)
3. **Implementar PoC Desktop (Python)** — Testar 3 pipelines paralelos, medir métricas (2 semanas)
4. **Portar para Android (JNI)** — Build whisper.cpp + wav2vec2 ONNX + VAD, medir em device real (1 semana)
5. **Decisão Go/No-Go** — Registrar em DECISOES.md, iniciar Etapa 4 (Desenvolvimento App)