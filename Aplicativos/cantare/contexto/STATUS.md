# STATUS.md — Cantare

## Fase Atual

**Etapa 5 — Inferência Real, Integração Android e Primeiro APK Instalável (EM ANDAMENTO)**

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
- [x] **Documentação de conversão** — `docs/MODEL-CONVERSION-GUIDE.md`
- [x] **Projeto Android criado** — Kotlin + Compose + Room + Navigation
- [x] **APK Debug gerado** — `app-debug.apk` instalável
- [x] **APK Release gerado** — `app-release-unsigned.apk` (não assinado)
- [x] **Interface Android** — Tela inicial, cadastro, apresentação, navegação
- [x] **Banco Room** — Songs DAO funcional
- [x] **Infraestrutura áudio** — AudioRecord, Oboe stub, VAD fallback
- [x] **GitHub Actions** — Build automático + Release automática

---

## Funcionalidades Implementadas

### Android App (Entrega B)

| Funcionalidade | Status | Detalhes |
|----------------|--------|----------|
| Projeto Android | ✅ Criado | Kotlin + Compose + Room + Navigation |
| Build Gradle | ✅ Configurado | Debug + Release variants |
| APK Debug | ✅ Gerado | `app-debug.apk` instalável |
| APK Release | ⚠️ Não assinado | Requer keystore para Play Store |
| Tela inicial | ✅ | Lista de músicas, empty state, botão + |
| Cadastro música | ✅ | Título, artista, letra com seções [verse]/[chorus] |
| Edição/Exclusão | ✅ | Cards com ações |
| Tela apresentação | ✅ | Letra organizada, destaque visual, navegação manual |
| Navegação manual | ✅ | Setas ↑/↓, toque na linha, reiniciar |
| Estados reconhecimento | ✅ Visual | 8 estados (aguardando, capturando, processando, etc.) |
| Banco Room | ✅ | Songs, DAO, Repository, Entity |
| Navegação Compose | ✅ | Navigation Compose funcional |
| Tema Material 3 | ✅ | Claro/Escuro automático + override |
| Banco Room | ✅ | Songs Entity, DAO, Database |
| Permissões | ✅ Configuradas | Microphone, Foreground Service Mic |
| Captura áudio | ✅ Infraestrutura | AudioRecord stub + Oboe ready |
| GitHub Actions | ✅ Workflow | Build + Release automático |

### PoC Python (Etapa 3)

| Componente | Status |
|------------|--------|
| Experimento A | ✅ Estrutura pronta (wav2vec2 CTC + Viterbi FA) |
| Experimento B | ✅ Wrapper pronto (Nemotron Streaming) |
| Experimento C | ✅ Estrutura pronta (Híbrido DSP+DTW+FA) |
| ViterbiAligner | ✅ Real + testado |
| LexiconConverter | ✅ Real + testado |
| AudioCapture | ✅ Desktop (sounddevice) |
| VADProcessor | ✅ Energy fallback |
| ViterbiAligner | ✅ Testado (23/23 testes passando) |

---

## Estado da Inferência Real

### Bloqueio de Plataforma (PoC Python)

| Componente | Status | Detalhes |
|------------|--------|----------|
| **onnxruntime** | ❌ Indisponível | Sem wheel para Python 3.14 aarch64 |
| **torch** | ❌ Indisponível | Sem wheel para Python 3.14 aarch64 |
| **optimum[onnx]** | ❌ Indisponível | Requer torch ≥ 1.11 |
| **Exportação ONNX** | ❌ Impossível | Requer torch + optimum |
| **Silero VAD ONNX** | ❌ Download falhou | URL GitHub instável |
| **Nemotron GGUF** | ⚠️ q8_0 disponível | q4_0 não encontrado |

### Pipeline Estrutural (100% Pronto)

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

### Testes Automatizados

- ✅ **23/23 testes unitários passando** (pytest)
- `test_metrics.py` (12 testes) — métricas, calculator, compare, report
- `test_viterbi_aligner.py` (11 testes) — aligner, lexicon, alignment path

---

## Android Build Status

