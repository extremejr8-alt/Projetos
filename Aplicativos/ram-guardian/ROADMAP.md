# ROADMAP

- [x] Fase 1.0: base do projeto.
- [x] Fase 1.1: coleta, persistência, monitor, logging e CLI.
- [x] Fase 1.1.1: timeout sem threads órfãs.
- [x] Fase 1.1.1: RSS em bytes com page size real.
- [x] Fase 1.1.1: testes de timeout, concorrência, RSS e fallback CPU.
- [x] Fase 1.1.1: fallback para `/proc/stat` bloqueado usando resumo do `top` do Termux.
- [x] Fase 1.2 / Etapa 1: contratos arquiteturais de CPU e SQLite e instalação editável.
- [x] Fase 1.2 / Etapa 2: repositório SQLite exclusivamente somente leitura.
- [x] Fase 1.2 / Etapa 3: classificação descritiva de processos e consultas históricas.
- [x] Fase 1.2 / Etapa 4: detecção descritiva de anomalias de RAM, Swap e processos.
- [x] Fase 1.2 / Etapa 5: análise integrada, apresentação JSON/terminal e CLI `analyze`.
- [x] Fase 1.2: documentação e pendências revisadas; encerramento registrado.

## Limites da Fase 1.2

Análise descritiva, determinística e somente leitura. Não inferir função pelo nome, não declarar vazamento sem evidências, não gerar recomendações, scores de confiança, alertas operacionais ou executar gerenciamento ativo.

## Fase 1.3 — planejamento iniciado

O escopo funcional e os critérios de aceite ainda precisam ser definidos. Nenhuma implementação da Fase 1.3 está autorizada até que o planejamento seja aprovado e registrado em `DECISOES.md` e neste roadmap.

