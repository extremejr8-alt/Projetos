# PESQUISA-TECNICA.md — Relatório de Pesquisa Técnica Cantare

**Data:** 14/12/2026  
**Fase:** Pesquisa e Validação de Tecnologias (ROADMAP Etapa 2)  
**Status:** Concluída — Aguardando aprovação para Prova de Conceito (Etapa 3)

---

## Sumário Executivo

Esta pesquisa investiga abordagens técnicas para implementar **acompanhamento vocal em tempo real** — identificar a posição da cantora na letra a partir do áudio do microfone, com latência < 200ms, funcionando 100% offline em dispositivos Android.

**Recomendação principal:** **Forced Alignment guiado por letra conhecida** usando **Whisper.cpp (modelo tiny/base) + wav2vec2 alignment** como pipeline híbrido, implementado em **C++ via JNI no Android nativo (Kotlin)** ou **Flutter com FFI**. Esta abordagem aproveita a letra pré-importada (DEC-007), evita alucinações de ASR aberto, e roda offline em mobile.

**Segunda opção:** **NVIDIA Nemotron 3.5 ASR Streaming 0.6B** via **NeMo-Speech.cpp (GGUF quantizado)** — arquitetura cache-aware FastConformer-RNNT nativa para streaming, 40 idiomas incluindo PT-BR, latência configurável (80ms–1.12s), mas modelo maior (~600M params) e menos testado em canto.

---

## A. Reconhecimento de Canto

### A.1 ASR Aplicado a Canto vs. Fala

| Aspecto | Fala | Canto |
|---------|------|-------|
| **Frequência fundamental (F0)** | 80–300 Hz | 80–1000+ Hz (oitavas) |
| **Duração de fonemas** | ~50–200ms | Prolongados (fermatas, melismas) |
| **Articulação** | Clara, conversacional | Modificada por melodia, vibrato, diction artística |
| **Ruído de fundo** | Ambiente | Instrumentos, banda, plateia (SNR baixo) |
| **Lexicão** | Livre | Restrito à letra conhecida |

**Evidência:** Paper CREPE (Kim et al., ICASSP 2018, arXiv:1802.06182) demonstra que pitch tracking em canto requer modelos treinados em dados vocais/instrumentais (MIR-1K, MedleyDB). Whisper treinado em 680k horas de fala multilíngue (Radford et al., 2022, arXiv:2212.04356) **não foi treinado em canto** — performance degrada significativamente.

### A.2 Singing Voice Recognition (SVR)

**Abordagens especializadas:**
- **Singing Whisper** (fine-tunes comunitários, ex: `weston/whisper-singing`) — dados limitados, qualidade variável
- **Vocalist** / **Singing ASR** (papers ISMIR/ICASSP) — acadêmicos, sem modelos prontos para mobile
- **MIR-1K / MedleyDB / DAMP** — datasets de pesquisa, não modelos deployáveis

**Conclusão:** Não existe modelo SVR production-ready para mobile offline. Fine-tuning próprio exigiria dataset anotado de canto PT-BR (não disponível publicamente em escala).

### A.3 Português Brasileiro

- **Whisper large-v3:** WER ~10-15% em fala PT-BR (Common Voice, FLEURS)
- **Nemotron 3.5 ASR:** PT-BR listado como "Transcription-ready" (WER 6.29% em FLEURS 1.12s chunk, LangID)
- **Vosk PT-BR:** Modelo pequeno (~50MB), WER ~15-20% em fala, não testado em canto
- **wav2vec2-large-pt** (Facebook): Modelo de representação, requer fine-tuning para ASR

---

## B. Alinhamento entre Áudio e Letra

### B.1 Forced Alignment (FA) — Abordagem Recomendada

**Princípio:** Dada a **letra conhecida** (importada pelo usuário), alinha fonemas ao áudio para obter timestamps por palavra/sílaba.

| Ferramenta | Backend | Idiomas | Offline | Mobile | Licença |
|------------|---------|---------|---------|--------|---------|
| **MFA (Montreal Forced Aligner)** | Kaldi (HMM-GMM/TDNN) | 50+ (incl. PT-BR via modelo comunitário) | ✅ | ❌ (Python/Kaldi pesado) | MIT |
| **WhisperX** | Whisper + wav2vec2 alignment | 10+ (torchaudio pipelines) | ✅ | ❌ (PyTorch, GPU) | BSD-2 |
| **Gentle** | Kaldi | EN | ✅ | ❌ | MIT |
| **Custom CTC/FA** | wav2vec2 + Viterbi | Qualquer (precisa modelo fonético) | ✅ | ✅ (TFLite/ONNX) | Custom |

