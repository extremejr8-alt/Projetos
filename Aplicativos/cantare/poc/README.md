# PoC — Prova de Conceito Cantare

## Visão Geral

Esta estrutura experimental valida a viabilidade técnica do acompanhamento vocal em tempo real para o aplicativo Cantare.

**Objetivo:** Determinar se é possível identificar a posição da cantora em uma letra conhecida a partir do áudio do microfone, com latência < 500ms (meta PoC) / < 200ms (meta ideal), funcionando 100% offline.

## Estrutura

```
poc/
├── README.md
├── datasets/
│   ├── synthetic_lyrics/       # Letras de teste sem copyright
│   └── ground_truth/           # JSONs com timestamps esperados por cenário
├── lyrics/                     # Letras usadas nos experimentos (links para datasets)
├── experiments/
│   ├── wav2vec2_ctc/           # Experimento A: wav2vec2 CTC + Viterbi FA
│   ├── nemotron_streaming/     # Experimento B: Nemotron 3.5 Streaming
│   └── hybrid/                 # Experimento C: Híbrido DSP + DTW + FA fallback
├── audio/
│   ├── capture/                # Captura via Oboe/AAudio (Android) / sounddevice (Desktop)
│   └── preprocessing/          # VAD, resample, gain, denoise
├── alignment/
│   ├── forced_aligner/         # Core CTC + Viterbi (compartilhado)
│   ├── nemotron_wrapper/       # Wrapper NeMo-Speech.cpp
│   └── dtw_fallback/           # DTW + onset detection (fallback)
├── evaluation/
│   ├── metrics.py              # Precisão, latência, recall, recursos
│   ├── test_runner.py          # Orquestrador de testes comparativos
│   └── results/                # Resultados dos experimentos
└── tests/
    ├── unit/
    └── integration/
```

## Experimentos

| Exp | Abordagem | Status | Critério Go |
|-----|-----------|--------|-------------|
| **A** | wav2vec2 CTC + Viterbi FA | 🔄 Planejado | Precisão > 70%, latência p95 < 500ms |
| **B** | Nemotron 3.5 Streaming | 🔄 Planejado | Precisão > 70%, latência p95 < 500ms |
| **C** | Híbrido (DSP + DTW + FA) | 🔄 Planejado | Robustez ruído > baseline |

## Cenários de Teste (10 mínimo)

1. Canto normal
2. Repetição de refrão
3. Retorno a estrofe anterior
4. Salto de versos
5. Notas prolongadas (fermatas)
6. Mudanças de velocidade (rubato)
7. Improvisações leves
8. Instrumentos ao fundo (backing track)
9. Ruído ambiente
10. Duas pessoas cantando

## Métricas de Avaliação

- **Precisão linha:** % linhas corretas vs ground truth
- **Latência fim-a-fim:** p50, p95 (timestamp áudio → posição UI)
- **Recall repetição:** % repetições detectadas
- **Recall retorno/salto:** % saltos detectados
- **Robustez SNR 10dB:** Precisão com backing track
- **Recursos:** CPU%, RAM, tamanho modelo, inicialização

## Execução

### Desktop (Python) — Desenvolvimento Inicial
```bash
cd poc
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python evaluation/test_runner.py --experiment wav2vec2_ctc
```

### Android (JNI) — Validação Mobile
```bash
# Build via Gradle no Android Studio
# Requer: NDK, CMake, whisper.cpp, ONNX Runtime, Silero VAD
```

## Modelos (Não Versionados)

Modelos baixados automaticamente com verificação de hash:
- `wav2vec2-base-pt.onnx` (~50MB) — Experimento A
- `whisper-tiny.q5_0.bin` (75MB) — VAD/utterance (Exp A)
- `nemotron-3.5-asr-streaming-0.6b.q4_0.gguf` (~400MB) — Experimento B
- `silero-vad.onnx` (1MB) — VAD compartilhado

## Documentação de Resultados

Resultados salvos em `evaluation/results/`:
- `experiment_A_results.json`
- `experiment_B_results.json`
- `experiment_C_results.json`
- `comparison_report.md`

Relatório final: `docs/POC-RELATORIO.md`

## Decisões Técnicas Relacionadas

- DEC-009: Plataforma Android nativa (Kotlin + C++ JNI)
- DEC-010: wav2vec2 CTC + FA (Viterbi) como primária
- DEC-011: Nemotron Streaming como alternativa
- DEC-012: Captura Oboe/AAudio + buffer circular
- DEC-013: Orçamento de modelos definido pós-PoC
- DEC-014: Licenciamento — sem Essentia AGPLv3