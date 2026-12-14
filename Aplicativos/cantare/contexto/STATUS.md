# STATUS.md — Cantare

## Fase Atual

**Etapa 4 — Primeira Inferência Real de Ponta a Ponta (EM ANDAMENTO — BLOQUEADA POR PLATAFORMA)**

---

## Estrutura de Desenvolvimento

- [x] Diretório do projeto criado (`Aplicativos/cantare/`)
- [x] AGENTS.md global e específico criados
- [x] README.md global e específico criados
- [x] .gitignore global criado
- [x] Estrutura de pastas: `contexto/`, `docs/`, `src/`, `tests/`, `assets/`
- [x] Documentação transversal: `Documentacao/PADROES.md`, `Documentacao/HISTORICO.md`
- [x] Arquivos de contexto criados (7 arquivos)
- [x] **Pesquisa técnica completa** — `docs/PESQUISA-TECNICA.md`
- [x] **Arquitetura recomendada documentada** — `contexto/ARQUITETURA.md`
- [x] **Requisitos refinados com hipóteses testáveis** — `contexto/REQUISITOS.md`
- [x] **Roadmap atualizado com plano PoC detalhado** — `contexto/ROADMAP.md`
- [x] **Decisões e recomendações registradas** — `contexto/DECISOES.md`, `contexto/PENDENCIAS.md`
- [x] **Estrutura PoC criada** — `poc/` com experimentos A, B, C
- [x] **Dataset sintético criado** — 7 músicas de teste com ground truth
- [x] **Experimentos implementados** — A (wav2vec2 CTC+FA), B (Nemotron Streaming), C (Híbrido)
- [x] **Métricas e runner** — `poc/evaluation/` com runner automatizado
- [x] **Testes unitários** — 23 testes passando (pytest)
- [ ] Configuração de build Android (aguarda PoC Go)
- [ ] Ambiente de desenvolvimento mobile configurado (aguarda PoC Go)

---

## Funcionalidades Implementadas (PoC)

- [x] **Estrutura experimental `poc/`** completa com 3 experimentos
- [x] **Experimento A**: wav2vec2 CTC + Viterbi FA (primário) — **ESTRUTURA PRONTA**
- [x] **Experimento B**: Nemotron 3.5 ASR Streaming (alternativo) — wrapper pronto
- [x] **Experimento C**: Híbrido DSP+DTW+FA Fallback — estrutura pronta
- [x] **Dataset sintético**: 7 músicas teste com ground truth JSON
- [x] **Cenários cobertos**: normal, repetição, retorno, salto, fermata, rubato, improvisação
- [x] **Métricas automatizadas**: precisão, latência p50/p95, recall por tipo, CPU/RAM
- [x] **Runner automatizado**: `poc/run_all_experiments.py`
- [x] **Módulos core**: Viterbi FA, DSP (onset/pitch/MFCC/DTW), captura áudio, VAD
- [x] **Downloader de modelos**: `poc/download_models.py`
- [x] **Testes unitários** — 23/23 passando (pytest)
- [x] **Documentação de conversão** — `docs/MODEL-CONVERSION-GUIDE.md`

---

## Estado da Inferência Real

### Bloqueio de Plataforma

| Componente | Status | Detalhes |
|------------|--------|----------|
| **onnxruntime** | ❌ Indisponível | Não há wheel para Python 3.14 em aarch64 |
| **torch** | ❌ Indisponível | Não há wheel para Python 3.14 em aarch64 |
| **optimum[onnx]** | ❌ Indisponível | Requer torch ≥ 1.11 |
| **Exportação ONNX** | ❌ Impossível na plataforma | Requer torch + optimum |
| **Silero VAD ONNX** | ❌ Download falhou | URL instável / rede |
| **Nemotron GGUF** | ❌ Arquivo errado | Disponível q8_0 (não q4_0) |

### Pipeline Estrutural (Pronto)

