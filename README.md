# Projetos Aether

Este repositório contém todos os projetos do ecossistema Aether, organizados sob a pasta `Aplicativos/`.

## Estrutura

```
Aplicativos/
├── Aether/                 # Projeto principal Aether Host
│   ├── core/              # Núcleo compartilhado (ConPTY, IPC, etc.)
│   ├── host/              # Aether Host Desktop (Windows)
│   ├── mobile/            # Aether Mobile (Android)
│   └── docs/              # Documentação técnica
└── [outros projetos]      # Futuros projetos isolados
```

## Projetos Atuais

- **Aether Host** (`Aplicativos/Aether/host/`) — Aplicação Windows desktop para gerenciamento de terminais e sessões via ConPTY + Named Pipes
- **Aether Mobile** (`Aplicativos/Aether/mobile/`) — Aplicação Android (em desenvolvimento)

## Documentação

- [AGENTS.md](AGENTS.md) — Regras globais para agentes de IA
- [CONTRIBUTING.md](CONTRIBUTING.md) — Guia de contribuição
- [Aplicativos/Aether/docs/README.md](Aplicativos/Aether/docs/README.md) — Documentação técnica do Aether

## Desenvolvimento

Cada projeto em `Aplicativos/` é isolado e possui seu próprio:
- `AGENTS.md` — Regras específicas do projeto
- `README.md` — Documentação do projeto
- Estrutura de build/teste independente

Consulte o `README.md` de cada projeto para instruções específicas.