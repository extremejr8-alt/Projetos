# Handoff — 2026-12-16

## Estado

- Worktree: `/tmp/flowengine-phase1`; branch `feature/flowengine-phase1`; HEAD/base `0f96e29a442481f7a95aebb67ee956ed2ceb3a10`.
- Checkpoint Fase 1 contém 15 arquivos staged (SQLite v1, repositories, API, testes e documentação). Nenhuma alteração unstaged antes desta atualização. Não recriar worktree nem descartar staging.
- `git diff --cached --check` aprovado. A referência upstream local ainda aponta para `origin/feature/flowengine-publish-20261215`; corrigir para `origin/feature/flowengine-phase1` preservando histórico.
- O Python global ativo não tem pytest (`python3 -m pytest`: `No module named pytest`). Projeto possui `.venv`; verificar executável e usar ambiente isolado, sem alterar Python global.
- Testes ARMv7 no J4 ainda bloqueados: Termux Python não compila `pydantic-core` (target Rust `arm-unknown-linux-androideabi` não suportado); Debian PRoot encerrou tentativa de venv com assertion nativa `IS_IN_SYSENTER(tracee)`.
- Nenhum smoke test de persistência executado no dispositivo nesta retomada. Próximos testes devem usar apenas DB temporário; não tocar DBs de produção.

## GitHub

- SSH verificado: `ssh -T -i ~/.ssh/id_ed25519_github -o IdentitiesOnly=yes git@github.com` autenticou como `extremejr8-alt`. Fingerprint do host Ed25519 validado contra documentação oficial GitHub (`SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU`).
- Remote `origin` configurado em `git@github.com:extremejr8-alt/Projetos.git`; `core.sshCommand` força exclusivamente `~/.ssh/id_ed25519_github` com `IdentitiesOnly=yes`.
- Publicado branch `feature/flowengine-phase1`, sem force push. SHA remoto verificado via fetch: `2409735fc89824db0d122e09a338339f9f955b48`; contém `cc680c2` e `2409735`. Branch acompanha `origin/feature/flowengine-phase1`; árvore limpa.

- Remote `origin`: HTTPS GitHub. `git push --dry-run` anterior falhou: `fatal: could not read Username for 'https://github.com': No such device or address`.
- `credential.helper=store` configurado globalmente, mas `git credential fill` não encontra credential para github.com (falha: `could not read Username for 'https://github.com': No such device or address`). `ssh-add -l` não mostra identidade; SSH batch para GitHub indisponível. A chave `id_ed25519_j4` é exclusivamente para J4 e não deve ser usada em GitHub.
- Commit local criado: `cc680c2` (`feat(flowengine): add SQLite persistence foundation`), inclui persistência e registros. Push tentado após commit, falhou pela mesma falta de username HTTPS. Branch permanece local; upstream configurado corretamente, mas remoto não existe/foi confirmado.
- Investigar credencial existente de forma não reveladora, SSH agent/config e conexão SSH GitHub. Não solicitar, imprimir, copiar nem gravar tokens/chaves em texto.
- Assim que houver autenticação segura, configurar upstream correto, commitar o checkpoint com HANDOFF/CHANGELOG/STATUS/PENDENCIAS, enviar branch `feature/flowengine-phase1` e confirmar SHA remoto. Nunca fazer merge em main.

## Segurança

`execution.enabled` deve continuar `false`; API sem autenticação fica restrita a loopback. Não publicar credenciais, arquivos locais de DB/log/cache/venv ou dados de produção.
