# PENDENCIAS

- [ ] Etapa 3: definir contratos de inferÃªncia sem acoplar regras ao SQLite.
- [ ] Etapa 3: decidir classificaÃ§Ã£o, anomalias, alertas e recomendaÃ§Ãµes.

## Resolvido na Etapa 2

- [x] ConexÃ£o SQLite URI `mode=ro` independente do `Storage` gravÃ¡vel.
- [x] Banco inexistente e diretÃ³rio inexistente tratados sem criaÃ§Ã£o.
- [x] Banco invÃ¡lido e schema incompatÃ­vel tratados sem reparo automÃ¡tico.
- [x] Consultas temporais tipadas para RAM, Swap, CPU e processos.
- [x] Identidade de processo por `(pid, starttime_jiffies)`.
- [x] Origem CPU preservada, incluindo `unknown`; `NULL`, zero e lista vazia nÃ£o sÃ£o convertidos.
- [x] Limites, ordenaÃ§Ã£o cronolÃ³gica, ausÃªncia de dados e fechamento testados.
- [x] PreservaÃ§Ã£o de schema, registros e bytes do banco verificada por testes.

## Limites preservados

NÃ£o implementar classificaÃ§Ã£o de processos, detecÃ§Ã£o de anomalias, limiares de alerta, recomendaÃ§Ãµes, CLI `analyze` ou gerenciamento ativo.
