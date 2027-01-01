# STATUS
Data: 2027-01-01

## Estado verificado no GitHub
- Fase 1.4 permanece em correção de segurança e implantação observacional.
- Foram corrigidos: schema distinto para políticas protegidas/gerenciadas, bloqueio fail-closed quando qualquer política é inválida, distinção entre PPID observacional e dependência funcional, revalidação da identidade após pidfd_open, resultado de execução separado da decisão de política e contabilização de corridas durante inventário.
- A execução ativa continua desabilitada por padrão. Não habilitar Termux:Boot nem autorizar SIGTERM em produção até validar a revisão no Redmi Note 11.

## Validação pendente
- Executar no Redmi: PYTHONPATH=src pytest -q.
- Executar: python -m compileall -q src tests.
- Executar: git diff --check.
- Executar CLI inventory/policy/terminate em dry-run.
- Validar testes de corrida pidfd, YAML inválido, inventário parcial e dependências.
- Confirmar consumo e estabilidade em observação prolongada.

## Limites
- Apenas SIGTERM; sem SIGKILL.
- Dry-run padrão; sinal enviado não equivale a processo encerrado.
- Android/SELinux pode ocultar processos e bloquear operações.
- Nenhuma alegação de validação no dispositivo é feita neste status.
