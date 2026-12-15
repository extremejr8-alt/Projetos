# ROADMAP.md — Cantare

## Visão Geral

O desenvolvimento do Cantare segue uma abordagem baseada em **validação antes de implementação**. Cada etapa deve ser concluída e validada antes de iniciar a próxima. Nenhuma etapa é marcada como concluída sem execução e evidência.

---

## Etapas

### 1. Descoberta e Definição dos Requisitos
**Status:** ✅ **Concluída** (documentação inicial validada)

- [x] Documentar visão, propósito, público-alvo (CONTEXTO.md)
- [x] Listar restrições conhecidas (CONTEXTO.md)
- [x] Separar requisitos confirmados, propostos, indefinidos (REQUISITOS.md)
- [x] Registrar questões em aberto (PENDENCIAS.md)
- [x] Definir hipóteses técnicas testáveis (REQUISITOS.md — H1–H8)
- [ ] Entrevistas com cantores/usuários potenciais (opcional, v1.1)
- [ ] Definição de critérios de aceite para MVP (alinhado com métricas PoC)
- [ ] Priorização final de requisitos para v1 (pós-PoC)

**Critério de conclusão:** REQUISITOS.md validado com hipóteses mensuráveis, PENDENCIAS.md focado em questões técnicas de PoC.

---

### 2. Pesquisa e Validação das Tecnologias de Reconhecimento Vocal
**Status:** ✅ **Concluída** — Relatório em `docs/PESQUISA-TECNICA.md`

- [x] Levantamento de abordagens: ASR cantado, pitch tracking, forced alignment, hybrid.
- [x] Avaliação de modelos/bibliotecas: Whisper, faster-whisper, Whisper.cpp, NVIDIA NeMo, Nemotron Speech, wav2vec 2.0, Vosk, CREPE, Essentia, MFA.
- [x] Análise de latência e precisão em dispositivo móvel (benchmarks documentados).
- [x] Avaliação de ruído ambiente (instrumentos, plateia) — limitações mapeadas.
- [x] Avaliação de variações: repetição, salto, improvisação, rubato, fermatas — cenários documentados.
- [x] Decisão: processamento 100% local (confirmado DEC-006); arquitetura híbrida FA + DSP.
- [x] Registro de recomendações em ARQUITETURA.md (aguarda aprovação para DECISOES.md).

**Critério de conclusão:** Relatório técnico completo com comparações, limitações, recomendações priorizadas e arquitetura proposta para PoC.

---

### 3. Prova de Conceito do Acompanhamento de Letras
**Status:** 🔄 **EM ANDAMENTO — BLOQUEADA POR LIMITE DE PLATAFORMA** (Iniciada em 14/12/2026)

#### 3.1 Preparação (Semana 1) — ✅ **CONCLUÍDA**
- [x] **Dataset sintético criado:** 7 músicas teste com ground truth JSON (`poc/datasets/`)
  - Canto normal (`test_song_01_normal`)
  - Repetição de refrão (`test_song_02_repetition`)
  - Retorno a estrofe anterior (`test_song_03_return`)
  - Salto de versos (`test_song_04_skip`)
  - Notas prolongadas/fermatas (`test_song_05_fermata`)
  - Mudanças de velocidade/rubato (`test_song_06_rubato`)
  - Improvisações leves (`test_song_07_improvisation`)
  - Ground truth JSON com timestamps, tipos de evento, metadados
- [x] **Estrutura PoC criada** (`poc/`)
  - Experimentos A, B, C implementados
  - Módulos core: Viterbi FA, DSP (onset/pitch/MFCC/DTW), captura áudio, VAD
  - Runner automatizado (`run_all_experiments.py`)
  - Métricas automatizadas (`evaluation/metrics.py`, `test_runner.py`)
- [x] **Pipeline de métricas implementado** — precisão, latência, recall, CPU/RAM
- [x] **Downloader de modelos** — `download_models.py` para todos os modelos necessários
- [x] **Pipeline estrutural completo** — Viterbi FA, Lexicon, AudioCapture, VAD, InferenceMode
- [x] **Testes unitários** — 23/23 passando (pytest)

