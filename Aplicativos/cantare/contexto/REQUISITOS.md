# REQUISITOS.md — Cantare

## Legenda

- ✅ **Confirmado** — Decisão tomada, implementação obrigatória.
- 🔄 **Proposto** — Sugestão válida, precisa de validação/confirmação.
- ❓ **Indefinido** — Em aberto, requer pesquisa ou decisão.
- ❌ **Rejeitado** — Avaliado e descartado com justificativa.

---

## Requisitos Funcionais

### Importação e Biblioteca

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RF-01 | Importar letras de arquivo de texto simples | ✅ | Formato base, delimitadores de seção `[verse]`, `[chorus]`, `[bridge]` |
| RF-02 | Importar letras de PDF (extração de texto) | 🔄 | Requer OCR ou PDF com texto selecionável; stretch goal v1.1 |
| RF-03 | Importar ChordPro (.cho, .pro, .chordpro) | ✅ | Padrão comum entre músicos; parser já definido |
| RF-04 | Importar MusicXML | ❌ | Rejeitado para MVP — complexidade alta, demanda baixa |
| RF-05 | Editor de metadados (título, artista, tom, BPM, estrutura) | ✅ | Essencial para organização; tom/BPM opcionais para sync futuro |
| RF-06 | Biblioteca com busca, filtros, ordenação | ✅ | Mínimo viável: busca por título/artista, filtro por tom |
| RF-07 | Edição manual de letra e sincronização | ✅ | Fallback crítico quando automático falha; editor de timestamps por linha |
| RF-08 | Exportação/backup da biblioteca | 🔄 | Formato JSON proprietário v1; compatibilidade futura |

### Modo Apresentação

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RF-09 | Tela cheia, alto contraste, fonte configurável | ✅ | Acessibilidade básica; escala 12–32pt |
| RF-10 | Destaque visual da linha/trecho atual | ✅ | Core do acompanhamento; cor configurável |
| RF-11 | Rolagem suave automática sincronizada | ✅ | Core; velocidade baseada em posição detectada |
| RF-12 | Paginação alternativa à rolagem | 🔄 | Preferência de usuário; por seção (verse/chorus) |
| RF-13 | Controles: play/pause, salto para seção, reinício | ✅ | Controle manual de emergência; gestos + botões |
| RF-14 | Modo setlist (sequência de músicas) | 🔄 | Para shows completos; v1.1 |
| RF-15 | Bloqueio de notificações/tela durante apresentação | ✅ | `FLAG_KEEP_SCREEN_ON` + `NotificationManager.Policy` |
| RF-16 | Orientação retrato e paisagem | ✅ | Tablets em pé vs. deitado; Compose adapta |

### Acompanhamento Vocal (Core)

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RF-17 | Captura de áudio do microfone em tempo real | ✅ | Base; AAudio/Oboe, 16kHz mono, buffer circular (DEC-012) |
| RF-18 | Identificação de posição na letra a partir do áudio | ✅ | Objetivo central; Forced Alignment com letra conhecida (DEC-007) |
| RF-19 | Atualização de exibição sincronizada (< 200ms latência) | ✅ | Requisito de UX; meta ideal < 100ms, mínimo < 500ms PoC |
| RF-20 | Funcionamento 100% offline durante apresentação | ✅ | Inegociável (DEC-006); modelos embutidos, zero rede |
| RF-21 | Resiliência a repetição de palavras/versos | 🔄 | Comum em performances; FA incremental com janela deslizante |
| RF-22 | Resiliência a salto para estrofes anteriores/posteriores | 🔄 | Repetição de refrão, etc.; match fuzzy + confidence threshold |
| RF-23 | Resiliência a variação de velocidade (rubato, accelerando) | 🔄 | Expressão musical; DTW/FA tolera warp temporal |
| RF-24 | Resiliência a prolongamento de notas (fermatas) | 🔄 | Comum em finais; onset detection + duração esperada |
| RF-25 | Resiliência a improvisações vocais | ❓ | Grau de tolerância a definir; confidence < threshold = mantém posição |
| RF-26 | Resiliência a ruído de instrumentos/ambiente | 🔄 | Palco real; VAD Silero + source separation leve (RNNoise opcional) |
| RF-27 | Detecção de perda de sincronia e recuperação automática | 🔄 | Auto-correção; confiança baixa sustentada → realinha janela |
| RF-28 | Indicador sutil de confiança do acompanhamento | 🔄 | UX para cantor saber se confia; ícone discreto (verde/amarelo/vermelho) |
| RF-29 | Calibração opcional por voz do usuário | ❓ | Pode melhorar precisão; 30s escalas/trecho conhecido; v1.1 |

