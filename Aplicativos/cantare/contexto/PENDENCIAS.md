# PENDENCIAS.md — Cantare

## Questões em Aberto

### PEND-015: Validar APK debug em dispositivo
- **Status:** 🔄 Aberta
- **Pergunta:** O APK instala e inicia corretamente em um dispositivo Android API 24+?
- **Contexto:** Build `assembleDebug` concluído, sem teste de instalação/execução.
- **Dependências:** Dispositivo Android ou emulador disponível.
- **Critério de decisão:** Instalar APK, abrir app, verificar tela e logs sem crash.
- **Responsável:** Validação Android.
- **Prazo:** Antes de distribuir APK a testadores.

---

Toda dúvida técnica, dependência externa, risco ou decisão pendente deve ser registrada aqui. Quando resolvida, mova para DECISOES.md com referência.

---

Toda dúvida técnica, dependência externa, risco ou decisão pendente deve ser registrada aqui. Quando resolvida, mova para DECISOES.md com referência.

---

### PEND-001: Plataforma Inicial
- **Status:** ✅ **Resolvida (ver DEC-009)**
- **Pergunta:** Qual plataforma desenvolver primeiro: Android, iOS, ou ambas simultaneamente via cross-platform?
- **Decisão:** **Android nativo (Kotlin + C++ JNI)** — melhor pipeline áudio/ML, controle total thread, integração direta whisper.cpp/NeMo-Speech.cpp.
- **Contexto:** ROADMAP etapa 2-3 definirão com base em viabilidade técnica de áudio.
- **Dependências:** Avaliação de APIs de áudio (AAudio/Oboe), latência real, ferramentas de ML mobile (TFLite, ONNX, GGML).
- **Critério de decisão:** PoC funcional com latência < 200ms e precisão > 80% em dispositivo representativo.
- **Responsável:** Pesquisa técnica (etapa 2) — **CONCLUÍDA**.
- **Prazo:** **Aprovado pelo usuário (DEC-009)**.

---

### PEND-002: Stack Tecnológica (Framework + Linguagem)
- **Status:** ✅ **Resolvida (ver DEC-009, DEC-010, DEC-012)**
- **Pergunta:** React Native, Flutter, Kotlin Multiplatform, nativo, ou outro?
- **Decisão:** **Android nativo (Kotlin) + Core C++ via JNI** para pipeline áudio/ML; Compose para UI.
- **Contexto:** Decisão acoplada à PEND-001. O pipeline de áudio/nativo dita viabilidade.
- **Dependências:** PEND-001, PEND-003, PEND-004.
- **Critério de decisão:** Facilidade de integrar código nativo de áudio/ML + produtividade UI + manutenibilidade.
- **Responsável:** Definição de arquitetura (etapa 3) — **APROVADA**.
- **Prazo:** **Aprovado pelo usuário (DEC-009, DEC-010, DEC-012)**.

---

### PEND-003: Estratégia de Reconhecimento Vocal Cantado
- **Status:** 🟡 **Parcialmente resolvida (DEC-010, DEC-011) — Validação PoC pendente**
- **Pergunta:** Qual abordagem técnica para "ouvir a voz e saber onde está na letra"?
- **Decisão Primária (DEC-010):** **wav2vec2 CTC + Forced Alignment (Viterbi) com letra conhecida** — aproveita DEC-007, preciso, streaming, quantizável.
- **Decisão Secundária (DEC-011):** **Nemotron 3.5 ASR Streaming 0.6B via NeMo-Speech.cpp** — streaming nativo, PT-BR pronto, maior risco canto.
- **Opções avaliadas e descartadas para MVP:** ASR cantado end-to-end (Whisper fine-tuned — dados insuficientes), Pitch+DTW puro (menos preciso), Keyword spotting (navegação limitada).
- **Contexto:** Letra conhecida previamente (DEC-007). Offline obrigatório (DEC-006).
- **Dependências:** Disponibilidade modelos wav2vec2 PT-BR (ex: `jonatasgrosman/wav2vec2-large-xlsr-53-portuguese`), capacidade export ONNX/TFLite, latência mobile.
- **Critério de decisão:** PoC comparativo (etapa 3) medindo precisão, latência, tamanho, robustez a ruído.
- **Responsável:** Validação PoC (etapa 3).
- **Prazo:** **Fim da PoC (3 semanas pós-aprovação)**.