**WhisperX (Bain et al., INTERSPEECH 2023, arXiv:2303.00747):**
- Pipeline: VAD → Whisper (batched) → wav2vec2 forced alignment
- Word-level timestamps precisos (~200ms erro médio em fala)
- **Limitação:** Requer GPU para velocidade; wav2vec2 alignment models só para idiomas suportados (PT-BR via torchaudio `WAV2VEC2_ASR_LARGE_LV60K_960H`)

### B.2 Lyrics-to-Audio Alignment (Letra Conhecida)

**Abordagem ideal para Cantare (DEC-007):** A letra é **entrada conhecida**. Não precisamos transcrever — precisamos **localizar posição**.

| Método | Descrição | Vantagens | Desvantagens |
|--------|-----------|-----------|--------------|
| **DTW (Dynamic Time Warping)** | Alinha features acústicas (MFCC, chroma) à sequência esperada | Clássico, interpretável, leve | Sensível a ruído, tempo variável |
| **CTC Forced Alignment** | Modelo acústico + CTC loss → Viterbi decode com letra fixa | Preciso, probabilístico | Requer modelo acústico treinado |
| **Attention-based (Whisper)** | Cross-attention do decoder como alignment | SOTA em fala, multilíngue | Modelo grande, latência alta |
| **HMM/Viterbi (MFA)** | GMM-HMM ou TDNN + lexicon + G2P | Maduro, multi-idioma | Kaldi complexo para mobile |
| **Segmentação por Onset + Match** | Detecção de onset de sílabas → fuzzy match textual | Leve, funciona offline | Menos preciso em melismas |

**Recomendação híbrida:** **Onset detection (DSP leve) + Embedding fonético (wav2vec2 pequeno) + DTW/FA incremental** — balanceia precisão, latência e tamanho.

### B.3 Alinhamento Incremental / Tempo Real

**Requisito:** Processar chunks de áudio (ex: 160–320ms) e atualizar posição na letra.

| Abordagem | Como funciona | Latência | Complexidade |
|-----------|---------------|----------|--------------|
| **Streaming CTC** | Modelo CTC emite probabilidades por frame → prefix search | ~50–100ms | Média |
| **RNNT Streaming** | Transducer emite tokens incrementalmente | ~80–160ms | Alta |
| **Whisper chunked** | Janelas 30s com overlap → merge | > 1s | Baixa (mas não streaming real) |
| **Nemotron cache-aware** | FastConformer + cache de atenção → chunks não-overlapping | **80ms–1.12s configurável** | Média (C++) |
| **FA incremental** | Realinha janela deslizante com letra fixa | ~100–200ms | Média |

**Nemotron 3.5 ASR Streaming (Noroozi et al., ICASSP 2024, arXiv:2312.17279):**
- Cache-aware FastConformer-RNNT: elimina recomputação overlapped
- Chunk sizes: 80ms (1 frame), 160ms (2), 320ms (4), 560ms (7), 1120ms (14)
- 600M params, 40 idiomas, PT-BR pronto
- NeMo-Speech.cpp (GGML/GGUF) roda em CPU/GPU mobile

---

## C. Modelos e Ferramentas — Análise Detalhada

### C.1 Whisper / faster-whisper / Whisper.cpp

| Modelo | Tamanho | VRAM/RAM | Velocidade (CPU) | PT-BR | Offline | Canto |
|--------|---------|----------|------------------|-------|---------|-------|
| **Whisper tiny** | 39M | ~1GB | ~10x realtime | ✅ | ✅ | ❌ Ruim |
| **Whisper base** | 74M | ~1GB | ~7x | ✅ | ✅ | ❌ Ruim |
| **Whisper small** | 244M | ~2GB | ~4x | ✅ | ✅ | ⚠️ Médio |
| **Whisper medium** | 769M | ~5GB | ~2x | ✅ | ✅ | ⚠️ Médio |
| **Whisper large-v3** | 1.55B | ~10GB | 1x | ✅ | ✅ | ⚠️ Médio |
| **Whisper turbo** | 809M | ~6GB | ~8x | ✅ | ✅ | ⚠️ Médio |

