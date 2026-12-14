# AGENTS.md — Regras do Projeto Aether

Este documento define as regras específicas para o projeto Aether (core, host, mobile, docs).

## Regras Obrigatórias do Projeto

1. **Core é compartilhado** — Código em `core/` é usado por `host/` e `mobile/`. Não quebre compatibilidade.
2. **Host é Windows-only** — Código em `host/` usa APIs Windows (ConPTY, Named Pipes, Job Objects).
3. **Mobile é Android/Kotlin** — Código em `mobile/` usa Kotlin, Jetpack Compose, Gradle KTS.
4. **Docs é fonte de verdade** — Toda decisão arquitetural deve estar documentada em `docs/`.

## Estrutura de Módulos

```
Aplicativos/Aether/
├── core/           # Python: ConPTY, IPC, Process Manager, Validators, Catalog
├── host/           # Python + PySide6: Desktop UI, Host Agent, PyInstaller build
├── mobile/         # Kotlin + Compose: Android app
└── docs/           # Markdown: Arquitetura, decisões, onboarding
```

## Convenções de Código

### Python (core, host)
- Type hints obrigatórios
- `snake_case` para funções/variáveis, `PascalCase` para classes
- Docstrings estilo Google
- Validação centralizada em `core/validators.py`
- Testes em `host/tests/` com pytest

### Kotlin (mobile)
- `camelCase` para funções/variáveis, `PascalCase` para classes
- KDoc para documentação pública
- Compose para UI
- Gradle KTS para build

## IPC Protocol

Protocolo binário fixo (não alterar sem migração):
- MAGIC: `0xAETH` (4 bytes)
- VERSION: 1 (1 byte)
- TYPE: MessageType enum (1 byte)
- REQUEST_ID: u32 (4 bytes)
- PAYLOAD_LEN: u32 (4 bytes)
- FLAGS: u16 (2 bytes)
- Total header: 16 bytes + JSON payload

## Build & Distribuição

### Host (Windows)
- Debug: `pyinstaller AetherHost.spec` (console=True)
- Production: `pyinstaller AetherHost.spec.production` (console=False, UPX, strip)
- Output: `host/dist/AetherHost.exe`

### Mobile (Android)
- Debug: `./gradlew assembleDebug`
- Release: `./gradlew assembleRelease`
- Output: `mobile/android/app/build/outputs/apk/`

## Testes

```bash
# Core + Host
cd Aplicativos/Aether/host
python -m pytest tests/ -v

# Mobile
cd Aplicativos/Aether/mobile/android
./gradlew test
```

## Pendências Conhecidas

Ver `docs/06_DECISIONS/PENDENCIAS.md` para lista atualizada.