---

### PEND-004: Formato de Importação das Letras
- **Status:** 🔄 **Aberta — Definição necessária antes Etapa 4**
- **Pergunta:** Quais formatos suportar no MVP e como padronizar internamente?
- **Recomendação pesquisa:** MVP = Texto simples (delimitadores `[verse]`, `[chorus]`) + ChordPro. PDF stretch goal v1.1. MusicXML rejeitado.
- **Schema interno proposto:** JSON com `Music {id, title, artist, key, bpm, sections: Section[{type, lines: Line[{text, sync_ms?}]}]}`.
- **Contexto:** Usuários têm letras em formatos variados. Parser robusto é crítico para UX.
- **Dependências:** Definição de estrutura interna da música (metadados, seções, sincronização manual).
- **Critério de decisão:** Suportar mínimo: texto simples + ChordPro. Parser extensível para futuros formatos.
- **Responsável:** Etapa 5 (importação), mas definição de schema interno necessária antes.
- **Prazo:** Antes de etapa 4 (desenvolvimento app).

---

### PEND-005: Necessidade de Calibração Individual da Voz
- **Status:** ❓ **Indefinida — Depende de resultados PoC**
- **Pergunta:** O sistema precisa de "treino" ou calibração por cantor para funcionar bem?
- **Cenários:**
  - Zero-shot: Funciona para qualquer voz sem configuração (ideal).
  - Calibração leve: 30s-1min cantando escalas/trechos conhecidos.
  - Perfil de voz: Modelo adaptado por usuário (privacidade: só local).
- **Contexto:** Variação de timbre, técnica, dicção, extensão vocal afeta ASR/alignment.
- **Dependências:** Resultados da PoC (PEND-003) com vozes diversas (mínimo 3 cantores diferentes).
- **Critério de decisão:** Se precisão zero-shot < 80% em vozes variadas, calibração leve obrigatória no onboarding.
- **Responsável:** Validação PoC (etapa 3).
- **Prazo:** Após PoC com múltiplas vozes.

---

### PEND-006: Funcionamento Completamente Offline
- **Status:** ✅ **Parcialmente decidida (DEC-006, DEC-014) — Detalhes pendentes**
- **Pergunta:** Quais partes *podem* ser online opcionalmente sem quebrar a apresentação?
- **Itens a definir:**
  - [ ] Download de modelos atualizados (Wi-Fi, background) — **Recomendado: Sim, opt-in, fallback embutido**
  - [ ] Sincronização de biblioteca entre dispositivos (cloud opcional) — **Recomendado: Não no MVP, v1.1**
  - [ ] Telemetria anônima opt-in (crashes, métricas de performance) — **Recomendado: Sim, agregado, zero áudio**
  - [ ] Busca de letras/metadados online (importação assistida) — **Recomendado: Sim, apenas importação, não core**
- **Contexto:** DEC-006 define core 100% offline. Itens acima são "quality of life".
- **Dependências:** Arquitetura de dados (local-first), política de privacidade.
- **Critério de decisão:** Tudo que não seja core de apresentação = online opcional, default off.
- **Responsável:** Definição de arquitetura (etapa 3-4).
- **Prazo:** Antes de etapa 4.

---

### PEND-007: Requisitos de Desempenho e Latência
- **Status:** 🟡 **Metas definidas — Validação PoC pendente**
- **Metas atuais (REQUISITOS.md / STATUS.md):**
  - Latência fim-a-fim: < 200ms (ideal < 100ms) — **PoC mínimo: < 500ms**
  - Precisão posição: > 80% (ideal > 95%) — **PoC mínimo: > 70%**
  - Bateria: < 20%/h (ideal < 10%)
  - Tamanho app: < 150MB (incluindo modelos)
  - Inicialização: < 3s
- **Pergunta:** Estas metas são realistas no hardware alvo? Precisam ajuste?
- **Contexto:** Hardware alvo = smartphones médios (Snapdragon 7xx / equivalente).
- **Dependências:** PoC (PEND-003) em dispositivo real.
- **Critério de decisão:** Medição real em PoC. Se inalcançável, reduzir escopo (ex: menos modelos, simplificar UI) ou ajustar metas.
- **Responsável:** Validação PoC (etapa 3).
- **Prazo:** Fim etapa 3.