**faster-whisper (CTranslate2):** 4x mais rápido que Whisper original, mesma acurácia, quantização INT8. Requer CUDA/cuDNN para GPU — **não roda nativamente em Android** (sem NDK CUDA).

**Whisper.cpp (ggerganov/whisper.cpp):**
- **C/C++ puro**, zero dependências, ARM NEON, Metal, Vulkan, OpenVINO
- **Android nativo** via JNI (exemplo `whisper.android` funcional)
- Modelos GGML quantizados (q4_0, q5_0, q8_0) — tiny: 75MB disco, 273MB RAM
- **Latência:** ~200–500ms por chunk 30s em CPU mobile (estimado)
- **Não é streaming nativo** — processa janelas 30s. Para tempo real: precisa chunking + overlap + merge (complexo, latência > 1s)

**Limitação crítica para Cantare:** Whisper é **ASR aberto** — transcreve o que ouve. Para acompanhamento com letra conhecida, **força alinhamento pós-hoc** (WhisperX) ou usa **forced alignment dedicado**. Em canto, WER sobe drasticamente → alinhamento falha.

### C.2 NVIDIA NeMo / Nemotron Speech

**NeMo (NVIDIA-NeMo/Speech):**
- Framework PyTorch para treino/finetuning ASR/TTS
- Modelos: Parakeet (CTC/RNNT), Canary (ASR+MT), Nemotron ASR Streaming
- **Não roda direto em mobile** — precisa exportar para ONNX/TensorRT/TFLite ou usar NeMo-Speech.cpp

**Nemotron 3.5 ASR Streaming 0.6B (Hugging Face: `nvidia/nemotron-3.5-asr-streaming-0.6b`):**
- **Arquitetura:** Cache-aware FastConformer-RNNT (24 layers, 600M params)
- **Streaming nativo:** Chunks 80ms–1.12s, sem overlap, cache de atenção
- **40 idiomas:** PT-BR "Transcription-ready" (WER 6.29% FLEURS 1.12s)
- **Licença:** OpenMDW-1.1 (comercial permitted)
- **NeMo-Speech.cpp:** Runtime C++ (GGML) para inferência local — **Android suportado via JNI**
- **Quantização:** GGUF q4_0/q5_0/q8_0 — modelo ~400–600MB
- **Performance (RTX 4090):** 2.3ms/chunk 160ms = 67x realtime; CPU: 27ms = 6x realtime

**Vantagens para Cantare:**
- Streaming **real** (não chunked post-hoc)
- PT-BR nativo, pontuação/capitalização
- Arquitetura feita para baixa latência contínua
- NeMo-Speech.cpp é **C++ leve** — integra via JNI/FFI

**Riscos:**
- Modelo maior que Whisper tiny/base (~600M vs 39–74M)
- **Não validado em canto** — treinado em fala (multilíngue, 10k–1M hrs)
- RNNT pode alucinar em silêncio/ruído (precisa VAD)
- Menos ecossistema community que Whisper

### C.3 wav2vec 2.0 / Modelos CTC

**wav2vec 2.0 (Baevski et al., 2020):**
- Self-supervised pre-training → fine-tuning ASR
- Modelos: `facebook/wav2vec2-large-960h-lv60-self` (EN), `facebook/wav2vec2-large-xlsr-53` (multilíngue 53 langs)
- **PT-BR:** `jonatasgrosman/wav2vec2-large-xlsr-53-portuguese` (fine-tuned Common Voice)
- **CTC output:** Probabilidades por frame → decoding (greedy/beam/Viterbi)

**Para Forced Alignment:**
- wav2vec2 + CTC → **FA via Viterbi com lexicon fixo** (letra conhecida)
- WhisperX usa wav2vec2 alignment models (torchaudio pipelines) para word timestamps
- **Mobile:** TFLite/ONNX export possível, modelo ~300MB (large) ou ~50MB (base)

### C.4 Modelos Especializados em Canto

| Projeto | Status | Mobile | Offline | Notas |
|---------|--------|--------|---------|-------|
| **Singing Whisper (community)** | Experimental | ❌ | ✅ | Fine-tunes pequenos, qualidade variável |
| **CREPE (Pitch)** | Produção (Python) | ⚠️ (TFLite) | ✅ | Pitch tracking, não ASR/alignment |
| **Essentia (MTG)** | Produção (C++/Python) | ✅ (Android build) | ✅ | DSP + ML, onset/pitch/chroma, AGPLv3 |
| **MIRtoolbox / MIR-1K** | Acadêmico | ❌ | ✅ | Datasets, não modelos deployáveis |
| **DALI / Lyrics Alignment** | Acadêmico | ❌ | ✅ | Alinhamento letra-áudio offline |

