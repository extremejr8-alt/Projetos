# DECISOES.md — Cantare

## Registro de Decisões Técnicas

Toda decisão técnica relevante deve ser registrada aqui com: **data**, **contexto**, **alternativas consideradas**, **decisão**, **justificativa** e **impacto**.

---

### DEC-001: Nome do Projeto
- **Data:** 14/12/2026
- **Contexto:** Necessidade de identidade para o aplicativo de acompanhamento vocal.
- **Alternativas:** Cantare, VocalSync, LyricFollow, AutoCanto, SongTrack.
- **Decisão:** **Cantare** (latim: "cantar", infinitivo; imperativo: "cante").
- **Justificativa:** Curto, sonoro, significado direto, disponível como marca em contextos relevantes.
- **Impacto:** Nome definitivo para branding, package ID, repositório.

---

### DEC-002: Objetivo Central
- **Data:** 14/12/2026
- **Contexto:** Definição do problema principal a resolver.
- **Alternativas:** 
  - A) Karaokê com scroll automático.
  - B) Acompanhamento de letra por reconhecimento vocal cantado.
  - C) Metrônomo visual para cantores.
  - D) Gravador de ensaios com marcação de letra.
- **Decisão:** **B) Acompanhamento automático de letras pela voz da cantora em tempo real.**
- **Justificativa:** Diferencial de mercado, resolve dor real (mãos livres, adaptação a performance), base técnica desafiadora mas viável.
- **Impacto:** Direciona toda arquitetura para pipeline de áudio → alinhamento → UI sincronizada.

---

### DEC-003: Prioridade: Funcionamento Confiável Durante Apresentações
- **Data:** 14/12/2026
- **Contexto:** Trade-offs entre features, plataformas, qualidade.
- **Alternativas:** 
  - Priorizar número de features (importação, setlist, temas, cloud sync).
  - Priorizar plataformas (Android + iOS + Desktop simultâneo).
  - Priorizar confiabilidade do core (acompanhamento) em uma plataforma.
- **Decisão:** **Confiabilidade do acompanhamento vocal > número de features > multiplataforma.**
- **Justificativa:** Se o core falha no palco, o app não serve. MVP deve fazer uma coisa bem feita.
- **Impacto:** Escopo reduzido para v1. Recursos secundários (setlist, cloud, multi-idioma) postergados.

---

### DEC-004: Desenvolvimento Iniciado pela Prova de Conceito (PoC)
- **Data:** 14/12/2026
- **Contexto:** Incerteza técnica sobre viabilidade de reconhecimento vocal cantado em dispositivo móvel offline.
- **Alternativas:** 
  - Iniciar desenvolvimento full-stack (app + backend + modelo) assumindo viabilidade.
  - Fazer PoC isolada do core de áudio antes de qualquer código de app.
  - Comprar/licenciar SDK de terceiros.
- **Decisão:** **PoC isolada do pipeline de áudio (captura → alinhamento → posição) antes de construir o aplicativo.**
- **Justificativa:** Risco técnico alto. Falha na PoC = redirecionamento ou cancelamento precoce. Sucesso = base para arquitetura.
- **Impacto:** Atraso aparente no "app visível", mas redução drástica de risco. Cronograma realista só após PoC.

---

### DEC-005: Arquitetura Ainda Não Definida
- **Data:** 14/12/2026
- **Contexto:** Múltiplas opções viáveis para plataforma, framework, modelo de ML, pipeline de áudio.
- **Alternativas:** Ver ARQUITETURA.md para lista completa.
- **Decisão:** **Nenhuma decisão de arquitetura tomada. Aguarda validação técnica na PoC (ROADMAP etapas 2-3).**
- **Justificativa:** Escolha prematura geraria retrabalho. Decisão baseada em evidências (latência, precisão, tamanho, bateria) medida em dispositivo real.
- **Impacto:** Todos os documentos de arquitetura mantêm alternativas abertas. DECISOES.md será atualizado quando houver escolha.

---

### DEC-006: Funcionamento Offline Obrigatório Durante Apresentação
- **Data:** 14/12/2026
- **Contexto:** Cenário de uso real (palco) frequentemente sem internet confiável.
- **Alternativas:** 
  - Online-first com cache offline.
  - Híbrido: online para melhoria, offline funcional.
  - 100% offline sempre.