### Configuração e Usabilidade

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RF-30 | Configuração de sensibilidade do microfone | 🔄 | Ganho + VAD threshold; presets: "Perto", "Normal", "Longe" |
| RF-31 | Seleção de dispositivo de áudio (interno, USB, interface) | 🔄 | Profissionais usam interfaces; `AudioManager.getDevices()` |
| RF-32 | Tema claro/escuro | ✅ | Palco escuro vs. ensaio claro; sistema + override manual |
| RF-33 | Idiomas da interface (PT-BR, EN, outros) | 🔄 | Iniciar PT-BR; EN v1.1; i18n ready desde início |
| RF-34 | Ajuda/tutorial integrado | 🔄 | Onboarding: importar, calibrar microfone, modo apresentação |

---

## Requisitos Não-Funcionais

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RNF-01 | Latência fim-a-fim < 200ms (ideal < 100ms) | ✅ | Crítico para UX; PoC meta mínima < 500ms |
| RNF-02 | Funcionamento offline completo (apresentação) | ✅ | Inegociável (DEC-006, RNF-02) |
| RNF-03 | Consumo de bateria < 20% em 1h de uso contínuo | 🔄 | Alvo; PoC medir em device real (Snapdragon 7xx) |
| RNF-04 | Tamanho do app < 150MB (incluindo modelos) | 🔄 | Ajustado de 100MB: modelos GGUF q4_0 ~400MB total; compressão APK |
| RNF-05 | Inicialização do modo apresentação < 3s | 🔄 | Warmup modelo + load letra; < 2s ideal |
| RNF-06 | Suporte Android API 24+ (Android 7.0+) | ✅ | Cobertura ampla; AAudio requer API 26+ (fallback AudioRecord) |
| RNF-07 | Suporte iOS 15+ | ❓ | Se multiplataforma futura; core C++ portável |
| RNF-08 | Privacidade: nenhum áudio sai do dispositivo | ✅ | LGPD/GDPR; DEC-008; zero telemetria áudio |
| RNF-09 | Acessibilidade: TalkBack/VoiceOver, fonte dinâmica | 🔄 | Inclusão; semântica Compose, contentDescription |
| RNF-10 | Estabilidade: 0 crashes em 1h de apresentação | ✅ | Confiabilidade; foreground service + error boundary |
| RNF-11 | Tamanho modelo principal < 100MB (quantizado) | ✅ | whisper.cpp tiny.q5_0 = 75MB; wav2vec2 base ONNX ~50MB; Nemotron q4_0 ~400MB |
| RNF-12 | Memória RAM < 500MB durante execução | 🔄 | Inclui modelo + buffer áudio + UI; medir PoC |

---

## Requisitos de Plataforma e Distribuição

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RP-01 | Plataforma inicial: Android nativo (Kotlin + C++ JNI) | ✅ | **DEC-009**; melhor pipeline áudio/ML |
| RP-02 | Plataforma secundária: iOS | ❓ | Avaliar após PoC Android; core C++ reutilizável |
| RP-03 | Desktop (Windows/macOS/Linux) | ❓ | Para ensaio/preparação; mesmo core C++ |
| RP-04 | Distribuição via Play Store | ✅ | Padrão; signing, privacy policy |
| RP-05 | Distribuição via F-Droid / GitHub Releases | 🔄 | Opção open source; requer licença compatível (Apache-2.0 core) |
| RP-06 | Atualizações over-the-air (sem store) | ❓ | Para iteração rápida modelos; CodePush-like ou custom |

