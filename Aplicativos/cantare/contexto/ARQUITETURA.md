# ARQUITETURA.md — Cantare

## Estado Atual

**Arquitetura ainda não definida.** Este documento registra as alternativas a serem avaliadas durante a etapa de pesquisa (ROADMAP etapa 2) e prova de conceito (etapa 3).

Nenhuma tecnologia, framework ou padrão arquitetural foi escolhido definitivamente.

---

## Decisões de Alto Nível a Serem Tomadas

### 1. Plataforma Inicial
| Opção | Vantagens | Desvantagens | Status |
|-------|-----------|--------------|--------|
| Android nativo (Kotlin) | Acesso direto a APIs de áudio, performance, ecossistema | Apenas Android | 🔄 Avaliar |
| iOS nativo (Swift) | Performance, APIs áudio avançadas | Apenas iOS, Mac necessário | ❓ |
| React Native | Código compartilhado, JS/TS, ecossistema | Overhead bridge, áudio nativo complexo | 🔄 Avaliar |
| Flutter | Código compartilhado, performance, Dart | Áudio nativo via plugins, menos maduro | 🔄 Avaliar |
| Kotlin Multiplatform (Compose Multiplatform) | Compartilha lógica, UI nativa | Mais novo, ecossistema menor | ❓ |
| Tauri / WebView + Rust | Rust para áudio, Web para UI | Complexidade, maturidade mobile | ❓ |

**Critério decisivo:** Qual permite implementar o pipeline de áudio (captura → processamento → inferência) com menor latência e maior confiabilidade offline.

---

### 2. Processamento de Áudio Local

| Abordagem | Descrição | Considerações |
|-----------|-----------|---------------|
| **Pipeline nativo (C/C++/Rust via JNI/FFI)** | Máximo controle, performance, portabilidade | Complexidade de build, manutenção |
| **Bibliotecas nativas existentes** (Oboe, AAudio, AudioToolbox, Superpowered) | Abstração de baixo nível testada | Dependência de terceiros |
| **TensorFlow Lite / MediaPipe / ONNX Runtime Mobile** | Inferência de modelos ML no dispositivo | Tamanho do modelo, latência, suporte a ops de áudio |
| **Frameworks de áudio DSP** (KissFFT, liquid-dsp, custom) | Processamento clássico (pitch, onset, MFCC) | Precisão limitada para canto |
| **Híbrido: DSP clássico + ML leve** | Onset detection + embedding + alignment | Melhor equilíbrio provável |

**Requisito:** Processamento 100% no dispositivo, sem rede.

---

### 3. Reconhecimento Automático de Fala Cantada (Singing ASR / Lyric Alignment)

| Abordagem | Descrição | Exemplos / Referências |
|-----------|-----------|------------------------|
| **ASR cantado end-to-end** | Modelo único áudio → texto/posição | Whisper (adaptado), modelos especializados (Singing Whisper, etc.) |
| **Forced Alignment** | Alinha letra conhecida com áudio (precisa letra prévia) | Montreal Forced Aligner (MFA), Gentle, custom CTC |
| **Pitch/Note Tracking + Lyric Matching** | Extrai melodia → compara com padrão esperado | CREPE, PyWorld, pYIN, Essentia + DTW |
| **Hybrid: ASR falado + adaptação melódica** | Usa ASR robusto + pós-processamento para canto | Whisper + regras musicais |
| **Keyword Spotting / Phrase Spotting** | Detecta frases-chave da letra | Mais leve, menos preciso para navegação livre |

**Restrição:** A letra é **conhecida previamente** (importada pelo usuário). Isso favorece *forced alignment* ou *lyric-guided alignment* sobre ASR aberto.

---

### 4. Alinhamento entre Áudio e Letras

| Técnica | Descrição | Aplicabilidade |
|---------|-----------|----------------|
| **DTW (Dynamic Time Warping)** | Alinha sequências temporais variáveis | Clássico para alignment canto-letra |
| **CTC (Connectionist Temporal Classification)** | Loss function para alinhamento seq2seq | Usado em ASR, requer treino |
| **HMM / Viterbi** | Modelo probabilístico de estados | Base do MFA |
| **Attention-based Alignment** | Transformer attention como alinhamento | Modelos modernos (Whisper, etc.) |
| **Segmentação por onset + matching textual** | Detecta início de sílabas/palavras → match fuzzy | Leve, funciona offline |

---

### 5. Processamento em Tempo Real

| Arquitetura | Descrição | Trade-offs |
|-------------|-----------|------------|
| **Thread de áudio dedicada (high priority)** | Captura → buffer circular → inferência → callback UI | Latência mínima, complexidade de concorrência |
| **AudioWorklet (Web) / Worklet nativo** | Processamento no thread de áudio do SO | Padrão moderno, isolamento |
| **Pipeline assíncrono com buffer** | Produtor (mic) → fila → consumidor (modelo) → UI | Mais simples, latência ligeiramente maior |
| **Streaming inference** | Modelo processa chunks incrementalmente | Necessário para latência baixa |

**Requisito:** Latência < 200ms fim-a-fim. Thread de áudio dedicada + streaming inference provável.

---

### 6. Funcionamento Offline

| Aspecto | Solução |
|---------|---------|
| Modelos | Embutidos no APK/App Bundle (TFLite, ONNX, Core ML) |
| Dados | SQLite/Room/CoreData local, sem sync obrigatório |
| Atualizações de modelo | Opcional via download em background (Wi-Fi), fallback para versão embutida |
| Logs/Telemetria | Local only, exportação manual pelo usuário |

---

### 7. Estrutura de Módulos Sugerida (Preliminar)

```
cantare/
├── audio/              # Captura, buffer, pré-processamento (DSP)
├── alignment/          # Motor de alinhamento áudio-letra
├── models/             # Modelos ML embutidos + interface de inferência
├── library/            # Importação, parsing, persistência de músicas
├── presentation/       # UI modo apresentação (tela cheia, sync visual)
├── settings/           # Configurações, calibração, preferências
├── core/               # Tipos compartilhados, eventos, utilidades
└── platform/           # Abstrações específicas (Android/iOS/Desktop)
```

---

## Critérios de Avaliação para Decisão

| Critério | Peso | Como Medir |
|----------|------|------------|
| Latência fim-a-fim | Crítico | PoC em dispositivo real |
| Precisão de posição na letra | Crítico | Dataset de teste com ground truth |
| Funcionamento offline | Obrigatório | Teste em modo avião |
| Tamanho do binário + modelos | Alto | Build release |
| Consumo de bateria/CPU | Alto | Profiling 1h contínuo |
| Complexidade de manutenção | Médio | Estimativa de equipe |
| Time-to-MVP | Médio | Cronograma realista |
| Portabilidade futura | Baixo | Arquitetura modular |

---

## Próximos Passos

1. **Definir critérios de sucesso mensuráveis** para PoC (ex: >80% precisão, <200ms latência).
2. **Selecionar 2-3 abordagens candidatas** para prototipagem rápida.
3. **Executar PoC comparativo** em dispositivo alvo (Android mid-range).
4. **Registrar decisão final em DECISOES.md** com evidências.
5. **Atualizar este ARQUITETURA.md** com a arquitetura escolhida.