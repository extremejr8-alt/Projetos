# Decisões técnicas

## 2026-12-16 — Estrutura inicial isolada

- **Decisão:** manter Luiggi Cloud em `Aplicativos/LuiggiCloud/`, como projeto Android independente dentro do repositório existente.
- **Motivo:** isolamento de dependências e ciclos de build sem alterar Aether, Cantare ou FlowEngine.

## 2026-12-16 — Compose, Android 9 e ARMv7

- **Decisão:** Kotlin, Jetpack Compose, Material 3, `minSdk = 28`, ABI `armeabi-v7a` e `x86_64`.
- **Motivo:** executar no Galaxy J4 Plus e também no emulador x86_64 deste computador; o código do app continua multiplataforma e não usa APIs dependentes de uma ABI.

## 2026-12-16 — Sem coleta ou conectividade nesta fase

- **Decisão:** a tela inicial não mostra valores demonstrativos; o manifesto não declara permissões de rede; nenhuma biblioteca Tailscale, serviço externo ou exigência de root foi adicionada.
- **Motivo:** preparar a base sem sugerir que dados ou monitoramento já existem.

## 2026-12-16 — Acesso remoto fica para definição futura

- **Decisão:** não escolher nem implementar um canal de acesso remoto nesta preparação.
- **Motivo:** a conversa de produto deixou em aberto se a visualização será pelo navegador de outro celular ou também por um app cliente. Essa escolha exige definir autenticação e segurança antes de abrir serviços no dispositivo.