- **Decisão:** **100% offline durante apresentação. Melhorias online (atualização de modelos, sync biblioteca) apenas opcionais e em background.**
- **Justificativa:** Confiabilidade zero-dependência. Privacidade (áudio nunca sai do dispositivo). Simplicidade operacional.
- **Impacto:** Modelos embutidos no binário. Tamanho do app maior. Atualizações de modelo via release de app ou download opcional.

---

### DEC-007: Letra Conhecida Previamente (Forced Alignment / Lyric-Guided)
- **Data:** 14/12/2026
- **Contexto:** Usuário importa a letra antes da apresentação.
- **Alternativas:** 
  - ASR aberto (reconhece qualquer fala/canto).
  - Alinhamento guiado por letra conhecida (forced alignment, lyric alignment).
- **Decisão:** **Abordagem baseada em letra conhecida (forced alignment / lyric-guided alignment).**
- **Justificativa:** Problema muito mais tratado (alinhamento vs. reconhecimento livre). Precisão muito maior. Modelo menor/mais rápido. Evita alucinações de ASR.
- **Impacto:** Pipeline assume letra como entrada. Necessita importação robusta. ASR aberto só se necessário para letras não importadas (futuro).

---

### DEC-008: Privacidade: Áudio Nunca Sai do Dispositivo
- **Data:** 14/12/2026
- **Contexto:** LGPD, GDPR, expectativa de usuários, sensibilidade de dados de voz.
- **Alternativas:** 
  - Enviar áudio para nuvem para processamento pesado.
  - Processamento local com telemetria anônima.
  - Processamento 100% local, zero telemetria de áudio.
- **Decisão:** **Processamento 100% local. Nenhum áudio bruto, features ou transcrição sai do dispositivo sem consentimento explícito e informado.**
- **Justificativa:** Confiança do usuário. Conformidade legal. Funcionamento offline alinhado.
- **Impacto:** Modelos devem rodar no dispositivo. Limita tamanho/complexidade do modelo. Telemetria apenas métricas agregadas opt-in (crashes, latência média).

---

## Recomendações da Pesquisa — **Aguardam Aprovação do Usuário para Virar DEC-009+**

> **NOTA:** As recomendações abaixo são baseadas na pesquisa técnica documentada em `docs/PESQUISA-TECNICA.md` e `contexto/ARQUITETURA.md`. **Não são decisões definitivas** até aprovação explícita do usuário. Após aprovação, serão movidas para o formato DEC-XXX acima.

### REC-001: Plataforma Inicial — Android Nativo (Kotlin + C++ JNI)
- **Recomendação:** Desenvolver core em C++ (whisper.cpp, wav2vec2 FA, Nemotron wrapper) + JNI para Kotlin/Android.
- **Justificativa:** Controle total thread áudio (AAudio high priority), integração direta modelos C++, NNAPI/GPU delegate, menor overhead, tamanho APK menor.
- **Alternativas consideradas:** Flutter (FFI), React Native (JSI), Kotlin Multiplatform — todas com maior latência/overhead para áudio real-time.
- **Pré-condição:** Aprovação para iniciar PoC Android nativo.

### REC-002: Abordagem Primária de Alinhamento — wav2vec2 CTC + Forced Alignment (Viterbi)
- **Recomendação:** Usar modelo acústico wav2vec2 (PT-BR) + CTC decoding com lexicon fixo (letra conhecida) via algoritmo Viterbi.
- **Justificativa:** Aproveita DEC-007 (letra conhecida), precisão superior a ASR aberto em canto, streaming incremental possível, modelo quantizável (~50MB base).
- **Alternativas consideradas:** Whisper+WhisperX (GPU, não streaming nativo), Nemotron Streaming (maior, não validado canto), DTW puro (menos preciso).

### REC-003: Abordagem Secundária (Backup) — Nemotron 3.5 ASR Streaming 0.6B via NeMo-Speech.cpp
- **Recomendação:** Testar Nemotron Streaming (cache-aware FastConformer-RNNT) como alternativa se Primária falhar metas.
- **Justificativa:** Streaming nativo chunks 80–1120ms, PT-BR pronto, arquitetura feita para baixa latência, NeMo-Speech.cpp C++ leve.
- **Risco:** Modelo ~400MB q4_0, não validado em canto, RNRT pode alucinar.