**Essentia (MTG/essentia):**
- C++ library, Android build script oficial (`build_android.sh`)
- Algoritmos: OnsetDetection, PitchYinFFT, PitchMelodia, Chroma, MFCC
- **Licença AGPLv3** — **cuidado**: exige open source do app se linkado estaticamente
- Útil para **pré-processamento DSP** (onset, pitch, VAD leve) antes do modelo ML

### C.5 Projetos Acadêmicos de Alinhamento Vocal

- **DALI Dataset** (Meseguer-Brocal et al., ISMIR 2018) — 5k+ músicas alinhadas
- **Lyrics-to-Audio Alignment** (Stoller et al., ICASSP 2019) — DTW + chroma
- **Singing Voice Alignment** (ICASSP/ISMIR papers) — HMM/DNN + G2P
- **MFA Models** — Modelos acústicos Kaldi para múltiplos idiomas (incl. PT-BR community)

---

## D. NVIDIA e LLMs — Avaliação Específica

### D.1 Nemotron 3 Ultra / Modelos LLM de Áudio

**Nemotron 3 Ultra (LLM de texto):** 53B params — **não aplicável** (processamento local impossível em mobile).

**Nemotron 3.5 Transcribe 30B-A4B:** Speech-LLM para transcrição completa com instruções, speaker diarization, tradução — **pesado demais** (30B), requer GPU server.

**Nemotron Speech Streaming (0.6B):** **Este é o relevante** — já analisado em C.2.

### D.2 LLM como Componente Auxiliar

**Possibilidades:**
- **Pós-processamento:** Correção de erros de ASR/alignment via LLM pequeno (ex: Gemma 2B, Phi-3 mini) — roda em mobile via llama.cpp/ggml
- **Contexto linguístico:** Language model para scoring de hipóteses de alignment
- **Normalização:** Pontuação, capitalização, formatação de letra

**Recomendação:** **Não usar LLM no core de alignment** (latência, tamanho). Opcional: **Gemma 2B INT4 (~1.5GB)** para pós-processamento offline se necessário.

### D.3 Custos de APIs

| Serviço | Custo | Offline | Latência | Adequado? |
|---------|-------|---------|----------|-----------|
| OpenAI Whisper API | $0.006/min | ❌ | ~1–5s | ❌ (online, custo, latência) |
| Google Speech-to-Text | $0.006/15s | ❌ | ~200–500ms | ❌ (online) |
| Azure Speech | Similar | ❌ | Similar | ❌ |
| NVIDIA NIM (Nemotron) | Enterprise | ❌ | Baixa (GPU) | ❌ (online) |

**Conclusão:** **APIs não atendem requisito offline (DEC-006, RNF-02).** Processamento 100% local obrigatório.

---

## E. Cenários Reais — Limitações por Abordagem

| Cenário | Whisper + FA | Nemotron Streaming | DTW/Chroma | Pitch+DTW | Híbrido (Recomendado) |
|---------|--------------|-------------------|------------|-----------|----------------------|
| **1. Canto normal** | ⚠️ WER alto → FA falha | ✅ Bom (fala) | ✅ Bom | ✅ Bom | ✅ Melhor |
| **2. Repetição refrão** | ❌ Loop detection difícil | ⚠️ RNNT repete tokens | ✅ DTW handle | ✅ Pitch repete | ✅ FA incremental |
| **3. Retorno estrofe** | ❌ Salto não detectado | ⚠️ Contexto perdido | ✅ DTW path | ⚠️ Pitch igual | ✅ Janela deslizante |
| **4. Salto versos** | ❌ Igual acima | ⚠️ Igual | ✅ DTW jump | ⚠️ Igual | ✅ Match fuzzy |
| **5. Notas prolongadas** | ⚠️ Silêncio/alongamento | ⚠️ RNNT blank tokens | ✅ DTW stretch | ✅ Pitch contínuo | ✅ Onset + duration |
| **6. Improvisações** | ❌ Fora da letra | ❌ Alucinação | ⚠️ Parcial | ⚠️ Parcial | ✅ Confidence threshold |
| **7. Mudança velocidade** | ⚠️ Whisper fix 30s | ✅ Chunk adaptativo | ✅ DTW warp | ✅ Pitch tempo | ✅ Streaming adaptativo |
| **8. Instrumentos** | ❌ Ruído confunde | ⚠️ VAD ajuda | ❌ Chroma mistura | ✅ Pitch isola voz | ✅ VAD + Source Sep (leve) |
| **9. Segunda voz** | ❌ Mistura | ❌ Single speaker | ❌ Igual | ❌ Pitch mistura | ⚠️ Limitação conhecida |
| **10. Ruído ambiente** | ❌ Degrada | ⚠️ VAD + robustez | ❌ Degrada | ✅ Pitch robusto | ✅ VAD + DSP denoise |

