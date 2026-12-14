# Android Architecture — Aether Mobile

Links: [[HOME]] · [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[01_PRODUCT/PRODUCT_REQUIREMENTS]] · [[02_ARCHITECTURE/STREAMING-INTEGRATION]] · [[03_ENGINEERING/TEST-STRATEGY]]

> Kotlin + Jetpack Compose são a direção proposta, ainda sujeita à auditoria e validação. Nenhum app implementado está comprovado.

## Stack candidata

- Kotlin.
- Android Studio.
- Jetpack Compose.
- Coroutines/Flow.
- Room para dados locais estruturados, se necessário.
- DataStore para preferências.
- Android Keystore para segredos.
- NDK/JNI apenas se a integração de streaming exigir.

## Experiência e navegação

- Splash/verificação de estado.
- Tela condicional para ligar PC.
- Início/console.
- Jogos.
- Aplicativos.
- Painel de Controle.
- Configurações.
- Interfaces de terminal, web, streaming e desktop.

## Organização lógica sugerida

- `app`: composição e navegação.
- `core:model`: modelos/estados.
- `core:network`: comunicação e descoberta.
- `core:auth`: pareamento e autorização.
- `core:storage`: persistência.
- `core:streaming`: fachada para streaming.
- `feature:startup`, `home`, `games`, `applications`, `control`, `settings`, `terminal`, `web`, `streaming`.

A estrutura final deve ser proporcional ao código real; não criar módulos vazios.

## Regras de UI

- Design escuro, azul elétrico e roxo, inspirado em console.
- Layout adaptativo para celular e tablet.
- Estados explícitos de loading, offline, iniciando, conectado, erro e desconhecido.
- Toque, teclado e gamepad conforme o contexto.
- Não bloquear a interface indefinidamente na splash.
- Não mostrar botão de ligar quando PC/Host já estiverem prontos.

## Integrações

- Terminal remoto persistente para Codex CLI e Claude Code.
- WebView/navegador integrado para 9Router, com canal seguro.
- Streaming para jogos e apps gráficos.
- Desktop remoto completo como alternativa.

## Ciclo de vida

A desconexão do Mobile não deve encerrar automaticamente processos de terminal no Windows. A sessão deve ser gerida pelo Host. No Android, respeitar ciclo de vida, permissões e restrições de background; não assumir que um serviço mantém o app imortal.

## Qualidade

- Testes de estado e navegação.
- Testes de autenticação/reconexão.
- Testes em celular e tablet reais.
- Testes de teclado, toque, rotação e gamepad.
- Testes reais de decoder, áudio, input e desempenho para streaming.