#### 3.2 Testes Comparativos (Semana 2) — 🚫 **BLOQUEADA POR PLATAFORMA**
- [x] **Experimento A implementado** — wav2vec2 CTC + Viterbi FA (`poc/experiments/wav2vec2_ctc/`) — **ESTRUTURA PRONTA**
- [x] **Experimento B implementado** — Nemotron 3.5 Streaming (`poc/experiments/nemotron_streaming/`) — wrapper pronto
- [x] **Experimento C implementado** — Híbrido DSP+DTW+FA (`poc/experiments/hybrid/`) — estrutura pronta
- [x] **Runner automatizado** — `run_all_experiments.py` com métricas consistentes
- [ ] **Baixar modelos reais** — `python download_models.py --all` (pendente)
- [ ] **Exportar modelo wav2vec2 ONNX** — Requer máquina com torch (x86_64, Python 3.10/3.11)
- [ ] **Executar inferência real** — ONNX/GGUF nos 7 datasets sintéticos
- [ ] **Comparar métricas reais vs simuladas** — validar simulações atuais
- [ ] **Testar robustez ruído** — adicionar backing track aos datasets

> **⚠️ BLOQUEIO DE PLATAFORMA:** A plataforma atual (aarch64, Python 3.14) **não suporta** onnxruntime, torch, nem optimum. A exportação do modelo wav2vec2 para ONNX e a execução de inferência real **não são possíveis nesta plataforma**. Ver `docs/MODEL-CONVERSION-GUIDE.md` para instruções de conversão em máquina compatível.

#### 3.3 Validação Mobile (Semana 3) — ⏳ **AGUARDANDO INFERÊNCIA REAL**
- [ ] **Exportar modelo wav2vec2 ONNX** — Em máquina compatível (x86_64, Python 3.10/3.11)
- [ ] **Copiar modelos para `poc/models/`** — wav2vec2 ONNX, vocab.json, Silero VAD ONNX
- [ ] **Build Android JNI** — whisper.cpp + wav2vec2 ONNX Runtime + Silero VAD
- [ ] **Teste em 3 devices** — low (Snapdragon 4xx), mid (7xx), high (8xx)
- [ ] **Métricas mobile reais** — latência, bateria 1h, RAM, temperatura, estabilidade
- [ ] **Comparar Desktop vs Mobile** — degradação aceitável?
- [ ] **Relatório final PoC** — tabela comparativa, evidências, recomendação Go/No-Go
- [ ] **Registrar decisão em DECISOES.md** — arquitetura, modelo, framework aprovados
- [ ] **Atualizar ARQUITETURA.md** com arquitetura validada

**Critério de conclusão (Go):** Pelo menos 1 pipeline atinge:
- Precisão linha > 70% (ground truth 7+10 gravações)
- Latência p95 < 500ms mobile mid-range
- Recall repetição > 50%, retorno > 40%
- Funcionamento offline confirmado
- 0 crashes 1h contínuo

---

### 4. Desenvolvimento do Aplicativo
**Status:** ⏳ **Aguarda Etapa 3 Go** (infraestrutura Android preexistente; APK debug recompilado em 14/12/2026, ainda não validado em dispositivo)

- [ ] Configuração de projeto Android (Kotlin + CMake + NDK)
- [ ] Core C++ JNI: `audio/`, `alignment/`, `models/` modules
- [ ] Foreground Service `AlignmentService` com thread áudio priority
- [ ] Room database: Music, Section, Line, SyncPoint, Setlist
- [ ] Parser: Texto simples, ChordPro (MVP); PDF v1.1
- [ ] UI Compose: `PresentationActivity`, `LyricsRenderer`, `SyncViewModel`
- [ ] Testes automatizados: unit (core), integration (pipeline áudio→alignment→UI)
- [ ] Build CI/CD: GitHub Actions (lint, test, assembleDebug)

**Critério de conclusão:** App funcional em dispositivo, acompanhando letras em tempo real offline, com interface de apresentação usável.

---

### 5. Importação e Gerenciamento de Músicas
**Status:** ⏳ **Paralelo pós-Etapa 4 base**

- [ ] Parser robusto: Texto simples (delimitadores), ChordPro (tags), PDF (text extraction)
- [ ] Editor metadados: Título, artista, tom, BPM, estrutura (verse/chorus/bridge)
- [ ] Biblioteca: Listagem, busca (título/artista), filtros (tom), ordenação, favoritos
- [ ] Edição letra + sincronização manual (fallback): Timestamps por linha/palavra
- [ ] Exportação/backup: JSON proprietário v1 + versão schema
- [ ] Validação com usuários reais (5+ cantores)

**Critério de conclusão:** Usuário consegue importar, organizar e editar músicas sem fricção.

---

### 6. Modo de Apresentação
**Status:** ⏳ **Paralelo pós-Etapa 4 base**

- [ ] Tela cheia, alto contraste, fonte configurável (12–32pt, TalkBack)
- [ ] Visualização: Rolagem suave, destaque linha/palavra atual, paginação por seção
- [ ] Controles: Play/pause, salto seção (verse/chorus), reinício, sensibilidade microfone
- [ ] Modo "setlist": Sequência músicas com transição automática/manual
- [ ] Orientação retrato/paisagem (Compose `BoxWithConstraints`)
- [ ] Bloqueio tela/notificações (`FLAG_KEEP_SCREEN_ON`, `NotificationManager.Policy`)
- [ ] Teste condições palco: Brilho máximo, distância 1–2m, iluminação variada