**Limitação fundamental:** **Nenhuma abordagem resolve perfeitamente "segunda pessoa cantando" + "improvisação" + "instrumentos altos" simultaneamente.** Requer:
- Source separation leve (ex: RNNoise, Demucs tiny) — custo CPU
- VAD robusto (Silero VAD ~1MB, roda mobile)
- Confidence scoring para ignorar segmentos duvidosos

---

## F. Arquitetura Android — Flutter vs React Native vs Nativo

### F.1 Comparação para Pipeline de Áudio/ML

| Critério | **Android Nativo (Kotlin + C++ JNI)** | **Flutter (Dart + FFI)** | **React Native (JS + JSI/TurboModules)** |
|----------|----------------------------------------|--------------------------|------------------------------------------|
| **Captura áudio contínua** | ✅ AudioRecord/AAudio (low-level) | ✅ `audio_session` / `record_mp3` / FFI | ✅ `react-native-audio-api` / TurboModule |
| **Processamento nativo (C/C++)** | ✅ JNI direto, zero overhead | ✅ `dart:ffi` direto, overhead mínimo | ⚠️ JSI/TurboModule (complexo, overhead) |
| **Modelos ML (TFLite/ONNX/GGML)** | ✅ TFLite NNAPI, ONNX Runtime, GGML | ✅ TFLite Flutter, ONNX, FFI para GGML | ✅ TFLite, ONNX, mas JSI complexo |
| **Memória** | ✅ Controle total, sem GC pressure | ✅ Dart GC + manual via FFI | ⚠️ JS GC + bridge overhead |
| **Latência** | ✅ Mínima (thread áudio dedicada) | ✅ Baixa (isolate/FFI) | ⚠️ Bridge/JS thread latency |
| **Bateria** | ✅ Otimizável (cpp thread priority) | ✅ Bom (AOT compile) | ⚠️ JS engine overhead |
| **Manutenção** | ⚠️ Duas codebases se iOS futuro | ✅ Single codebase | ✅ Single codebase |
| **Bibliotecas áudio/ML** | ✅ Oboe, AAudio, TFLite, ONNX, whisper.cpp | ✅ `flutter_soloud`, `tflite_flutter`, `whisper.cpp` via FFI | ⚠️ Menos maduro para áudio low-level |
| **Build/Deploy** | Gradle, NDK padrão | Flutter toolchain | Metro + Gradle/Xcode |

### F.2 Recomendação: **Android Nativo (Kotlin) + Core C++ via JNI**

**Justificativa:**
1. **Controle total de thread de áudio** — prioridade `THREAD_PRIORITY_URGENT_AUDIO`, buffer circular lock-free
2. **Integração direta whisper.cpp / NeMo-Speech.cpp / Essentia** — todos têm exemplos Android JNI
3. **Zero overhead** — JNI bem feito < 1μs call; FFI Dart similar mas menos testado em áudio real-time
4. **NNAPI / GPU delegation** — TFLite/ONNX/GGML acessam GPU/NPU via drivers Android
5. **Tamanho do APK** — Menor que Flutter (sem engine Dart) ou RN (sem Hermes/V8)
6. **Futuro iOS:** Core C++ portável → Swift + Objective-C++ wrapper

**Estrutura proposta:**
```
app/
├── src/main/
│   ├── cpp/                    # Core C++ (JNI)
│   │   ├── audio_capture.cpp   # AAudio/Oboe capture thread
│   │   ├── alignment_engine.cpp # FA/DTW/streaming logic
│   │   ├── model_inference.cpp # whisper.cpp / nemo-speech.cpp wrapper
│   │   └── jni_bridge.cpp      # JNI bindings
│   ├── java/com/cantare/
│   │   ├── AudioManager.kt     # Lifecycle, permissions
│   │   ├── AlignmentService.kt # Foreground service
│   │   └── PresentationView.kt # UI thread communication
│   └── assets/models/          # GGUF/TFLite models
```

