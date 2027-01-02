# ROADMAP

- [x] Fase 1.0: base do projeto.
- [x] Fase 1.1: coleta, persistência, monitor, logging e CLI.
- [x] Fase 1.1.1: timeout, RSS e fallback de CPU.
- [x] Fase 1.2: histórico somente leitura, classificação, detecção e análise integrada.
- [x] Fase 1.3: recomendações explicáveis e integração à CLI.
- [ ] Fase 1.4: gerenciamento semiautônomo Modelo B — correções de segurança publicadas; validação final no Redmi pendente.

## Critérios restantes da Fase 1.4

- [x] Integrar inventário observacional ao ciclo do monitor, com snapshot limitado e substituição atômica.
- [x] Isolar falhas de observação para não interromper a coleta principal.
- [ ] Validar integração, permissões /proc e consumo no Redmi Note 11.
- [ ] Executar observação prolongada e confirmar estabilidade do snapshot.

- [ ] Executar suíte completa no Redmi Note 11 ARM64.
- [ ] Confirmar compilação e diff limpo.
- [ ] Validar schema de políticas protegidas e gerenciadas, inclusive arquivos inválidos.
- [ ] Validar revalidação pós-pidfd e falha de sinalização.
- [ ] Validar comportamento de inventário parcial e corridas em /proc.
- [ ] Executar período de observação sem gerenciamento ativo.

## Limites
Dry-run padrão; apenas SIGTERM; sem SIGKILL. Nenhum processo é encerrado automaticamente. A relação pai-filho é observacional e não prova dependência funcional. Não criar Fase 1.5.


## Correções de confiabilidade (dentro da Fase 1.4)
- [x] Validadores de janelas históricas e limites na CLI/API.
- [x] Lock interprocesso do monitor via flock.
- [x] Configuração pytest consolidada em pytest.ini.
- [ ] Validar lock e concorrência real no Redmi Note 11.
- [ ] Executar soak test e validar recuperação operacional.
- [ ] Validar concorrência SQLite em banco temporário.


## Revisão de confiabilidade — dentro da Fase 1.4
- [x] Separar suficiência por quantidade de amostras de cobertura temporal observada.
- [x] Expor percentual e método de cobertura na saída JSON e terminal.
- [x] Adicionar teste de regressão para janela solicitada muito maior que o span observado.
- [x] Incluir Black e Ruff no CI.
- [ ] Aguardar CI da revisão e executar os novos testes no Redmi Note 11.
- [ ] Executar soak test e validar recuperação operacional.
- [ ] Validar concorrência SQLite em banco temporário.