### REC-004: Pipeline de Áudio — Thread Dedicada AAudio/Oboe + Buffer Circular Lock-Free
- **Recomendação:** Captura 16kHz mono → buffer circular → chunks 1.6s (overlap 0.4s) → inferência → callback UI.
- **Justificativa:** Latência mínima (< 50ms áudio), prioridade `THREAD_PRIORITY_URGENT_AUDIO`, controle total concorrência.
- **VAD:** Silero VAD ONNX (~1MB) rodando no mesmo thread ou worker dedicado.

### REC-005: Modelos Quantizados GGUF/ONNX — Tamanho < 150MB Total
- **Recomendação:** whisper.cpp tiny.q5_0 (75MB) + wav2vec2 base ONNX INT8 (~50MB) + Silero VAD (1MB) = ~126MB.
- **Justificativa:** Cabe em RNF-04/RNF-11; quantização INT8/INT4 mantém precisão aceitável (ΔWER < 5% per benchmarks GGML).

### REC-006: Licença Essentia — Usar Apenas Algoritmos DSP via Reimplementação ou Wrapper LGPL
- **Recomendação:** **Não linkar Essentia (AGPLv3) estaticamente.** Reimplementar OnsetDetection, PitchYinFFT em C++ próprio ou usar wrapper LGPL isolado.
- **Justificativa:** AGPLv3 exige open source do app completo se linkado. Risco jurídico inaceitável para app proprietário.

---
## Decisões Técnicas Aprovadas — Etapa 3 (PoC)

### DEC-009: Plataforma Android Nativa
- **Data:** 14/12/2026
- **Contexto:** Definição da plataforma para Prova de Conceito e desenvolvimento.
- **Alternativas:** Android nativo (Kotlin + C++ JNI), Flutter, React Native, Kotlin Multiplatform, iOS nativo.
- **Decisão:** **Android nativo (Kotlin para interface, C++ para processamento de áudio/ML via JNI).**
- **Justificativa:** Controle total de thread de áudio (AAudio/Oboe high priority), integração direta com whisper.cpp/NeMo-Speech.cpp/wav2vec2 ONNX, NNAPI/GPU delegate, menor overhead JNI, APK menor.
- **Impacto:** PoC e MVP desenvolvidos em Android nativo. Core C++ portável para iOS futuro via Objective-C++ wrapper. Arquitetura final validada durante PoC.

### DEC-010: Abordagem Principal de Alinhamento
- **Data:** 14/12/2026
- **Contexto:** Escolha da abordagem experimental primária para acompanhamento vocal.
- **Alternativas:** wav2vec2 CTC + FA (Viterbi), Nemotron Streaming, Whisper+WhisperX, DTW puro, Pitch+DTW.
- **Decisão:** **wav2vec2 com CTC e Forced Alignment baseado em Viterbi como primeira abordagem experimental.**
- **Justificativa:** Aproveita DEC-007 (letra conhecida), precisão superior a ASR aberto em canto, streaming incremental viável, modelo quantizável (~50MB base ONNX INT8), ecossistema maduro.
- **Impacto:** Implementação prioritária no Experimento A. Modelo será avaliado especificamente com canto em PT-BR. Escolha não definitiva antes dos testes PoC.

### DEC-011: Nemotron Streaming como Alternativa
- **Data:** 14/12/2026
- **Contexto:** Necessidade de abordagem alternativa para comparação e fallback.
- **Alternativas:** Nemotron 3.5 ASR Streaming 0.6B, Whisper streaming, Vosk streaming.
- **Decisão:** **Investigar NVIDIA Nemotron 3.5 ASR Streaming 0.6B via NeMo-Speech.cpp (GGUF q4_0) como abordagem alternativa.**
- **Justificativa:** Streaming nativo com cache-aware FastConformer-RNNT, chunks 80–1120ms configuráveis, PT-BR "Transcription-ready", NeMo-Speech.cpp C++ leve para JNI.
- **Impacto:** Implementação no Experimento B. Não presumir que reconhecimento de fala em streaming equivale a reconhecimento de canto. Avaliar erros de transcrição e capacidade de acompanhar repetições/retornos. Caso infraestrutura incompatível, documentar limitação e apresentar alternativa executável.