### F.3 Flutter como Alternativa Viável

**Se multiplataforma for prioridade futura:**
- `dart:ffi` para chamar C++ compilado como `dylib`/`so`
- `flutter_soloud` ou `oboe` via FFI para áudio
- `tflite_flutter` ou `onnxruntime_flutter` para modelos
- **Risco:** Thread de áudio real-time em Dart isolate — menos controle que JNI nativo

---

## G. Prova de Conceito — Proposta Mínima

### G.1 Arquitetura da PoC

```
┌─────────────────────────────────────────────────────────────┐
│                    PoC Pipeline (Desktop/Python)            │
├─────────────────────────────────────────────────────────────┤
│  1. CARREGAR LETRA                                          │
│     └─ Parser texto simples → lista de linhas + timestamps  │
│                            esperados (opcional)             │
├─────────────────────────────────────────────────────────────┤
│  2. ÁUDIO INPUT                                             │
│     ├─ Arquivo WAV (gravação real cantora)                  │
│     └─ Microfone live (sounddevice/PyAudio)                 │
├─────────────────────────────────────────────────────────────┤
│  3. PRÉ-PROCESSAMENTO                                       │
│     ├─ VAD (Silero ONNX) → segmentos de voz                 │
│     ├─ Source Separation opcional (Demucs tiny / RNNoise)   │
│     └─ Resample 16kHz mono                                  │
├─────────────────────────────────────────────────────────────┤
│  4. ALINHAMENTO (Candidatos a testar)                       │
│     ├─ A) Whisper.cpp tiny + WhisperX alignment (wav2vec2)  │
│     ├─ B) Nemotron 3.5 ASR Streaming (NeMo-Speech.cpp)      │
│     ├─ C) wav2vec2 CTC + Forced Alignment (Viterbi)         │
│     └─ D) Híbrido: Onset (Essentia) + DTW + FA refinement   │
├─────────────────────────────────────────────────────────────┤
│  5. SAÍDA & MÉTRICAS                                        │
│     ├─ Posição na letra (linha/palavra) por timestamp       │
│     ├─ Latência fim-a-fim (áudio → posição)                 │
│     ├─ Precisão: % linhas corretas vs ground truth          │
│     ├─ Detecção: avanço / repetição / retorno / salto       │
│     └─ Recursos: CPU%, RAM, bateria (se mobile)             │
└─────────────────────────────────────────────────────────────┘
```

### G.2 Critérios Mensuráveis de Sucesso (Metas para PoC)

| Métrica | Alvo Mínimo (Go/No-Go) | Alvo Ideal | Como Medir |
|---------|------------------------|------------|------------|
| **Precisão linha** | > 70% | > 90% | % linhas corretas vs anotação manual |
| **Latência fim-a-fim** | < 500ms | < 200ms | Timestamp áudio → timestamp posição |
| **Detecção repetição** | > 60% recall | > 85% | Anotação de repetições no ground truth |
| **Detecção retorno** | > 50% recall | > 80% | Anotação de saltos/retornos |
| **Robustez ruído (SNR 10dB)** | Funcional | > 70% precisão | Testar com backing track mixado |
| **CPU mobile (Snapdragon 7xx)** | < 50% | < 30% | `adb shell dumpsys cpuinfo` |
| **RAM** | < 500MB | < 300MB | `adb shell dumpsys meminfo` |
| **Inicialização** | < 5s | < 2s | Tempo load modelo + warmup |

### G.3 Dataset de Validação (Gravar Antes da PoC)

**Mínimo 10 gravações reais de cantora (PT-BR):**
| Gravação | Duração | Características | Ground Truth |
|----------|---------|-----------------|--------------|
| 1. Canto normal | 60–120s | Andamento estável | Linha por tempo |
| 2. Com repetição refrão | 90–180s | 2–3 repetições | Marcadores repetição |
| 3. Retorno estrofe | 60–120s | Volta 1 estrofe | Marcador retorno |
| 4. Salto verso | 60s | Pula 1–2 versos | Marcador salto |
| 5. Fermatas/alongamento | 60s | Notas longas finais | Duração esperada |
| 6. Rubato (variação tempo) | 60s | Acelera/desacelera | Tempo real vs nominal |
| 7. Com backing track (violão) | 60–120s | SNR ~15dB | Igual #1 |
| 8. Com banda completa | 60–120s | SNR ~5–10dB | Igual #1 |
| 9. Microfone longe / ruído sala | 60s | Reverberação | Igual #1 |
| 10. Improvisação leve | 60s | Variação melódica | Anotar desvios |

