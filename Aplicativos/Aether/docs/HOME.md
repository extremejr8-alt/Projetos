# Project Aether — Central de Conhecimento

> [!info] Identidade
> **Nome:** Project Aether · **Produto principal:** Aether Mobile · **Fase:** Etapa 3 — **Fase 3.1 Fundação**, **Fase 3.2 Catálogo Allowlisted**, **Fase 3.3 Readiness/Métricas**, **Fase 3.4 Process Manager**, **Fase 3.5 ConPTY Manager** e **Fase 3.6 IPC Server concluídas e verificadas**; avançando para Fase 3.7 (Integração end-to-end).

## Visão geral

Project Aether pretende transformar celular e tablet Android em um console remoto pessoal para jogos e aplicativos executados no PC Windows doméstico. Experiências pretendidas: terminal persistente, interface web para 9Router, streaming gráfico/jogos e desktop remoto.

## Estado atual

- **Implementação:** PoC isolada ConPTY + IPC local em `poc_host_conpty/` **IMPLEMENTED/TESTED/VERIFIED** (`15/15` testes em `4.888s`). Fundação do Aether Host (Fase 3.1) em `host/aether_host/` **IMPLEMENTED/TESTED/VERIFIED** (`45/45` testes). **Catálogo Allowlisted (Fase 3.2)** em `host/aether_host/catalog.py` + `validators.py` **IMPLEMENTED/TESTED/VERIFIED** (`159/159` testes). **Readiness/Métricas (Fase 3.3)** em `host/aether_host/readiness.py` + `metrics.py` **IMPLEMENTED/TESTED/VERIFIED** (`42/42` testes). **Process Manager (Fase 3.4)** em `host/aether_host/process_manager.py` **IMPLEMENTED/TESTED/VERIFIED** (`15/15` testes). **ConPTY Manager (Fase 3.5)** em `host/aether_host/conpty_manager.py` + `win32.py` **IMPLEMENTED/TESTED/VERIFIED** (`25/25` testes). **IPC Server (Fase 3.6)** em `host/aether_host/ipc_server.py` **IMPLEMENTED/TESTED/VERIFIED** (`20/20` testes). **Total: 264/264 testes host** + **15/15 PoC = 279/279 testes passando**. Aether Host definitivo Fase 3.7 (Integração end-to-end, logging, readiness check IPC, shutdown gracioso), Aether Core e Aether Mobile seguem `PLANNED`.
- **Plano mestre:** [[00_CORE/MASTER-DEVELOPMENT-PLAN]] — sequência aprovada de 12 etapas.
- **Próxima etapa:** Etapa 3 Fase 3.7 — Integração end-to-end (testes de ciclo de vida completo, logging estruturado, validação de protocolo, readiness check IPC, shutdown gracioso); aguardando aprovação explícita.
- **Etapas 1–2:** auditoria e preparação concluídas conforme estado documentado.
- **Wake-on-LAN:** adiado para Etapa 12; o PC será ligado manualmente até lá.
- **Inicialização-alvo:** PC/Host pronto entra direto no console; falha/inacessibilidade deve mostrar diagnóstico, não ser confundida com desligamento.

## Comece por aqui

1. [[README]]
2. [[00_CORE/AI-OPERATING-MANUAL]]
3. [[00_CORE/MASTER-DEVELOPMENT-PLAN]]
4. [[00_CORE/PROJECT-IDENTITY]]
5. [[00_CORE/CURRENT-STATE]]
6. [[00_CORE/NEXT-STEPS]]
7. [[05_HANDOFF/HANDOFF-CURRENT]]

## Navegação

- **Produto:** [[01_PRODUCT/PRODUCT_REQUIREMENTS]]
- **Arquitetura:** [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[02_ARCHITECTURE/ANDROID-ARCHITECTURE]] · [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]] · [[02_ARCHITECTURE/NETWORKING-AND-WOL]] · [[02_ARCHITECTURE/STREAMING-INTEGRATION]]
- **Engenharia:** [[03_ENGINEERING/DEVELOPMENT-RULES]] · [[03_ENGINEERING/TEST-STRATEGY]] · [[03_ENGINEERING/STAGE-3-HOST-PLAN]] · [[03_ENGINEERING/STAGE-3-POC-REPORT]]
- **Decisões:** [[06_DECISIONS/ADR-INDEX]] · [[06_DECISIONS/INITIAL-DECISIONS]]
- **Operações:** [[04_OPERATIONS/ENVIRONMENT-INVENTORY]] · [[04_OPERATIONS/CHANGELOG]]
- **Handoff:** [[05_HANDOFF/HANDOFF-CURRENT]] · [[05_HANDOFF/HANDOFF-TEMPLATE]]
- **Histórico técnico:** [[AUDIT-REPORT-2026-12-01]] · [[ONBOARDING-TECHNICAL-REPORT]] · [[05_HANDOFF/STREAMING-DISCONNECTION-INVESTIGATION]]

## Componentes

| Componente | Papel | Estado |
|---|---|---|
| Aether Mobile | Console Android | Planejado |
| Aether Host | Agente Windows | Fase 3.1 Fundação **IMPLEMENTED/TESTED/VERIFIED** (`45/45` testes); PoC ConPTY/IPC **IMPLEMENTED/TESTED/VERIFIED** (`15/15` testes); Fase 3.2 Catálogo **IMPLEMENTED/TESTED/VERIFIED** (`159/159` testes); Fase 3.3 Readiness/Métricas **IMPLEMENTED/TESTED/VERIFIED** (`42/42` testes); Fase 3.4 Process Manager **IMPLEMENTED/TESTED/VERIFIED** (`15/15` testes); Fase 3.5 ConPTY Manager **IMPLEMENTED/TESTED/VERIFIED** (`25/25` testes); Fase 3.6 IPC Server **IMPLEMENTED/TESTED/VERIFIED** (`20/20` testes); Host definitivo Fase 3.7 **PLANNED** |
| Aether Core | Comunicação/coordenação | Planejado |
| J4 auxiliar | Relay WoL opcional | A validar |
| Aether TV | Expansão futura | Futuro |
| Aether Portable | Expansão futura | Futuro |

## Confiança e maturidade

Distinguir direção aprovada, proposta técnica, implementação, teste e verificação. Documentação não prova implementação; código e testes reais prevalecem.