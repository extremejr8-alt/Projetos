# Changelog

## Unreleased — 2026-12-16

- Fase 1: persistência SQLite v1, repositories, recovery conservador, idempotência local, API e testes adicionados no checkpoint staged; validação host reportada previamente: 31 testes passaram.
- Nesta retomada, `git diff --cached --check` passou. Testes não reexecutados: pytest ausente no Python global ativo (`No module named pytest`).
- J4 DNS recuperado; commits `ed75cb7` e `6a87d81` publicados (remote SHA `6a87d818…`). PyYAML 6.0.5 pure Python compilado e instalado sem LibYAML; RAM estável. `pydantic-core` 2.41.5 incompatível com Pydantic 2.14.4; 2.50.5 ARMv7 instalado. Imports, pip check e 24 testes do checkout legado passaram. Smoke de persistência Fase 1 pendente por checkout J4 inconsistente.
- Commit local `cc680c2` criado; push HTTPS falhou por falta de credencial interativa (`could not read Username for 'https://github.com': No such device or address`). Publicação remota pendente.
