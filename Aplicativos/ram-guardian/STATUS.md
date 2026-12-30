# STATUS

Data: 2026-12-30

## Estado

- Fase 1.1 corrigida e validada no Redmi Note 11 (`2201117TG`, Android 13, Termux).
- Fase 1.2 / Etapa 1 implementada: contratos arquiteturais de CPU, SQLite, instalação e timeout.
- Branch: `feature/ram-guardian-phase1.1`.
- Commit-base: `8fa6022286bd6a03a829bfd6f3efd186e7f34402`.
- Validação final da Etapa 1: aprovada; 100 testes passaram no Redmi.

## Ambiente confirmado

- `/proc/meminfo` e `/proc/self/stat`: acessíveis.
- `/proc/stat`, `/proc/loadavg` e `/proc/uptime`: bloqueados no Termux.
- Montagem `/proc`: `hidepid=2`.
- `/proc/cpuinfo`, sysfs de CPUs e `top` do Termux: acessíveis.
- Python 3.14.11, pytest 9.2.0, arquitetura ARM64.

## Correções aplicadas

- CPU global declara `source`: `proc_stat`, `top`, `unavailable` ou `unknown`.
- Fallback `top` não fabrica contadores, não calcula deltas jiffy e registra falhas explicitamente.
- CPU indisponível não vira percentual zero nem linha falsa no SQLite.
- SQLite migra de forma não destrutiva para schema v2; linhas existentes recebem `source='unknown'` e seus IDs/dados são preservados.
- Caminhos relativos de SQLite/log são relativos ao arquivo de configuração.
- Instalação oficial documentada como `pip install -e . --no-deps`; `PYTHONPATH=src` permanece fallback de desenvolvimento.
- Timeout documenta a limitação de `SIGALRM`/`ITIMER_REAL`, com restauração do estado anterior.

## Escopo preservado

Etapa 2 não foi iniciada. Não há classificação de processos, detecção de anomalias, recomendações ou gerenciamento ativo.