---

### PEND-008: Interface de Apresentação
- **Status:** 🔄 **Aberta — Protótipo necessário Etapa 6**
- **Perguntas:**
  - Rolagem contínua vs. paginação por seção? — **Recomendação: Contínua com snap para seção**
  - Destaque: linha inteira, palavra a palavra, ou karaokê sílaba a sílaba? — **MVP: Linha inteira; v1.1: palavra**
  - Controles visíveis durante apresentação ou apenas gestos/atalhos? — **Gestos (swipe) + botão flutuante discreto**
  - Informações visuais: tempo decorrido, próxima seção, confiança do sistema? — **Sim: tempo + próxima seção + indicador confiança sutil**
  - Modo "setlist": transição automática vs. manual? — **Manual v1; automática v1.1**
- **Contexto:** UX crítica. Cantor não pode ler manual nem pensar na interface.
- **Dependências:** Testes com usuários reais (etapa 8), mas protótipo necessário antes (etapa 6).
- **Critério de decisão:** Protótipo usável testado em ensaio real. Iteração rápida.
- **Responsável:** Etapa 6 (modo apresentação), com protótipo em etapa 4.
- **Prazo:** Etapa 4-6.

---

### PEND-009: Suporte a Múltiplos Idiomas (Letras e Interface)
- **Status:** 🔄 **Aberta — Definição MVP necessária**
- **Pergunta:** MVP só PT-BR? Quais idiomas de letra o alignment deve suportar?
- **Recomendação pesquisa:** Iniciar com **PT-BR + EN** (maior cobertura modelos wav2vec2/Whisper). Interface PT-BR only v1; i18n ready.
- **Contexto:** Modelos de alignment/ASR têm performance variada por idioma. Fonemas diferentes.
- **Dependências:** Escolha da estratégia de reconhecimento (PEND-003) — wav2vec2 xlsr-53 suporta 53 idiomas.
- **Critério de decisão:** MVP PT-BR; EN se modelo alignment disponível; outros sob demanda.
- **Responsável:** Etapa 3-4.
- **Prazo:** Antes de etapa 5 (importação).

---

### PEND-010: Distribuição e Licenciamento
- **Status:** ❓ **Aberta — Decisão pré-lançamento**
- **Pergunta:** App gratuito, freemium, pago, open source? Play Store, F-Droid, GitHub Releases?
- **Contexto:** Modelos ML podem ter licenças restritivas (ex: CC-BY-NC, GPL). Tamanho do binário afeta distribuição.
- **Recomendação pesquisa:** Core Apache-2.0 (próprio), modelos GGUF/ONNX com licenças permissivas (MIT/Apache). **Gratuito v1** para adoção; monetização v1.1 se viável.
- **Dependências:** Escolha de modelos (PEND-003), tamanho final do app, licenças modelos escolhidos.
- **Critério de decisão:** Definir antes de lançamento (etapa 9). MVP pode ser distribuição direta (APK) para testadores.
- **Responsável:** Etapa 8-9.
- **Prazo:** Antes de etapa 9.

---

### PEND-011: Licença Essentia (AGPLv3) — Risco Jurídico
- **Status:** ✅ **Resolvida (ver DEC-014)**
- **Pergunta:** Como usar algoritmos DSP da Essentia (onset, pitch) sem contaminar licença do app?
- **Decisão (DEC-014):** **Não utilizar Essentia sem verificar condições de licenciamento. Investigar alternativas permissivas. Avaliar reimplementação própria de DSP apenas quando tecnicamente justificável. Não assumir que todas as funcionalidades da biblioteca possuem as mesmas condições de licença. Registrar dependências e licenças utilizadas.**
- **Contexto:** Essentia é AGPLv3 — link estático exige open source do app inteiro.
- **Dependências:** Necessidade de onset/pitch detection no pipeline (fallback DTW, validação FA).
- **Critério de decisão:** Zero risco AGPL. Reimplementação leve (<500 LOC C++) de OnsetDetection/PitchYinFFT em C++ próprio sob Apache-2.0 é preferível.
- **Responsável:** Arquitetura (etapa 3) — **DECISÃO NECESSÁRIA ANTES DE PoC MOBILE**.
- **Prazo:** **Resolvido (DEC-014)**.

