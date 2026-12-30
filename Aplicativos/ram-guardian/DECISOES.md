# DECISOES

## 2026-12-30 — Timeout sem worker

Usar `SIGALRM`/`ITIMER_REAL` no processo principal. Evita threads órfãs após timeout e mantém o monitor estritamente sequencial.

Alternativa rejeitada: `ThreadPoolExecutor`, porque `future.result(timeout=...)` não encerra o worker bloqueado.

## 2026-12-30 — RSS

Manter `rss_pages` no schema SQLite para preservar dados existentes. Expor `rss_bytes` calculado por `os.sysconf("SC_PAGE_SIZE")`; o CLI converte bytes para kB.

## 2026-12-30 — CPU global sem `/proc/stat`

No Redmi, a montagem `/proc` usa `hidepid=2`; `/proc/stat`, `/proc/loadavg` e `/proc/uptime` estão bloqueados. `/proc/cpuinfo`, sysfs de CPU e `top` estão acessíveis.

Usar `top -b -n 1` como fallback. `top -q` foi rejeitado: no Toybox 0.8.6-android ele oculta o cabeçalho, incluindo a linha `%cpu` necessária ao parser. O resumo `N%cpu ...` é convertido em `usage_percent`, limitado a 0–100. Contadores acumulados permanecem zero no fallback; o estado delta `/proc/stat` é resetado para evitar mistura de semânticas.

Validação no dispositivo: `collect --no-store --json` retornou exit code 0 e `cpu_global.usage_percent` numérico.