### DEC-012: Captura de Áudio
- **Data:** 14/12/2026
- **Contexto:** Definição da stack de captura para baixa latência no Android.
- **Alternativas:** AudioRecord (legacy), AAudio, Oboe, OpenSL ES.
- **Decisão:** **Investigar e utilizar Oboe/AAudio para captura de baixa latência. Buffer circular lock-free, thread dedicada com prioridade `THREAD_PRIORITY_URGENT_AUDIO`.**
- **Justificativa:** Oboe abstrai AAudio (API 26+) com fallback AudioRecord, API C++ nativa, latência mínima. Medir separadamente captura, inferência, alinhamento e atualização UI. Não confundir latência de captura com latência total. Avaliar taxa de amostragem nativa antes de definir conversão para 16kHz.
- **Impacto:** Implementação no módulo `audio/` do core C++. Evitar operações bloqueantes na thread de áudio. Worker dedicado para VAD e inferência.

### DEC-013: Orçamento de Modelos
- **Data:** 14/12/2026
- **Contexto:** Definição de limites de tamanho para modelos no dispositivo.
- **Alternativas:** Limite fixo 100MB, 150MB, 200MB, sem limite pré-definido.
- **Decisão:** **Não estabelecer limite definitivo de 150 MB. Medir tamanho, RAM, CPU, bateria e precisão. Priorizar confiabilidade e desempenho. Definir orçamento somente após experimentos.**
- **Justificativa:** Trade-off precisão/tamanho desconhecido para canto. Nemotron q4_0 ~400MB pode justificar-se se superior. Whisper.cpp tiny 75MB + wav2vec2 base 50MB = 125MB baseline. Orçamento final baseado em evidências PoC.
- **Impacto:** PoC testará múltiplas configurações (tiny/base/small quantizadas). Decisão final de orçamento registrada pós-PoC.

### DEC-014: Licenciamento de Bibliotecas
- **Data:** 14/12/2026
- **Contexto:** Uso de bibliotecas terceiras no pipeline de áudio/ML.
- **Alternativas:** Essentia (AGPLv3), librosa (Python), CREPE (TF), implementação própria, wrappers LGPL.
- **Decisão:** **Não utilizar Essentia sem verificar condições de licenciamento. Investigar alternativas permissivas (MIT/Apache-2.0/BSD). Avaliar reimplementação própria de DSP (onset, pitch) apenas quando tecnicamente justificável. Registrar todas as dependências e licenças.**
- **Justificativa:** AGPLv3 exige open source do app se linkado estaticamente. Risco jurídico inaceitável. Reimplementação leve (<500 LOC) de OnsetDetection/PitchYinFFT em C++ próprio sob Apache-2.0 é preferível.
- **Impacto:** Experimento C (híbrido) usará DSP próprio ou alternativas permissivas. Dependências registradas em `docs/POC-RELATORIO.md`.

---

### DEC-015: Build Android Debug
- **Data:** 14/12/2026
- **Contexto:** Corrigir a configuração Gradle/Kotlin para produzir APK debug.
- **Alternativas:** Manter dependências não compatíveis; alinhar imports e APIs ao Compose/Material3 já instalado.
- **Decisão:** Manter Kotlin 1.9.22, Compose Compiler 1.5.10, Material3 1.1.2; usar `State<List<Song>>` Compose direto, retirar estado de Scaffold não utilizado.
- **Justificativa:** Compatibilidade confirmada por `assembleDebug` bem-sucedido; sem atualizações de plugin/dependência desnecessárias.
- **Impacto:** APK debug gerado. A interface atual permanece incompleta: criação/edição/exclusão de músicas ainda não conectadas.

---

## Como Registrar Novas Decisões**

Use o formato:

```
### DEC-XXX: Título Curto
- **Data:** DD/MM/AAAA
- **Contexto:** Situação que exigiu a decisão.
- **Alternativas:** Opções consideradas.
- **Decisão:** Escolha feita.
- **Justificativa:** Por que esta opção.
- **Impacto:** Consequências para arquitetura, escopo, cronograma, usuários.
```

Numeração sequencial (DEC-009, DEC-010...). Registre **antes** de implementar.

**Próximas decisões esperadas (pós-PoC Go):**
- DEC-009: Aprovação REC-001 a REC-006 como decisões oficiais
- DEC-010: Framework UI (Compose vs Views) — recomendação: Compose
- DEC-011: Banco de dados (Room vs ObjectBox) — recomendação: Room
- DEC-012: Estratégia de versionamento modelos (embutido vs download)