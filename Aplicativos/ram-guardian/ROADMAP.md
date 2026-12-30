# ROADMAP

- [x] Fase 1.0: base do projeto.
- [x] Fase 1.1: coleta, persistência, monitor, logging e CLI.
- [x] Fase 1.1.1: timeout sem threads órfãs.
- [x] Fase 1.1.1: RSS em bytes com page size real.
- [x] Fase 1.1.1: testes de timeout, concorrência, RSS e fallback CPU.
- [x] Fase 1.1.1: fallback para `/proc/stat` bloqueado usando resumo do `top` do Termux.
- [x] Validação final do CLI no Redmi.
- [x] Documentação operacional inicial.

## Próxima fase

- [ ] Definir instalação oficial do pacote (`pip install -e .` ou `PYTHONPATH=src`).
- [ ] Confirmar se o caminho SQLite relativo a `config/` permanece como contrato operacional.
