# Changelog

## Unreleased — 2026-12-16

- Fase 1: persistência SQLite v1, repositories, recovery conservador, idempotência local, API e testes adicionados no checkpoint staged; validação host reportada previamente: 31 testes passaram.
- Nesta retomada, `git diff --cached --check` passou. Testes não reexecutados: pytest ausente no Python global ativo (`No module named pytest`).
- Diagnóstico J4: venv falha com PRoot seccomp e funciona com `PROOT_NO_SECCOMP=1`; `pydantic-core==2.41.5` tem wheel cp313 ARMv7. PyYAML 6.0.5 requer source (137 KiB baixado; build não tentado). Recursos e processos registrados em HANDOFF. Smoke de aplicação pendente.
- Commit local `cc680c2` criado; push HTTPS falhou por falta de credencial interativa (`could not read Username for 'https://github.com': No such device or address`). Publicação remota pendente.
