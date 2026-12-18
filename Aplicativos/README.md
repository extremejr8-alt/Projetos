# Catálogo de Projetos Aplicativos

Este diretório contém todos os projetos de aplicações do ecossistema Aether. Cada subpasta é um projeto isolado e independente.

## Projetos

### Aether
**Aplicativos/Aether/** — Projeto principal do ecossistema

- **core/** — Núcleo compartilhado (ConPTY Manager, IPC Protocol, Process Manager)
- **host/** — Aether Host Desktop (Windows) — Aplicação nativa Windows para gerenciamento de terminais
- **mobile/** — Aether Mobile (Android) — Cliente móvel em desenvolvimento
- **docs/** — Documentação técnica centralizada

#### Status
- ✅ Core: ConPTY, IPC, Process Manager implementados e testados
- ✅ Host: Desktop UI funcional, IPC client, HostAgentManager com auto-start
- 🚧 Mobile: Estrutura Android criada, UI base Compose
- ✅ Docs: Documentação técnica organizada

### Luiggi Cloud
**Aplicativos/LuiggiCloud/** — Aplicativo Android nativo para acompanhar o Galaxy J4 Plus.

- Kotlin, Jetpack Compose e Material 3
- Android 9 (API 28) ou superior; alvo inicial ARMv7
- Estrutura inicial em preparação; monitoramento e comunicação ainda não implementados

---

## Adicionando Novos Projetos

1. Crie pasta em `Aplicativos/<nome-do-projeto>/`
2. Adicione `AGENTS.md` específico do projeto
3. Adicione `README.md` do projeto
4. Mantenha isolamento — não compartilhe código diretamente entre projetos (use `core/` para compartilhado)
5. Atualize este catálogo
