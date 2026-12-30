# ROADMAP

- [x] Fase 1.0: base do projeto.
- [x] Fase 1.1: coleta, persistência, monitor, logging e CLI.
- [x] Fase 1.1.1: timeout sem threads órfãs.
- [x] Fase 1.1.1: RSS em bytes com page size real.
- [x] Fase 1.1.1: testes de timeout, concorrência, RSS e fallback CPU.
- [x] Fase 1.1.1: fallback para `/proc/stat` bloqueado usando resumo do `top` do Termux.
- [x] Fase 1.2 / Etapa 1: contratos arquiteturais de CPU e SQLite.
- [x] Fase 1.2 / Etapa 1: instalação editável e contrato de caminhos.
- [ ] Fase 1.2 / Etapa 2: análise somente leitura e camada inteligente.

## Limites da Etapa 1

Não implementar classificação de processos, detecção de anomalias, recomendações ou gerenciamento ativo.
