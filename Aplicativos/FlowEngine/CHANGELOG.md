# Changelog

## Unreleased — 2026-12-16

- Fase 1: persistência SQLite v1, repositories, recovery conservador, idempotência local, API e testes adicionados no checkpoint staged; validação host reportada previamente: 31 testes passaram.
- Nesta retomada, `git diff --cached --check` passou. Testes não reexecutados: pytest ausente no Python global ativo (`No module named pytest`).
- Smoke ARMv7 segue bloqueado por falha de build de `pydantic-core` no Termux e assertion nativa ao iniciar venv Debian PRoot. Sem testes de aplicação ARMv7 concluídos.
- Commit local `cc680c2` criado; push HTTPS falhou por falta de credencial interativa (`could not read Username for 'https://github.com': No such device or address`). Publicação remota pendente.
