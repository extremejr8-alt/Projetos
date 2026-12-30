# RAM Guardian

Monitor de RAM, Swap, CPU e processos para Android/Termux.

## Execução

```sh
PYTHONPATH=src python -m ram_guardian.main collect --no-store --json
PYTHONPATH=src python -m ram_guardian.main monitor
```

## Testes

```sh
pytest -q
```

A coleta de CPU global depende da permissão de leitura de `/proc/stat` no Android.
