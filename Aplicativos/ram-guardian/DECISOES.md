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


## 2026-12-30 — Contrato de origem da CPU

`CPUSample.source` usa `proc_stat`, `top`, `unavailable` ou `unknown`. `/proc/stat` é a única fonte com contadores acumulados válidos para delta. O fallback `top` mantém apenas `usage_percent`; contadores ficam ausentes e o estado de delta é resetado. Falhas de fallback retornam indisponibilidade explícita.

## 2026-12-30 — SQLite schema v2 não destrutivo

Adicionar `source` ao histórico global de CPU. Bancos v1 são migrados preservando IDs e valores, marcando linhas históricas como `unknown`; contadores aceitam `NULL` para amostras `top`. CPU indisponível não é persistida como zeros.

## 2026-12-30 — Contrato de caminho SQLite

Caminhos relativos de storage e logging são resolvidos relativos ao diretório do arquivo de configuração. Não criar uma segunda implementação de storage nesta etapa; conexão somente leitura para análise fica na Etapa 2.

## 2026-12-30 — Instalação

Após verificar dependências, usar `pip install -e . --no-deps`. `PYTHONPATH=src` continua procedimento de desenvolvimento sem instalação.

## 2026-12-30 — Limitação de SIGALRM

`SIGALRM`/`ITIMER_REAL` permanece no processo principal para evitar worker órfão. É limitado à thread principal, processo-global e potencialmente interfere em outro handler/timer durante a coleta; o contexto restaura o estado anterior.