**Formato ground truth:** JSON com `{inicio_ms, fim_ms, linha_idx, tipo: "normal"|"repeticao"|"retorno"|"salto"|"improviso"}`

### G.4 Cronograma PoC (2–3 semanas)

| Semana | Atividades | Entregável |
|--------|------------|------------|
| 1 | Setup ambiente, gravar dataset, implementar pipeline A (Whisper.cpp + FA) | Pipeline A funcional + métricas baseline |
| 2 | Implementar pipeline B (Nemotron Streaming), C (wav2vec2 FA), comparar | Tabela comparativa 3 abordagens |
| 3 | Testar híbrido (D), validar em device Android (build JNI), documentar | Relatório final + recomendação Go/No-Go |

---

## H. Riscos Técnicos Identificados

| Risco | Probabilidade | Impacto | Mitigação |
|-------|---------------|---------|-----------|
| **Modelos ASR falham em canto** (WER > 40%) | Alta | Crítico | Usar FA com letra conhecida (não ASR aberto); testar pitch+onset como fallback |
| **Latência > 200ms em mobile** | Média | Alto | Quantização INT8/INT4; chunk size menor; thread dedicada; NNAPI/GPU delegate |
| **Tamanho modelo > 100MB** | Média | Médio | Whisper tiny (75MB), Nemotron q4_0 (~400MB); avaliar trade-off precisão/tamanho |
| **Ruído instrumentos impede VAD/alignment** | Alta | Alto | Source separation leve (RNNoise 6MB); VAD Silero + threshold adaptativo |
| **Segunda voz / coro confunde** | Média | Médio | Assumir single singer no MVP; documentar limitação |
| **Licença AGPL (Essentia) contamina app** | Baixa | Crítico | Usar apenas algorithms DSP via wrapper LGPL ou reimplementar onset/pitch |
| **Nemotron não validado em canto** | Alta | Médio | PoC obrigatória antes de decidir; ter Whisper.cpp como fallback |
| **Bateria drena rápido** | Média | Alto | Profiling contínuo; foreground service com wake lock otimizado; batch inference |

---

## I. Fontes Consultadas (Verificáveis)

### Papers Acadêmicos
1. **Radford et al.** "Robust Speech Recognition via Large-Scale Weak Supervision" (Whisper, 2022) — arXiv:2212.04356
2. **Bain et al.** "WhisperX: Time-Accurate Speech Transcription of Long-Form Audio" (INTERSPEECH 2023) — arXiv:2303.00747
3. **Kim et al.** "CREPE: A Convolutional Representation for Pitch Estimation" (ICASSP 2018) — arXiv:1802.06182
4. **Noroozi et al.** "Stateful Conformer with Cache-based Inference for Streaming ASR" (ICASSP 2024) — arXiv:2312.17279
5. **Baevski et al.** "wav2vec 2.0: A Framework for Self-Supervised Learning of Speech Representations" (2020) — arXiv:2006.11477
6. **McAuliffe et al.** "Montreal Forced Aligner and the state of speech-to-text alignment in 2026" (Interspeech 2026)
7. **Meseguer-Brocal et al.** "DALI: A Large Dataset of Synchronized Audio, Lyrics and Notes" (ISMIR 2018)

### Documentação Oficial / Repositórios
8. **Whisper:** https://github.com/openai/whisper
9. **faster-whisper:** https://github.com/SYSTRAN/faster-whisper
10. **Whisper.cpp:** https://github.com/ggml-org/whisper.cpp (incl. Android example)
11. **WhisperX:** https://github.com/m-bain/whisperX
12. **Montreal Forced Aligner:** https://github.com/MontrealCorpusTools/Montreal-Forced-Aligner
13. **NVIDIA NeMo Speech:** https://github.com/NVIDIA-NeMo/Speech
14. **Nemotron 3.5 ASR Streaming:** https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b
15. **NeMo-Speech.cpp:** https://github.com/NVIDIA/NeMo-Speech.cpp
16. **Vosk:** https://github.com/alphacep/vosk-api (Android offline ASR)
17. **Essentia:** https://github.com/MTG/essentia (Android build script)
18. **CREPE:** https://github.com/marl/crepe
19. **Silero VAD:** https://github.com/snakers4/silero-vad

