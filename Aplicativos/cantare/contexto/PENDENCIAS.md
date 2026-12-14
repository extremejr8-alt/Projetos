# PENDENCIAS.md — Cantare

## Questões em Aberto

Toda dúvida técnica, dependência externa, risco ou decisão pendente deve ser registrada aqui. Quando resolvida, mova para DECISOES.md com referência.

---

### PEND-001: Plataforma Inicial
- **Status:** Aberta
- **Pergunta:** Qual plataforma desenvolver primeiro: Android, iOS, ou ambas simultaneamente via cross-platform?
- **Contexto:** ROADMAP etapa 2-3 definirão com base em viabilidade técnica de áudio.
- **Dependências:** Avaliação de APIs de áudio (AAudio/Oboe vs. AudioToolbox), latência real, ferramentas de ML mobile (TFLite, Core ML, ONNX).
- **Critério de decisão:** PoC funcional com latência < 200ms e precisão > 80% em dispositivo representativo.
- **Responsável:** Pesquisa técnica (etapa 2).
- **Prazo:** Antes de iniciar etapa 3.

---

### PEND-002: Stack Tecnológica (Framework + Linguagem)
- **Status:** Aberta
- **Pergunta:** React Native, Flutter, Kotlin Multiplatform, nativo, ou outro?
- **Contexto:** Decisão acoplada à PEND-001. O pipeline de áudio/nativo dita viabilidade.
- **Dependências:** PEND-001, PEND-003, PEND-004.
- **Critério de decisão:** Facilidade de integrar código nativo de áudio/ML + produtividade UI + manutenibilidade.
- **Responsável:** Definição de arquitetura (etapa 3).
- **Prazo:** Após PoC validada.

---

### PEND-003: Estratégia de Reconhecimento Vocal Cantado
- **Status:** Aberta
- **Pergunta:** Qual abordagem técnica para "ouvir a voz e saber onde está na letra"?
- **Opções principais:**
  1. Forced Alignment (MFA-style) com modelo acústico cantado.
  2. Pitch/Note Tracking + DTW com template melódico.
  3. ASR cantado end-to-end (Whisper fine-tuned) + alinhamento.
  4. Híbrido: Onset detection + embedding fonético + matching.
  5. Keyword/phrase spotting nas palavras-chave da letra.
- **Contexto:** Letra conhecida previamente (DEC-007). Offline obrigatório (DEC-006).
- **Dependências:** Disponibilidade de modelos pré-treinados para canto (poucos, baixa qualidade), capacidade de treino próprio, latência em mobile.
- **Critério de decisão:** PoC comparativo (etapa 2) medindo precisão, latência, tamanho, robustez a ruído.
- **Responsável:** Pesquisa técnica (etapa 2).
- **Prazo:** Antes de etapa 3.

---

### PEND-004: Formato de Importação das Letras
- **Status:** Aberta
- **Pergunta:** Quais formatos suportar no MVP e como padronizar internamente?
- **Opções:** Texto simples (com marcadores), ChordPro, PDF (texto/OCR), MusicXML, JSON proprietário.
- **Contexto:** Usuários têm letras em formatos variados. Parser robusto é crítico para UX.
- **Dependências:** Definição de estrutura interna da música (metadados, seções, sincronização manual).
- **Critério de decisão:** Suportar mínimo: texto simples + ChordPro. PDF como stretch goal. MusicXML se demanda real.
- **Responsável:** Etapa 5 (importação), mas definição de schema interno necessária antes.
- **Prazo:** Antes de etapa 4 (desenvolvimento app).

---

### PEND-005: Necessidade de Calibração Individual da Voz
- **Status:** Aberta
- **Pergunta:** O sistema precisa de "treino" ou calibração por cantor para funcionar bem?
- **Cenários:**
  - Zero-shot: Funciona para qualquer voz sem configuração (ideal).
  - Calibração leve: 30s-1min cantando escalas/trechos conhecidos.
  - Perfil de voz: Modelo adaptado por usuário (privacidade: só local).
- **Contexto:** Variação de timbre, técnica, dicção, extensão vocal afeta ASR/alignment.
- **Dependências:** Resultados da PoC (PEND-003) com vozes diversas.
- **Critério de decisão:** Se precisão zero-shot < 80% em vozes variadas, calibração leve obrigatória no onboarding.
- **Responsável:** Validação PoC (etapa 3).
- **Prazo:** Após PoC com múltiplas vozes.

