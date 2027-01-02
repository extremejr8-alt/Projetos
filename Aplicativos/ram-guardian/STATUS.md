# STATUS
Data: 2027-01-01

## Estado verificado no GitHub

## Integração observacional contínua — 2027-01-02
- Implementado `ProcessObserver`: inventário e classificação de processos em cada ciclo do monitor quando explicitamente habilitado.
- Snapshot atual gravado atomicamente em `config/reports/process_inventory_latest.json`; o arquivo é substituído em vez de gerar relatórios ilimitados.
- Falhas de observação são fail-soft e não interrompem a coleta de RAM/CPU.
- Nenhuma ação de gerenciamento é executada; SIGTERM continua fora do loop de monitoramento.
- **Validação pendente:** CI e execução da suíte completa no Redmi após atualizar a branch. Não considerar a integração validada em dispositivo ainda.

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


## Revisão de cobertura temporal e qualidade — 2027-01-01
- A auditoria no Redmi confirmou 202 testes aprovados na revisão anterior, mas identificou que `history_sufficient` representava somente quantidade mínima de amostras, não cobertura da janela solicitada.
- A análise agora expõe `observed_span_coverage_percent`, duração solicitada/observada e método de cálculo. A cobertura representa somente o span entre a primeira e a última amostra válida; não comprova continuidade.
- Cobertura parcial gera limitação explícita no JSON e na apresentação terminal. `history_sufficient` permanece como indicador de quantidade mínima de amostras, preservando a distinção semântica.
- O teste de regressão usa uma janela solicitada de 3600 segundos com amostras concentradas em 20 segundos e verifica que suficiência por quantidade não mascara a cobertura temporal baixa.
- O workflow instala o extra `dev`, executa `black --check src tests` em modo não bloqueante e `ruff check src tests` como gate. Black identificou 29 arquivos legados fora do formato padrão; não foi aplicada reformatação global nesta correção.
- **Validação pendente desta revisão:** executar CI e repetir testes no Redmi Note 11. Os 202 testes da auditoria anterior não validam estas alterações novas.
- Permanecem pendentes: soak test, concorrência SQLite prolongada, recuperação operacional e validação PRoot se ele fizer parte do ambiente de implantação.
