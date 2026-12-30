# STATUS

Data: 2026-12-30

## Estado

- Fase 1.1 corrigida e validada no Redmi Note 11 (`2201117TG`, Android 13, Termux).
- Fase 1.2 / Etapa 1 publicada no commit `5c4c864c4387cdc619db80a61a17aa3dc30536db`.
- Fase 1.2 / Etapa 2 implementada nesta rodada; validaÃ§Ã£o final pendente.
- Branch: `feature/ram-guardian-phase1.1`.

## Ambiente confirmado

- RepositÃ³rio: `/data/data/com.termux/files/home/Projetos-GitHub/Aplicativos/ram-guardian`.
- `/proc/meminfo` e `/proc/self/stat`: acessÃ­veis.
- `/proc/stat`, `/proc/loadavg` e `/proc/uptime`: bloqueados no Termux.
- Montagem `/proc`: `hidepid=2`.
- `/proc/cpuinfo`, sysfs de CPUs e `top` do Termux: acessÃ­veis.
- Python 3.14.11, pytest 9.2.0, ARM64 (`arm64-v8a`).

## Etapa 2

- `ReadRepository` independente do `Storage` gravÃ¡vel.
- URI SQLite `mode=ro` e `PRAGMA query_only = ON`.
- Banco inexistente, invÃ¡lido e schema incompatÃ­vel geram erros controlados sem reparo.
- Consultas temporais tipadas para memÃ³ria, Swap, CPU, processos e identidades por PID/starttime.
- `source` da CPU, `NULL`, zero e ausÃªncia de registros permanecem distinguÃ­veis.
- Testes sintÃ©ticos verificam bloqueio de escrita, preservaÃ§Ã£o de bytes, schema, registros, limites, ordenaÃ§Ã£o, nulidade, compatibilidade e fechamento.

## Escopo preservado

Etapa 3 nÃ£o foi iniciada. NÃ£o hÃ¡ classificaÃ§Ã£o de processos, detecÃ§Ã£o de anomalias, limiares de alerta, recomendaÃ§Ãµes, CLI `analyze` ou gerenciamento ativo.
