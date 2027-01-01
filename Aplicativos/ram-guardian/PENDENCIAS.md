# PENDENCIAS

## Fase 1.4 — validação final pendente
- [ ] Executar PYTHONPATH=src pytest -q no Redmi Note 11.
- [ ] Executar python -m compileall -q src tests.
- [ ] Executar git diff --check.
- [ ] Validar corrida entre inventário, pidfd_open e revalidação de starttime.
- [ ] Validar falha de pidfd_open/pidfd_send_signal e resultado operacional retornado.
- [ ] Validar políticas YAML protegida e gerenciada com schema inválido, tipos incorretos e duplicatas.
- [ ] Validar corridas de desaparecimento e permissões durante a varredura de /proc.
- [ ] Medir estabilidade e consumo em período prolongado de observação.

## Limites operacionais
- Gestão ativa desabilitada por padrão.
- SIGTERM único; sem SIGKILL.
- Resultado signal_sent_unverified não confirma encerramento.
- Termux:Boot permanece opt-in e não deve ser habilitado antes da validação no dispositivo.


## Validação pós-correções — 2027-01-01
- [ ] Atualizar branch no Redmi e executar suíte completa; conferir novos testes.
- [ ] Confirmar pytest --trace-config sem warning de configuração duplicada.
- [ ] Testar lock com dois processos Python independentes no Android/Termux.
- [ ] Confirmar liberação do lock após SIGTERM/SIGINT e encerramento abrupto.
- [ ] Confirmar que segunda instância não inicia ciclos nem grava amostras.
- [ ] Reexecutar collect --json --no-store usando TMPDIR existente, sem modificar SQLite.
- [ ] Executar soak test monitorado e medir RAM/CPU/log/DB.
- [ ] Validar concorrência SQLite com dois escritores/leitores em banco temporário.
- [ ] Não habilitar Termux:Boot nem gerenciamento ativo antes da validação.