**Critério de conclusão:** Modo apresentação usável em ensaio real sem intervenção técnica.

---

### 7. Sincronização Inteligente (Evolução Contínua)
**Status:** ⏳ **Pós-Etapa 4 — Iterativo**

- [ ] Detecção robusta: Repetição, salto, rubato, prolongamento, improvisação
- [ ] Recuperação automática após perda de sincronia (confiança baixa → realinha)
- [ ] Confiança do modelo exibida (indicador visual sutil: verde/amarelo/vermelho)
- [ ] Calibração opcional por voz do usuário (30s onboarding; v1.1)
- [ ] Suporte a múltiplos cantores (duetos, corais) — futuro (v2.0)
- [ ] Aprendizado contínuo local (opcional, preservando privacidade) — pesquisa

**Critério de conclusão:** Acompanhamento resiliente às variações reais de performance.

---

### 8. Testes em Situações Reais
**Status:** ⏳ **Requer Etapa 6 funcional**

- [ ] Testes em ensaios com banda completa (3+ sessões)
- [ ] Testes em apresentações reais pequeno porte (casamentos, eventos)
- [ ] Coleta feedback qualitativo (UX, confiança) + quantitativo (latência, precisão, bateria)
- [ ] Medição campo: Latência, precisão, bateria, estabilidade, temperatura
- [ ] Correção bugs e ajustes UX baseados em uso real
- [ ] Testes acessibilidade: TalkBack, fonte dinâmica, contraste

**Critério de conclusão:** App validado em condições de uso real por múltiplos cantores.

---

### 9. Otimização e Publicação
**Status:** ⏳ **Requer Etapa 8 concluída**

- [ ] Otimização performance: Memória, CPU, bateria, tamanho APK (App Bundle, dynamic delivery)
- [ ] Polimento UX/UI: Animações, transições, feedback háptico, onboarding refinado
- [ ] Documentação usuário: Manual, FAQ, vídeos tutoriais (PT-BR + EN)
- [ ] Preparação stores: Play Store (signed bundle, privacy policy, screenshots)
- [ ] Estratégia distribuição: Gratuito v1; freemium/open source avaliar v1.1
- [ ] Lançamento v1.0 (staged rollout 5% → 100%)
- [ ] Monitoramento pós-lançamento: Crashlytics, Play Console vitals, feedback users

**Critério de conclusão:** v1.0 publicado e estável (crash-free rate > 99.5%, ANR < 0.1%).

---

## Observações

- Etapas 1–3 são **obrigatórias e sequenciais**. Não inicie etapa 4 sem validação da etapa 3 (Go/No-Go documentado).
- Etapas 5–7 podem ter desenvolvimento paralelo após etapa 4 base pronta (core pipeline estável).
- Etapa 8 requer etapa 6 funcional (modo apresentação usável).
- Etapa 9 requer etapa 8 concluída (validado em campo).
- Qualquer mudança de escopo deve ser registrada em DECISOES.md e refletida aqui.
- **Próximo marco crítico:** Exportação do modelo wav2vec2 ONNX em máquina compatível → Execução da inferência real na PoC → Decisão Go/No-Go.

---

## Cronograma Estimado (Pós-Exportação do Modelo)

| Etapa | Duração | Início Estimado | Fim Estimado | Dependências |
|-------|---------|-----------------|--------------|--------------|
| 3. PoC (validação real) | 2 semanas | Pós-exportação modelo | +2 sem | Modelo ONNX em `poc/models/` |
| 4. Dev App | 8–12 semanas | Pós-PoC Go | +11–15 sem | PoC Go |
| 5. Importação | 4 semanas | Paralelo Et.4 | +15–19 sem | Et.4 base |
| 6. Apresentação | 4 semanas | Paralelo Et.4 | +15–19 sem | Et.4 base |
| 7. Sync Inteligente | Contínuo | Pós-Et.4 | Contínuo | Et.4 core |
| 8. Testes Campo | 4 semanas | Pós-Et.6 | +19–23 sem | Et.6 |
| 9. Otimização/Pub | 3 semanas | Pós-Et.8 | +22–26 sem | Et.8 |
| **Total MVP** | **~6–7 meses** | | | |

*Estimativas baseadas em equipe 2–3 devs (1 Android/Kotlin, 1 C++/JNI, 1 ML/PoC). Ajustar conforme recursos.*