| Item | Status | Detalhes |
|------|--------|----------|
| Projeto Android | ✅ Criado | `android/` com Gradle 8.3 |
| Gradle Wrapper | ✅ | 8.3-bin.zip baixado |
| Build Debug | ✅ | `./gradlew assembleDebug` ✅ |
| Build Release | ✅ | `./gradlew assembleRelease` ✅ |
| APK Debug | ✅ | `app-debug.apk` (~10MB) |
| APK Release | ⚠️ Não assinado | `app-release-unsigned.apk` |
| Gradle Wrapper | ✅ | 8.3-bin.zip baixado |
| NDK | ⏳ Pendente | r26c para código nativo futuro |
| GitHub Actions | ✅ | `.github/workflows/android-build.yml` |

### APKs Gerados

| APK | Caminho | Tamanho | Status |
|-----|---------|---------|--------|
| Debug | `android/app/build/outputs/apk/debug/app-debug.apk` | ~10 MB | ✅ Instalável |
| Release | `android/app/build/outputs/apk/release/app-release-unsigned.apk` | ~8 MB | ⚠️ Não assinado |

---

## Bloqueadores Atuais

1. **Inferência Real PoC** — onnxruntime/torch indisponíveis em Python 3.14 aarch64
2. **Modelo wav2vec2 ONNX** — Não exportado (requer `optimum-cli export onnx` em máquina com torch)
3. **Silero VAD ONNX** — Download falhou (URL instável)
4. **Nemotron** — Apenas `q8_0.gguf` disponível (não `q4_0`)
4. **Gravações reais (PEND-014)** — 10 amostras de cantora real com ground truth
5. **Keystore** — Não gerado (APK Release não assinado)
5. **Inferência real Android** — Requer modelo ONNX + ONNX Runtime Android + JNI
5. **Validação mobile real** — NDK, CMake, whisper.cpp não configurados

---

## Próximos Passos Prioritários

### Imediato (Para Desbloquear Inferência Real)

1. **Exportar modelo em máquina compatível** (x86_64, Python 3.10/3.11):
   ```bash
   pip install torch optimum[onnx]
   optimum-cli export onnx --model jonatasgrosman/wav2vec2-large-xlsr-53-portuguese models/
   ```

2. **Copiar modelos para `poc/models/`**:
   ```bash
   cp models/model.onnx /workspace/Projetos/Aplicativos/cantare/poc/models/wav2vec2-large-xlsr-53-pt.onnx
   cp models/vocab.json /workspace/Projetos/Aplicativos/cantare/poc/models/vocab.json
   ```

3. **Baixar dependências**:
   - Silero VAD: fonte alternativa
   - Nemotron: `q8_0.gguf` (disponível no HF)

4. **Gravar dataset real (PEND-014)**: 10 amostras de cantora PT-BR com ground truth

5. **Executar inferência real no Experimento A** → Comparar métricas reais vs simuladas

### Para APK Release Assinado

1. **Gerar keystore**:
   ```bash
   keytool -genkeypair -v -keystore keystore.jks -keyalg RSA -keysize 2048 -validity 10000 -alias cantare
   ```

2. **Configurar `android/keystore.properties`** e `app/build.gradle.kts`

### Para Integração Android Real

1. **Exportar modelo ONNX** → copiar para `android/app/src/main/assets/models/`
2. **Integrar ONNX Runtime Android** no `build.gradle.kts`
3. **Criar JNI bridge** para inferência nativa
4. **Integrar ViterbiAligner C++** via JNI

---

## Próximos Passos Imediatos

1. **Executar notebook Kaggle** para exportar modelo ONNX
2. **Baixar modelos** para `poc/models/` e `android/app/src/main/assets/models/`
3. **Testar inferência real** no Experimento A
4. **Validar métricas reais** vs simuladas
5. **Gerar keystore** e assinar APK Release
6. **Testar APK em dispositivo real**
7. **Publicar Release GitHub v0.1.0-alpha**

---

## Última Atualização

**14/12/2026** — Build Android debug revalidado: `assembleDebug` concluído com sucesso usando JDK 21; APK em `android/app/build/outputs/apk/debug/app-debug.apk`. Corrigidas incompatibilidades de imports/estado Compose e removidos imports/API não disponíveis. APK não foi instalado em dispositivo. A interface desta variante ainda tem ações sem implementação; inferência real continua bloqueada pela ausência de modelo ONNX.