### Benchmarks / Artigos Técnicos
20. **faster-whisper benchmarks:** https://github.com/SYSTRAN/faster-whisper#benchmark
21. **Whisper.cpp benchmarks:** https://github.com/ggml-org/whisper.cpp/issues/89
22. **Nemotron 3.5 ASR performance:** https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b (model card)
23. **NeMo-Speech.cpp benchmarks:** https://github.com/NVIDIA/NeMo-Speech.cpp/blob/main/BENCHMARK.md
24. **Android audio latency:** https://developer.android.com/ndk/guides/audio/aaudio
25. **TFLite Android GPU delegate:** https://www.tensorflow.org/lite/performance/gpu

---

## J. Recomendação Final: Abordagem para Testar Primeiro

### 🥇 **Primeira Escolha: Híbrido Whisper.cpp (tiny/base) + wav2vec2 Forced Alignment**

**Por que:**
1. **whisper.cpp** roda **nativamente em Android** (C++, JNI, ARM NEON, quantizado)
2. **Modelo tiny: 75MB / 273MB RAM** — cabe no budget mobile
3. **Forced Alignment com letra conhecida** evita problema de ASR em canto
4. **wav2vec2 alignment models** (torchaudio) existem para PT-BR → exportar ONNX/TFLite
5. **Ecossistema maduro**, muitos exemplos Android
4. **Fallback:** Se FA falhar, usar **onset detection (Essentia DSP) + DTW** como backup

**Pipeline:**
```
Áudio (16kHz) → VAD (Silero ONNX 1MB) → Chunks 1.6s (overlap 0.4s)
    → Whisper.cpp tiny (transcrição bruta + timestamps utterance)
    → wav2vec2 FA (alinhamento forçado com letra conhecida)
    → Posição na linha/palavra + confidence
    → UI update (< 200ms target)
```

### 🥈 **Segunda Escolha: Nemotron 3.5 ASR Streaming 0.6B via NeMo-Speech.cpp**

**Por que:**
- Streaming **nativo** (cache-aware FastConformer-RNNT)
- PT-BR pronto, 40 idiomas
- Chunk 80–1120ms configurável
- **Risco:** Modelo maior (~600MB q4_0), não testado em canto, RNNT pode alucinar

**Quando testar:** Se Whisper.cpp + FA não atingir metas de precisão/latência na PoC.

### 🥉 **Terceira: wav2vec2 CTC + FA Custom (Viterbi)**

- Menor controle, mais trabalho de engenharia
- Útil se precisar controle total do grafo de alinhamento

---

## K. Próximos Passos (Roadmap Atualizado)

1. **APROVAR ESTA PESQUISA** — Confirmar direção técnica
2. **GRAVAR DATASET** — 10 gravações reais com ground truth (1 semana)
3. **IMPLEMENTAR PoC DESKTOP (Python)** — Testar 3 pipelines paralelos (2 semanas)
4. **VALIDAR EM ANDROID** — Build JNI whisper.cpp + FA, medir latência/bateria (1 semana)
5. **DECISÃO GO/NO-GO** — Registrar em DECISOES.md, iniciar Etapa 4 (Desenvolvimento App)

---

## L. Arquivos Atualizados nesta Entrega

| Arquivo | Tipo | Descrição |
|---------|------|-----------|
| `docs/PESQUISA-TECNICA.md` | **Novo** | Relatório completo (este documento) |
| `contexto/ARQUITETURA.md` | Atualizado | Abordagens avaliadas, tecnologias candidatas, arquitetura recomendada |
| `contexto/REQUISITOS.md` | Atualizado | Requisitos refinados, hipóteses validadas/invalidadas |
| `contexto/ROADMAP.md` | Atualizado | Progresso pesquisa, próximas etapas, planejamento PoC |
| `contexto/DECISOES.md` | Atualizado | **Nenhuma decisão nova** — apenas recomendações (aguardam aprovação) |
| `contexto/PENDENCIAS.md` | Atualizado | Pendências resolvidas/atualizadas, novas identificadas |
| `contexto/STATUS.md` | Atualizado | Fase atual: pesquisa concluída, aguardando PoC |

---