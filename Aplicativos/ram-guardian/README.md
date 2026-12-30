# RAM Guardian

Monitor de RAM, Swap, CPU e processos para Android/Termux.

## Execução

Instalação editável, após confirmar dependências disponíveis no dispositivo:

```sh
pip install -e . --no-deps
```

Procedimento sem instalação:

```sh
PYTHONPATH=src python -m ram_guardian.main collect --no-store --json
PYTHONPATH=src python -m ram_guardian.main monitor
```

Depois da instalação editável:

```sh
python -m ram_guardian.main collect --no-store --json
```

## Testes

```sh
PYTHONPATH=src pytest -q
python -m compileall -q src tests
git diff --check
```

## CPU global

`/proc/stat` é a fonte primária. Quando bloqueado no Android, o coletor tenta o resumo do Toybox `top` (`top -b -n 1`). A amostra expõe `source` como `proc_stat`, `top` ou `unavailable`; registros anteriores à migração aparecem como `unknown`.

`top` fornece somente percentual instantâneo. Seus contadores jiffy ficam `NULL`, nunca são usados em deltas e não são preenchidos com zeros. Saída vazia, formato/valores inválidos, timeout, comando ausente e falha de execução resultam em `source=unavailable`, `usage_percent=null` e `error` explícito. Amostras indisponíveis não geram linha falsa no SQLite.

## Caminhos

Caminhos relativos de `storage.path` e `logging.path` são resolvidos relativos ao diretório do arquivo de configuração (`config/guardian.yaml` por padrão), não ao diretório corrente. Caminhos absolutos permanecem absolutos.

## Limitações do timeout

O monitor usa `SIGALRM`/`ITIMER_REAL` no processo principal. Portanto, o timeout só pode ser instalado na thread principal, é processo-global e pode interferir temporariamente em outro uso de `SIGALRM`/`ITIMER_REAL`. O contexto restaura handler e timer anteriores ao sair. O monitor não cria worker para a coleta.