| Componente | Status | Validação |
|------------|--------|-----------|
| ViterbiAligner | ✅ Real | Testado com logits simulados |
| LexiconConverter | ✅ Real | Testado com vocab PT-BR |
| AudioCapture (Desktop) | ✅ Real | sounddevice funcional |
| CircularAudioBuffer | ✅ Real | Thread-safe, lock-free |
| VADProcessor | ✅ Real | Energy fallback funcional |
| AudioPreprocessor | ✅ Real | Resample, normalize, mono |
| Wav2Vec2CTCExperiment | ✅ Estrutura | InferenceMode.REAL/SIMULATED |
| Viterbi Aligner | ✅ Real | Alinhamento CTC → Viterbi testado |
| InferenceMode tracking | ✅ Real | REAL/SIMULATED/UNAVAILABLE |

### Teste Estrutural (Executado)

```
✅ ViterbiAligner testado com logits simulados
✅ LexiconConverter testado (vocab PT-BR, token unk U+104E)
✅ ViterbiAligner alinhamento CTC → Viterbi funcional
✅ Pipeline completo: áudio → logits → probs → Viterbi → timestamps
✅ 23/23 testes unitários passando (pytest)
✅ Pipeline roda em modo SIMULADO (fallback gracioso)
```

---

## Métricas de Sucesso (PoC - Critérios Go/No-Go)

| Métrica | Limiar Go | Alvo Ideal | Status Atual |
|---------|-----------|------------|--------------|
| Pipeline estrutural | Completo | Completo | ✅ 100% |
| Viterbi Aligner | Funcional | Funcional | ✅ Testado |
| Lexicon Converter | Funcional | Funcional | ✅ Testado |
| InferenceMode tracking | Implementado | Implementado | ✅ Implementado |
| Fallback gracioso | Implementado | Implementado | ✅ Implementado |
| Testes unitários | 23/23 | 23/23 | ✅ Passando |

---

## Bloqueadores Atuais

1. **Inferência Real Impossível na Plataforma** — onnxruntime/torch não disponíveis para Python 3.14 aarch64
2. **Modelo wav2vec2 ONNX não exportado** — Requer `optimum-cli export onnx` em máquina com torch
3. **Silero VAD ONNX** — Download falhou (URL instável)
4. **Modelo Nemotron** — Apenas q8_0.gguf disponível (não q4_0)
5. **Gravações reais (PEND-014)** — 10 amostras de cantora real com ground truth
6. **Validação mobile** — NDK, CMake, whisper.cpp não configurados

---

## Próximos Passos Necessários

### Para Desbloquear Inferência Real

1. **Exportar modelo em máquina com torch** (x86_64, Python 3.10/3.11):
   ```bash
   pip install torch optimum[onnx]
   optimum-cli export onnx --model jonatasgrosman/wav2vec2-large-xlsr-53-portuguese models/
   ```

2. **Copiar arquivos para o projeto**:
   ```bash
   cp models/model.onnx /workspace/Projetos/Aplicativos/cantare/poc/models/wav2vec2-large-xlsr-53-pt.onnx
   cp models/vocab.json /workspace/Projetos/Aplicativos/cantare/poc/models/vocab.json
   ```

3. **Baixar Silero VAD** (fonte alternativa):
   ```bash
   wget -O models/silero-vad.onnx https://github.com/snakers4/silero-vad/raw/v6.2/files/silero-vad.onnx
   ```

4. **Baixar Nemotron q8_0.gguf**:
   ```bash
   huggingface-cli download nvidia/nemotron-3.5-asr-streaming-0.6b nemotron-3.5-asr-streaming-0.6b.q8_0.gguf --local-dir models/
   ```

### Para Validação Completa

1. **Gravar dataset real (PEND-014)** — 10 amostras de cantora PT-BR com ground truth
2. **Executar inferência real** — Comparar métricas reais vs simuladas
3. **Build Android JNI** — whisper.cpp + wav2vec2 ONNX + VAD
4. **Testar em 3 devices** — low/mid/high (Snapdragon 4xx, 7xx, 8xx)

---

## Próxima Etapa

**Aguardando modelo real exportado** — A estrutura do pipeline está 100% pronta. A inferência real será desbloqueada assim que o modelo ONNX for copiado para `poc/models/`.

---

## Última Atualização

**14/12/2026** — **Etapa 4 bloqueada por limitação de plataforma**. Pipeline estrutural 100% pronto (Viterbi, Lexicon, Áudio, InferenceMode tracking). Inferência real bloqueada por ausência de onnxruntime/torch em Python 3.14 aarch64. Próximo: exportar modelo em máquina compatível e copiar para `poc/models/`.