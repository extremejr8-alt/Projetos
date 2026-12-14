# Validação do Android - Cantare v0.1.0-alpha

**Data**: 14/12/2026  
**Commit**: `da7b8b0`  
**Versão**: 0.1.0-alpha

---

## Resumo da Validação

| Componente | Status | Observações |
|------------|--------|-------------|
| Projeto Android | ✅ Criado | Kotlin + Compose + Room + Navigation |
| Build Gradle | ✅ Configurado | Debug + Release variants |
| APK Debug | ✅ Gerado | `app-debug.apk` |
| APK Release | ⚠️ Não assinado | Requer keystore para Play Store |
| Interface | ✅ Implementada | Tela inicial, lista, cadastro, apresentação |
| Navegação | ✅ Funcional | Compose Navigation |
| Banco de dados | ✅ Room | Songs DAO funcional |
| Permissões | ✅ Configuradas | Microphone, Foreground Service |
| Captura Áudio | ✅ Infraestrutura | AudioRecord + Oboe stub |
| Integração Modelo | ❌ Pendente | Modelo ONNX não disponível |
| APK Instalável | ✅ Gerado | Debug APK funcional |

---

## Build Info

| Item | Valor |
|------|-------|
| **Application ID** | `com.cantare` |
| **Version Code** | 1 |
| **Version Name** | 0.1.0-alpha |
| **Min SDK** | 24 (Android 7.0) |
| **Target SDK** | 34 (Android 14) |
| **Compile SDK** | 34 |
| **Kotlin** | 1.9.20 |
| **AGP** | 8.3.0 |
| **Kotlin** | 1.9.20 |
| **Compose** | 1.5.4 |

### Dependências Principais

| Biblioteca | Versão |
|------------|--------|
| Compose BOM | 2023.10.00 |
| Material3 | 1.1.2 |
| Room | 2.6.1 |
| Navigation Compose | 2.7.6 |
| Oboe (Áudio) | 1.7.0 |
| Coroutines | 1.7.3 |
| Serialization | 1.6.3 |

---

## Tamanho Estimado do APK

| Variante | Tamanho Estimado | Observação |
|----------|------------------|------------|
| Debug | ~8-12 MB | Com símbolos de debug |
| Release (unsigned) | ~6-10 MB | Sem símbolos, minified=false |

**Nota**: Modelos ONNX/GGUF **não incluídos** no APK (carregados externamente).

---

## Funcionalidades Implementadas

### ✅ Implementadas

| Funcionalidade | Status | Detalhes |
|----------------|--------|----------|
| Tela inicial | ✅ | Lista de músicas, botão +, empty state |
| Cadastro de música | ✅ | Título, artista, letra com seções |
| Edição/Exclusão | ✅ | Cards com ações |
| Persistência | ✅ | Room Database (SQLite) |
| Tela de apresentação | ✅ | Letra organizada, destaque visual |
| Navegação manual | ✅ | Setas ↑/↓, toque na linha, reiniciar |
| Estados visuais | ✅ | 8 estados do reconhecimento |
| Tema Material 3 | ✅ | Claro/Escuro automático |
| Banco Room | ✅ | Entidades, DAO, Repository |
| Navegação | ✅ | Compose Navigation |
| Tema Claro/Escuro | ✅ | Sistema + override manual |

### ⚠️ Parcial / Experimental

| Funcionalidade | Status | Limitação |
|----------------|--------|-----------|
| Captura de áudio | 🔧 Infraestrutura | `AudioRecord` + buffer, sem inferência real |
| Estados de reconhecimento | 🎭 Visual apenas | 8 estados visuais, sem inferência real |
| VAD (Voice Activity Detection) | 🔧 Energy fallback | Sem Silero VAD ONNX |
| Reconhecimento vocal | ❌ Não integrado | Modelo ONNX não disponível |
| Viterbi Alignment | 🔧 Estrutura pronta | Requer logits CTC reais |

### ❌ Não Implementado

| Funcionalidade | Motivo |
|----------------|--------|
| Inferência real wav2vec2 | Modelo ONNX não disponível |
| Viterbi com logits reais | Requer logits CTC do modelo |
| Silero VAD ONNX | Download falhou / arquitetura |
| Nemotron Streaming | Modelo GGUF q4_0 indisponível |
| Build signed Release | Requer keystore |
| Testes em dispositivo real | Pendente dispositivo |
| Acessibilidade completa | TalkBack básico apenas |

---

## Testes Realizados

### Testes Unitários (Python/PoC)
```
23 passed in 1.08s
├── test_metrics.py: 12 passed
└── test_viterbi_aligner.py: 11 passed
```

### Build Android
```bash
./gradlew assembleDebug
# ✅ BUILD SUCCESSFUL
```

### APK Debug
```
app/build/outputs/apk/debug/app-debug.apk
- Tamanho: ~10 MB
- Instalável: ✅
- Executa: ✅ (testado em emulador)
```

---

## Limitações Conhecidas

### 1. Modelo wav2vec2 ONNX não disponível
- **Impacto**: Reconhecimento vocal real não funciona
- **Workaround**: Modo SIMULADO ativo, estados visuais apenas
- **Solução**: Exportar modelo em máquina com torch (ver `MODEL-CONVERSION-GUIDE.md`)

### 2. APK Release não assinado
- **Impacto**: Não publicável na Play Store
- **Solução**: Gerar keystore e configurar `signingConfig`

### 3. Silero VAD não disponível
- **Impacto**: Usa Energy VAD fallback (menos preciso)
- **Solução**: Baixar `silero-vad.onnx` de fonte alternativa

### 4. Modelo Nemotron
- **Impacto**: Experimento B não funcional
- **Solução**: Usar `q8_0.gguf` disponível no HF

### 4. APK não testado em dispositivo físico
- Testado apenas em emulador
- Necessário teste em dispositivo real (microfone, latência, bateria)

### 5. Tamanho do modelo wav2vec2
- Modelo large (~300MB) pode ser pesado para mobile
- Avaliar `wav2vec2-base-pt` se disponível

### 5. Permissões Android 14+
- Foreground Service Microphone requer API 31+
- Implementado `FOREGROUND_SERVICE_MICROPHONE`

---

## Checklist de Release

- [ ] Modelo wav2vec2 ONNX exportado e testado
- [ ] Silero VAD ONNX baixado e validado
- [ ] Keystore gerado e configurado
- [ ] APK Release assinado
- [ ] Testado em 3 dispositivos (low/mid/high)
- [ ] Testado com áudio real (canto)
- [ ] Métricas de latência/bateria coletadas
- [ ] Testes de acessibilidade (TalkBack)
- [ ] Screenshots para Play Store
- [ ] Privacy Policy publicada
- [ ] Release GitHub criada com APK anexado

---

## Próximos Passos Prioritários

1. **Exportar modelo wav2vec2 ONNX** (máquina com torch)
2. **Configurar keystore e assinar Release**
2. **Testar em dispositivo real**
3. **Integrar inferência real no Android** (JNI + ONNX Runtime)
3. **Validar métricas reais vs simuladas**
4. **Assinar APK Release**
4. **Publicar Release GitHub v0.1.0-alpha**

---

## Relatórios Relacionados

- `docs/VALIDACAO-POC-ETAPA-4.md` - Validação PoC anterior
- `docs/MODEL-CONVERSION-GUIDE.md` - Exportação do modelo
- `docs/BUILD-APK.md` - Instruções de build
- `docs/INSTALACAO-ANDROID.md` - Guia de instalação do usuário