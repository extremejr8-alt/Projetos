# RAM Guardian

Monitor de RAM, Swap, CPU e processos para Android/Termux.

## ExecuÃ§Ã£o

InstalaÃ§Ã£o editÃ¡vel, apÃ³s confirmar dependÃªncias disponÃ­veis no dispositivo:

```sh
pip install -e . --no-deps
```

Procedimento sem instalaÃ§Ã£o:

```sh
PYTHONPATH=src python -m ram_guardian.main collect --no-store --json
PYTHONPATH=src python -m ram_guardian.main monitor
```

## Testes

```sh
PYTHONPATH=src pytest -q
python -m compileall -q src tests
git diff --check
```

## CPU global

`/proc/stat` Ã© a fonte primÃ¡ria. Quando bloqueado no Android, o coletor tenta o resumo do Toybox `top` (`top -b -n 1`). A amostra expÃµe `source` como `proc_stat`, `top`, `unavailable` ou `unknown`; registros anteriores Ã  migraÃ§Ã£o aparecem como `unknown`.

`top` fornece somente percentual instantÃ¢neo. Seus contadores jiffy ficam `NULL`, nunca sÃ£o usados em deltas e nÃ£o sÃ£o preenchidos com zeros. SaÃ­da vazia, formato/valores invÃ¡lidos, timeout, comando ausente e falha de execuÃ§Ã£o resultam em `source=unavailable`, `usage_percent=null` e `error` explÃ­cito. Amostras indisponÃ­veis nÃ£o geram linha falsa no SQLite.

## RepositÃ³rio histÃ³rico somente leitura

`ram_guardian.read_repository.ReadRepository` abre exclusivamente `Config.storage_path` com URI SQLite `mode=ro`. NÃ£o cria arquivo ou diretÃ³rio, nÃ£o executa migraÃ§Ãµes e nÃ£o usa `Storage`. Valida schema v2, consulta memÃ³ria, Swap, CPU, processos e identidades `(pid, starttime_jiffies)` em intervalos explÃ­citos, com ordenaÃ§Ã£o cronolÃ³gica e limite padrÃ£o de 1000 registros.

Resultados sÃ£o dataclasses tipadas. `None` permanece `None`; zero observado permanece zero; ausÃªncia de registros retorna lista vazia. A origem CPU (`proc_stat`, `top`, `unavailable`, `unknown`) Ã© preservada.

## Caminhos

Caminhos relativos de `storage.path` e `logging.path` sÃ£o resolvidos relativos ao diretÃ³rio do arquivo de configuraÃ§Ã£o (`config/guardian.yaml` por padrÃ£o), nÃ£o ao diretÃ³rio corrente. Caminhos absolutos permanecem absolutos.

## LimitaÃ§Ãµes do timeout

O monitor usa `SIGALRM`/`ITIMER_REAL` no processo principal. Portanto, o timeout sÃ³ pode ser instalado na thread principal, Ã© processo-global e pode interferir temporariamente em outro uso de `SIGALRM`/`ITIMER_REAL`. O contexto restaura handler e timer anteriores ao sair. O monitor nÃ£o cria worker para a coleta.