---

### PEND-012: Modelo wav2vec2 PT-BR para Forced Alignment
- **Status:** 🔄 **Aberta — Validação técnica necessária**
- **Pergunta:** Qual modelo wav2vec2 PT-BR usar para FA? Existe modelo alignment pronto (torchaudio pipeline) ou precisa fine-tuning?
- **Opções:**
  - `jonatasgrosman/wav2vec2-large-xlsr-53-portuguese` (Hugging Face) — ASR fine-tuned Common Voice PT-BR; precisa adapter para FA (CTC + lexicon).
  - `facebook/wav2vec2-large-xlsr-53` (multilíngue) + G2P PT-BR custom — Mais flexível, mais trabalho.
  - Torchaudio `WAV2VEC2_ASR_LARGE_LV60K_960H` — Só EN; não serve PT-BR.
  - Treino próprio wav2vec2 CTC PT-BR — Requer dataset anotado (não disponível público).
- **Contexto:** FA requer modelo acústico + lexicon (G2P) + decoder Viterbi. Modelo deve emitir probs por frame (CTC).
- **Dependências:** PEND-003 (estratégia FA), disponibilidade modelo Hugging Face, export ONNX/TFLite.
- **Critério de decisão:** Modelo que rode mobile (ONNX/TFLite), suporte PT-BR, emita logits CTC/frame.
- **Responsável:** PoC (etapa 3) — testar 2–3 candidatos.
- **Prazo:** Início PoC.

---

### PEND-013: Source Separation Leve para Ruído Instrumentos
- **Status:** 🔄 **Aberta — Trade-off precisão vs recursos**
- **Pergunta:** Incluir source separation (ex: RNNoise, Demucs tiny) no pipeline para isolar voz de instrumentos?
- **Opções:**
  - **RNNoise** (~6MB, C, real-time, denoise mais que separation) — **Leve, roda mobile**
  - **Demucs tiny** (~50MB, separação 4 stems) — **Pesado, latência alta mobile**
  - **Sem separation** — Confiar em VAD + FA robustez; **Baseline PoC**
- **Contexto:** Ruído instrumentos (SNR 5–15dB) é cenário real principal (PEND-007, H5).
- **Dependências:** Resultados PoC sem separation (baseline) → se precisão < 60% SNR 10dB, avaliar RNNoise.
- **Critério de decisão:** Se baseline falha H5, adicionar RNNoise (baixo custo). Demucs só se RNNoise insuficiente.
- **Responsável:** PoC (etapa 3).
- **Prazo:** Fim PoC.

---

### PEND-014: Gravações Reais de Validação
- **Status:** 🔴 **Crítica — Bloqueador para validação real**
- **Pergunta:** Obter 10 gravações reais de cantora PT-BR com ground truth anotado.
- **Cenários necessários:**
  1. Canto normal (andamento estável)
  2. Repetição de refrão (2-3x)
  3. Retorno a estrofe anterior
  4. Salto de versos
  5. Fermatas/alongamento
  6. Rubato (variação tempo)
  7. Backing track (violão, SNR ~15dB)
  8. Banda completa (SNR ~5-10dB)
  9. Microfone longe / ruído sala
  10. Improvisação leve
- **Formato ground truth:** JSON com `{inicio_ms, fim_ms, linha_idx, tipo: "normal"|"repeticao"|"retorno"|"salto"|"improviso"}`
- **Dependências:** Disponibilidade de cantora, ambiente de gravação, anotação manual ground truth.
- **Critério de decisão:** Mínimo 5 gravações para validação inicial; 10 para Go/No-Go final.
- **Responsável:** Usuário / PoC (etapa 3).
- **Prazo:** **Início da Semana 2 da PoC**.

---

## Como Usar Este Arquivo

- **Adicione** novas pendências conforme surgirem (PEND-015, PEND-016...).
- **Atualize** status quando houver progresso (🟡 Em andamento, ✅ Resolvida, 🔴 Crítica, 🔄 Aberta).
- **Resolva** movendo para DECISOES.md com número DEC-XXX correspondente.
- **Não apague** pendências resolvidas — marque como "Resolvida (ver DEC-XXX)" para histórico.