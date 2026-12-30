# ROADMAP

- [x] Fase 1.0: base do projeto.
- [x] Fase 1.1: coleta, persistÃªncia, monitor, logging e CLI.
- [x] Fase 1.1.1: timeout sem threads Ã³rfÃ£s.
- [x] Fase 1.1.1: RSS em bytes com page size real.
- [x] Fase 1.1.1: testes de timeout, concorrÃªncia, RSS e fallback CPU.
- [x] Fase 1.1.1: fallback para `/proc/stat` bloqueado usando resumo do `top` do Termux.
- [x] Fase 1.2 / Etapa 1: contratos arquiteturais de CPU e SQLite.
- [x] Fase 1.2 / Etapa 1: instalaÃ§Ã£o editÃ¡vel e contrato de caminhos.
- [x] Fase 1.2 / Etapa 2: repositÃ³rio SQLite exclusivamente somente leitura.
- [ ] Fase 1.2 / Etapa 3: inferÃªncia e funcionalidades inteligentes.

## Limites da Etapa 2

NÃ£o implementar classificaÃ§Ã£o de processos, detecÃ§Ã£o de anomalias, limiares de alerta, recomendaÃ§Ãµes, CLI `analyze` ou gerenciamento ativo.
