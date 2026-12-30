# STATUS

Data: 2026-12-30

## Estado

- Fase 1.1 corrigida e validada no Redmi Note 11 (`2201117TG`, Android 13, Termux).
- Branch: `feature/ram-guardian-phase1.1`.
- Commit-base: `94267f3`.
- Testes pós-patch: **88 passed** em 11.95s.
- CLI real `collect --no-store --json`: aprovado, exit code 0.
- `git diff --check`: aprovado.
- `python -m compileall -q src tests`: aprovado.

## Ambiente confirmado

- `/proc/meminfo` e `/proc/self/stat`: acessíveis.
- `/proc/stat`, `/proc/loadavg` e `/proc/uptime`: bloqueados no Termux.
- Montagem `/proc`: `hidepid=2`.
- `/proc/cpuinfo`, sysfs de CPUs e `top` do Termux: acessíveis.

## Correções aplicadas

- RSS usa tamanho de página real via `os.sysconf("SC_PAGE_SIZE")`.
- Timeout usa `SIGALRM`/`ITIMER_REAL` no processo principal, sem threads worker.
- Execuções simultâneas do monitor são rejeitadas por lock.
- CPU global usa fallback `top` quando `/proc/stat` está bloqueado; o resumo é convertido em `usage_percent` limitado a 0–100.
- `pytest.ini` inclui `pythonpath = src`; `pytest -q` funciona diretamente.
- Testes cobrem RSS, timeout, ausência de thread órfã, concorrência e fallback CPU.
- README e documentos operacionais adicionados.

## Estado de persistência

Nenhuma migração destrutiva. O schema SQLite mantém `rss_pages`; RSS em bytes usa o page size do sistema. A coleta validada usou `--no-store`, portanto não alterou o banco.
