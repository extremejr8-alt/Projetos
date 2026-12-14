# STATUS.md — Cantare

## Fase Atual

**Pesquisa técnica concluída (ROADMAP Etapa 2) — Aguardando aprovação para Prova de Conceito (Etapa 3)**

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
- [ ] Configuração de build / framework (aguarda decisão arquitetura + PoC Go)
- [ ] Ambiente de desenvolvimento configurado (aguarda Etapa 3)

---

## Funcionalidades Implementadas

**Nenhuma.** (Conforme planejado — fase de pesquisa/validação)

Todas as funcionalidades listadas no CONTEXTO.md e ROADMAP.md estão em estado **não iniciado**. O foco atual é validar a viabilidade técnica do core de acompanhamento vocal.

---

## Testes Realizados

**Nenhum código executado.** (Fase de pesquisa documental)

- Testes unitários: Não aplicável (sem código).
- Testes de integração: Não aplicável.
- Testes de reconhecimento vocal: **Não realizados** — planejados para PoC (Etapa 3).
- Testes de latência: **Não realizados** — planejados para PoC.
- Testes em dispositivo: **Não realizados** — planejados para PoC mobile (Semana 3).
- Testes com usuários: **Não realizados** — planejados para Etapa 8.

---

## Resultado da Pesquisa Técnica (Etapa 2)

### Principais Descobertas

1. **ASR aberto (Whisper) não serve para canto** — WER alto, alucinações, não treinado em canto. Whisper.cpp roda mobile mas para transcrição, não alinhamento tempo real.

2. **Forced Alignment com letra conhecida é a abordagem correta** (confirma DEC-007) — problema de alinhamento << reconhecimento livre. Precisão muito maior, modelo menor.

3. **Duas abordagens viáveis para PoC:**
   - **Primária:** wav2vec2 CTC + FA (Viterbi) + Whisper.cpp tiny para VAD/utterance timestamps
   - **Secundária:** Nemotron 3.5 ASR Streaming 0.6B via NeMo-Speech.cpp (GGUF q4_0)

4. **Android nativo (Kotlin + C++ JNI) é a melhor plataforma** — controle total thread áudio (AAudio high priority), integração direta modelos C++, NNAPI/GPU delegate, menor overhead.

5. **Modelos quantizados cabem no budget mobile:** whisper.cpp tiny.q5_0 (75MB) + wav2vec2 base ONNX INT8 (~50MB) + Silero VAD (1MB) = ~126MB total.

6. **Limitações críticas mapeadas:** Canto + instrumentos (SNR baixo), improvisação, segunda voz, ruído ambiente. Nenhuma abordagem resolve tudo perfeitamente.

### Recomendações para Aprovação

| Item | Recomendação | Status |
|------|--------------|--------|
| Plataforma | Android nativo (Kotlin + C++ JNI) | 🟡 Aguarda aprovação |
| Alinhamento Primário | wav2vec2 CTC + FA (Viterbi) | 🟡 Aguarda validação PoC |
| Alinhamento Secundário | Nemotron 3.5 Streaming 0.6B | 🟡 Backup PoC |
| Pipeline Áudio | Thread AAudio dedicated + buffer circular | 🟡 Aguarda aprovação |
| Modelos | GGUF/ONNX quantizados INT8/INT4 | 🟡 Confirmar tamanhos |
| Licença Essentia | **Não usar** — reimplementar DSP | 🔴 Decisão imediata |

---

## Próxima Etapa: Prova de Conceito (Etapa 3)

### Plano Resumido (3 Semanas)

| Semana | Atividades | Entregável |
|--------|------------|------------|
| **1** | Gravar dataset (10 gravações reais + ground truth), setup PoC Desktop Python | Dataset validado, ambiente pronto |
| **2** | Testar 4 pipelines comparativos (A: Whisper+FA, B: Nemotron, C: DSP+DTW, D: Híbrido) | Tabela métricas: precisão, latência, recall, recursos |
| **3** | Build Android JNI (whisper.cpp + wav2vec2 ONNX + VAD), testar 3 devices | Métricas mobile reais, relatório Go/No-Go |

### Critérios Go/No-Go (Mínimos para avançar à Etapa 4)

| Métrica | Limiar Go | Alvo Ideal |
|---------|-----------|------------|
| Precisão linha (ground truth 10 gravações) | > 70% | > 90% |
| Latência p95 mobile mid-range (Snapdragon 7xx) | < 500ms | < 200ms |
| Recall detecção repetição | > 50% | > 85% |
| Recall detecção retorno/salto | > 40% | > 80% |
| Robustez SNR 10dB (backing track) | > 60% precisão | > 75% |
| Estabilidade 1h contínuo | 0 crashes | 0 crashes |
| Bateria 1h | < 20% | < 10% |

---

## Bloqueadores Atuais

1. **Aprovação do usuário** — Necessária para confirmar recomendações da pesquisa (REC-001 a REC-006) e iniciar PoC.
2. **PEND-011 (Licença Essentia)** — Decisão imediata necessária: **não usar Essentia AGPLv3**; reimplementar DSP próprio ou usar alternativa permissiva.
3. **PEND-012 (Modelo wav2vec2 PT-BR FA)** — Seleção de modelo para testar no início da PoC.
4. **Dataset de validação** — Gravação de 10 amostras reais com ground truth (depende de cantora disponível).

---

## Métricas de Sucesso (Para Próxima Fase - PoC)

| Métrica | Alvo Mínimo (Go) | Alvo Ideal | Como Medir |
|---------|------------------|------------|------------|
| Precisão de posição na letra | > 70% | > 90% | % linhas corretas vs ground truth anotado |
| Latência fim-a-fim (mobile) | < 500ms | < 200ms | Timestamp áudio → timestamp posição UI |
| Detecção repetição | > 50% recall | > 85% | Ground truth com marcadores repetição |
| Detecção retorno/salto | > 40% recall | > 80% | Ground truth com marcadores salto |
| Robustez ruído (SNR 10dB) | > 60% precisão | > 75% | Backing track mixado nos testes |
| Consumo CPU (Snapdragon 7xx) | < 50% | < 30% | `adb shell dumpsys cpuinfo` |
| Memória RAM | < 500MB | < 300MB | `adb shell dumpsys meminfo` |
| Inicialização modelo + warmup | < 5s | < 2s | Tempo load + primeira inferência |

---

## Última Atualização

**14/12/2026** — Pesquisa técnica concluída. Relatório completo em `docs/PESQUISA-TECNICA.md`. Arquitetura recomendada em `contexto/ARQUITETURA.md`. Requisitos refinados com hipóteses H1–H8 em `contexto/REQUISITOS.md`. Roadmap atualizado com plano PoC detalhado (3 semanas). Aguardando aprovação do usuário para iniciar Etapa 3.