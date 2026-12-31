# STATUS
Data: 2026-12-30

## Estado
- Fase 1.1 corrigida e validada no Redmi Note 11 (`2201117TG`, Android 13, Termux).
- Fase 1.2 / Etapa 1 publicada no commit `5c4c864c4387cdc619db80a61a17aa3dc30536db`.
- Fase 1.2 / Etapa 2 implementada e validada no Redmi Note 11.
- Fase 1.2 / Etapa 3: classificação descritiva de processos implementada e validada; análises futuras permanecem pendentes.
- Branch: `feature/ram-guardian-phase1.1`.

## Ambiente confirmado
- Repositório: `/data/data/com.termux/files/home/Projetos-GitHub/Aplicativos/ram-guardian`.
- `/proc/meminfo` e `/proc/self/stat`: acessíveis.
- `/proc/stat`, `/proc/loadavg` e `/proc/uptime`: bloqueados no Termux.
- Montagem `/proc`: `hidepid=2`.
- `/proc/cpuinfo`, sysfs de CPUs e `top` do Termux: acessíveis.
- Python 3.14.11, pytest 9.2.0, ARM64 (`arm64-v8a`).

## Etapa 2
- `ReadRepository` independente do `Storage` gravável.
- URI SQLite `mode=ro` e `PRAGMA query_only = ON`.
- Banco inexistente, inválido e schema incompatível geram erros controlados sem reparo.
- Consultas temporais tipadas para memória, Swap, CPU, processos e identidades por PID/starttime.
- `source` da CPU, `NULL`, zero e ausência de registros permanecem distinguíveis.
- Testes sintéticos verificam bloqueio de escrita, preservação de bytes, schema, registros, limites, ordenação, nulidade, compatibilidade e fechamento.

## Etapa 3
- Classificador independente de SQLite implementado com identidade `(pid, starttime_jiffies)`.
- Métricas, categorias descritivas, evidências, limitações e limiares configuráveis cobertos por testes.
- Detector de anomalias de RAM/Swap implementado com estados atuais, tendências, pressão, degradação e comportamento potencial de processos.
- Não há recomendações, CLI `analyze`, alertas operacionais ou gerenciamento ativo.

## Etapa 4

- Detector independente de SQLite, integrado às estruturas tipadas anteriores.
- Testes simulados cobrem RAM, Swap, tendências, pressão, ausência de histórico, dados inválidos, extremos, capacidades distintas e processos.
- Suíte completa, compilação e `git diff --check` passaram no Redmi Note 11.

## Etapa 5 — concluída
- `AnalysisService` integra histórico, classificação e detecção sem duplicar regras.
- `analysis_presenter` fornece JSON determinístico e saída terminal legível.
- CLI `analyze --hours [--limit] [--json]` preserva comandos existentes e mantém análise somente leitura.
- Dados insuficientes, inválidos, ausentes, duplicados e PID reutilizado recebem tratamento estruturado.
- Testes: 167 passaram; compilação e `git diff --check` passaram no Redmi Note 11.