---

## Hipóteses Técnicas — Validação na PoC

| Hipótese | Origem | Como Validar | Critério Sucesso |
|----------|--------|--------------|------------------|
| **H1:** wav2vec2 CTC FA atinge >70% precisão linha em canto PT-BR | Pesquisa (WhisperX, MFA) | PoC com 7+10 gravações ground truth | >70% linhas corretas |
| **H2:** Latência fim-a-fim < 500ms em mobile (Snapdragon 7xx) | Benchmarks whisper.cpp, NeMo-Speech.cpp | Profiling PoC Android | p95 < 500ms |
| **H3:** VAD Silero + FA incremental detecta repetição/retorno > 50% recall | Arquitetura proposta | Ground truth com marcadores | Recall repetição > 50%, retorno > 40% |
| **H4:** Modelo quantizado (q4_0/q5_0) mantém precisão aceitável | Documentação GGML/GGUF | Comparar FP16 vs INT8 em PoC | ΔWER < 5% |
| **H5:** Ruído instrumentos (SNR 10dB) não derruba precisão < 60% | Limitação conhecida | Testes com backing track mixado | Precisão > 60% SNR 10dB |
| **H6:** Nemotron Streaming 0.6B supera Whisper+FA em latência/precisão | Model card NVIDIA | PoC comparativa head-to-head | Latência menor OU precisão maior |
| **H7:** Core C++ via JNI roda estável 1h sem crashes | Boas práticas Android NDK | Stress test PoC 1h contínuo | 0 crashes, 0 ANR |
| **H8:** Bateria < 20%/h com pipeline ativo | Estimativa baseada em benchmarks | `batterystats` 1h real | < 20% dreno |

---

## Requisitos de Arquitetura (Derivados das Decisões)

| ID | Requisito | Decisão | Status |
|----|-----------|---------|--------|
| ARCH-01 | Core em C++ via JNI | DEC-009 | ✅ Confirmado |
| ARCH-02 | Thread áudio dedicada AAudio/Oboe priority | DEC-012 | ✅ Confirmado |
| ARCH-03 | Buffer circular lock-free com overlap | DEC-012 | ✅ Implementado PoC |
| ARCH-04 | Worker dedicado para VAD + Inferência | DEC-012 | ✅ Implementado PoC |
| ARCH-05 | Modelos quantizados GGUF/ONNX INT8 | DEC-013 | ✅ Confirmado |
| ARCH-06 | DSP próprio (Apache-2.0) — sem Essentia AGPLv3 | DEC-014 | ✅ Confirmado |
| ARCH-07 | FA Primário: wav2vec2 CTC + Viterbi | DEC-010 | ✅ Implementado Exp A |
| ARCH-08 | Streaming Secundário: Nemotron 3.5 | DEC-011 | ✅ Wrapper Exp B |
| ARCH-09 | Híbrido DSP+DTW+FA Fallback | — | ✅ Implementado Exp C |
| ARCH-10 | FA com letra conhecida (lexicon fixo) | DEC-007, DEC-010 | ✅ Confirmado |

---

## Observações

- Requisitos **confirmados (✅)** são a base do MVP. Não serão removidos sem justificativa forte registrada em DECISOES.md.
- Requisitos **propostos (🔄)** devem ser validados na PoC (ROADMAP etapa 3) ou testes com usuários.
- Requisitos **indefinidos (❓)** requerem decisão explícita antes de implementação.
- Hipóteses **H1–H8** são critérios de Go/No-Go para avançar à Etapa 4.
- Requisitos de arquitetura **ARCH-01 a ARCH-10** derivam das decisões DEC-009 a DEC-014.
- Novos requisitos devem ser adicionados aqui com ID sequencial e status inicial ❓.