# Aether — Ecossistema de Terminal e Sessões

Aether é um ecossistema para gerenciamento de terminais, sessões e aplicações, com foco em funcionamento offline e arquitetura modular.

## Componentes

| Componente | Tecnologia | Status | Descrição |
|------------|------------|--------|-----------|
| **Core** | Python 3.11+ | ✅ Estável | ConPTY Manager, IPC Protocol, Process Manager, Validators, Catalog |
| **Host** | Python + PySide6 | ✅ Funcional | Desktop UI Windows, System Tray, HostAgentManager, PyInstaller builds |
| **Mobile** | Kotlin + Compose | 🚧 Inicial | Cliente Android, UI base, estrutura Gradle |
| **Docs** | Markdown | ✅ Completa | Documentação técnica, decisões, onboarding |

## Arquitetura

```
┌─────────────────────────────────────────────────────────────┐
│                      Aether Host (Desktop)                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │   Desktop    │  │ HostAgent    │  │   IPC Client     │  │
│  │     UI       │──│  Manager     │──│   (Named Pipe)   │  │
│  └──────────────┘  └──────────────┘  └────────┬─────────┘  │
└────────────────────────────────────────────────┼────────────┘
                                                 │
                    ┌────────────────────────────┘
                    ▼
┌─────────────────────────────────────────────────────────────┐
│                     Aether Host Agent                        │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │   ConPTY     │  │   Process    │  │    IPC Server    │  │
│  │   Manager    │  │   Manager    │  │  (Named Pipe)    │  │
│  └──────────────┘  └──────────────┘  └──────────────────┘  │
│         │                │                   │               │
│         ▼                ▼                   ▼               │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              Windows APIs (ConPTY, Job Objects)       │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## Início Rápido

### Host (Windows)

```bash
cd Aplicativos/Aether/host

# Desenvolvimento
python -m aether_host.main          # Inicia Host Agent
python -m aether_host.desktop_ui.main_window  # Inicia Desktop UI

# Build executáveis
pyinstaller AetherHost.spec         # Debug (com console)
pyinstaller AetherHost.spec.production  # Produção (sem console)
# Output: dist/AetherHost.exe
```

### Mobile (Android)

```bash
cd Aplicativos/Aether/mobile/android
./gradlew assembleDebug
# Output: app/build/outputs/apk/debug/app-debug.apk
```

## Documentação

- [Índice da Documentação](docs/README.md)
- [Arquitetura](docs/02_ARCHITECTURE/)
- [Decisões Técnicas](docs/06_DECISIONS/)
- [Onboarding](docs/05_HANDOFF/ONBOARDING-TECHNICAL-REPORT.md)

## Regras de Desenvolvimento

Ver [AGENTS.md](AGENTS.md) para regras específicas do projeto.