---

### PEND-006: Funcionamento Completamente Offline
- **Status:** Aberta (parcialmente decidida — DEC-006)
- **Pergunta:** Quais partes *podem* ser online opcionalmente sem quebrar a apresentação?
- **Itens a definir:**
  - Download de modelos atualizados (Wi-Fi, background).
  - Sincronização de biblioteca entre dispositivos (cloud opcional).
  - Telemetria anônima opt-in (crashes, métricas de performance).
  - Busca de letras/metadados online (importação assistida).
- **Contexto:** DEC-006 define core 100% offline. Itens acima são "quality of life".
- **Dependências:** Arquitetura de dados (local-first), política de privacidade.
- **Critério de decisão:** Tudo que não seja core de apresentação = online opcional, default off.
- **Responsável:** Definição de arquitetura (etapa 3-4).
- **Prazo:** Antes de etapa 4.

---

### PEND-007: Requisitos de Desempenho e Latência
- **Status:** Aberta (metas definidas, validação pendente)
- **Metas atuais (STATUS.md):**
  - Latência fim-a-fim: < 200ms (ideal < 100ms)
  - Precisão posição: > 80% (ideal > 95%)
  - Bateria: < 20%/h (ideal < 10%)
  - Tamanho app: < 100MB
  - Inicialização: < 3s
- **Pergunta:** Estas metas são realistas no hardware alvo? Precisam ajuste?
- **Contexto:** Hardware alvo = smartphones médios (Snapdragon 7xx / A14+ / equivalente).
- **Dependências:** PoC (PEND-003) em dispositivo real.
- **Critério de decisão:** Medição real em PoC. Se inalcançável, reduzir escopo (ex: menos modelos, simplificar UI) ou ajustar metas.
- **Responsável:** Validação PoC (etapa 3).
- **Prazo:** Etapa 3.

---

### PEND-008: Interface de Apresentação
- **Status:** Aberta
- **Perguntas:**
  - Rolagem contínua vs. paginação por seção?
  - Destaque: linha inteira, palavra a palavra, ou karaokê sílaba a sílaba?
  - Controles visíveis durante apresentação ou apenas gestos/atalhos?
  - Informações visuais: tempo decorrido, próxima seção, confiança do sistema?
  - Modo "setlist": transição automática vs. manual?
- **Contexto:** UX crítica. Cantor não pode ler manual nem pensar na interface.
- **Dependências:** Testes com usuários reais (etapa 8), mas protótipo necessário antes (etapa 6).
- **Critério de decisão:** Protótipo usável testado em ensaio real. Iteração rápida.
- **Responsável:** Etapa 6 (modo apresentação), com protótipo em etapa 4.
- **Prazo:** Etapa 4-6.

---

### PEND-009: Suporte a Múltiplos Idiomas (Letras e Interface)
- **Status:** Aberta
- **Pergunta:** MVP só PT-BR? Quais idiomas de letra o alignment deve suportar?
- **Contexto:** Modelos de alignment/ASR têm performance variada por idioma. Fonemas diferentes.
- **Dependências:** Escolha da estratégia de reconhecimento (PEND-003).
- **Critério de decisão:** Iniciar com PT-BR + EN (maior cobertura de modelos). Outros sob demanda.
- **Responsável:** Etapa 3-4.
- **Prazo:** Antes de etapa 5 (importação).

---

### PEND-010: Distribuição e Licenciamento
- **Status:** Aberta
- **Pergunta:** App gratuito, freemium, pago, open source? Play Store, F-Droid, GitHub Releases?
- **Contexto:** Modelos ML podem ter licenças restritivas (ex: CC-BY-NC, GPL). Tamanho do binário afeta distribuição.
- **Dependências:** Escolha de modelos (PEND-003), tamanho final do app.
- **Critério de decisão:** Definir antes de lançamento (etapa 9). MVP pode ser distribuição direta (APK/IPA) para testadores.
- **Responsável:** Etapa 8-9.
- **Prazo:** Antes de etapa 9.

---

## Como Usar Este Arquivo

- **Adicione** novas pendências conforme surgirem (PEND-011, PEND-012...).
- **Atualize** status quando houver progresso.
- **Resolva** movendo para DECISOES.md com número DEC-XXX correspondente.
- **Não apague** pendências resolvidas — marque como "Resolvida (ver DEC-XXX)" para histórico.