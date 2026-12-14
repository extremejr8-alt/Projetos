# ADR-0010 — Modelo de Execução do Aether Host: Agente na Sessão do Usuário e IPC Local com ACL/SID

Links: [[HOME]] · [[06_DECISIONS/ADR-INDEX]] · [[06_DECISIONS/INITIAL-DECISIONS]] · [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]] · [[03_ENGINEERING/STAGE-3-HOST-PLAN]]

- **Status:** Accepted (escopo inicial da Etapa 3)
- **Data:** 2026-12-03
- **Responsável:** Projeto / Responsável pelo Project Aether

## Contexto

Serviços Windows executam na Session 0 e são isolados da sessão gráfica/interativa do usuário. Até a Etapa 12 (WoL/inicialização remota), o computador é ligado manualmente com sessão de usuário ativa. É necessário definir o modelo de execução inicial do Host e a proteção do IPC local.

## Opções consideradas

1. **Agente interativo executado na sessão do usuário Windows** + **IPC local protegido por ACL/SID**.
2. **Serviço Windows Session 0 puro** (isolado de sessão interativa; exigiria elevação e `CreateProcessAsUser`).
3. **Modelo híbrido** (supervisor Session 0 + agente de usuário via Named Pipe).

## Decisão

Adotar (`D3.2`) **agente interativo na sessão do usuário** com **IPC local protegido por ACL e SID do usuário atual**, sem criar serviço Windows nem implementar supervisor Session 0 nesta fase.

## Justificativa

- Menor privilégio: executa apenas com o token do usuário logado.
- Acesso direto à sessão interativa e à API `CreatePseudoConsole` (`[desktop apps only]`) sem cruzar Session 0.
- Restrição de acesso local por DACL explícita ligada ao SID do usuário atual e rejeição de clientes remotos no Named Pipe.

## Consequências positivas

- Arquitetura simples, auditável e alinhada ao fluxo manual de inicialização das Etapas 3–11.
- Fronteira interna compatível com eventual adição de supervisor Session 0 na Etapa 12.

## Consequências negativas e riscos

- O agente não fica disponível antes do logon do usuário no Windows.
- Falha ou encerramento da sessão do usuário encerra o agente até reabertura.

## Evidências e referências

- [Microsoft — CreatePseudoConsole](https://learn.microsoft.com/en-us/windows/console/createpseudoconsole)
- [[03_ENGINEERING/STAGE-3-HOST-PLAN]]

## Plano de revisão

Reavaliar na **Etapa 12 (Wake-on-LAN e inicialização remota)** caso seja exigida disponibilidade de readiness pré-logon.
