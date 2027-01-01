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


## Correções de confiabilidade publicadas — 2027-01-01
- Validação de períodos: analyze/history/top e consultas públicas do Storage rejeitam horas não finitas ou <= 0; limites inválidos são rejeitados.
- Monitor: lock advisory interprocesso via flock ao lado do banco (<database>.monitor.lock), mantido durante a execução e liberado pelo kernel quando o processo termina.
- Configuração pytest: pytest.ini permanece como fonte única; configuração duplicada removida de pyproject.toml.
- Testes adicionados para exclusão interprocesso, recuperação após morte do processo proprietário, liberação em exceção e entradas inválidas.
- **Validação pendente no Redmi Note 11:** alterações publicadas, mas ainda não executadas no dispositivo. Não habilitar Termux:Boot nem gerenciamento ativo.
- collect --json --no-store: auditoria não executou o comando porque o shell falhou ao preparar /tmp; não há evidência de defeito no coletor. Reexecutar usando diretório temporário existente.
- Concorrência SQLite e soak test continuam pendentes; integridade isolada não comprova concorrência.
