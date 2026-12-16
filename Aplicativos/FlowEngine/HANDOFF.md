# Handoff — 2026-12-16

## Estado

- Diagnóstico J4 (2026-12-16): acesso SSH funciona com `~/.ssh/id_ed25519_j4`; Debian entrou com `PROOT_NO_SECCOMP=1 proot-distro login debian`. Debian armv7l, Python 3.13.5, pip 25.1.1 em `/usr/lib/python3/dist-packages/pip`; `/usr/bin/python3`, `/usr/bin/pip3`.
- Módulos `venv`, `ensurepip`, `setuptools`, `wheel` e `distutils` estão presentes via Debian; `python3-venv`, `python3.13-venv`, `python3-pip`, `python3-dev`, `libpython3.13-dev` instalados; cabeçalhos `/usr/include/python3.13`, libpython armhf presente.
- Causa da assertion reproduzida: `proot-distro login debian` padrão (seccomp ativo) ao executar `python3 -m venv` aborta em `./tracee/event.c:723 ... assertion "IS_IN_SYSENTER(tracee)" failed`, signal 6. Mesmo comando dentro de `PROOT_NO_SECCOMP=1 proot-distro login debian` criou venv em `/root/flowengine-diag-tmp/venv.4idiWY/env` com exit 0. Portanto, evidência aponta para interação da interceptação seccomp do PRoot com syscalls do processo venv, não defeito do módulo Python/ensurepip. Usar `PROOT_NO_SECCOMP=1` só para login Debian, preservando o Python global; não altera arquivos de configuração nem serviços. Primeiro comando temporário falhou porque `/tmp/flowengine-venv-diag.*` não existia no Debian; segundo teste isolou diretório sob `/root`.
- `pip debug --verbose` confirma tags `cp313-cp313-manylinux_2_17_armv7l`; binário `pydantic-core==2.41.5` baixou como wheel armv7 (`manylinux2014_armv7l`). A causa anterior no Termux foi target Rust indisponível, não incompatibilidade geral ARMv7; Debian consegue wheel pronta.
- PyYAML 6.0.5: `pip download --only-binary=:all:` não encontra wheel ARMv7; source `pyyaml-6.0.5.tar.gz` (137 KiB) baixa e metadados/build-deps resolvem. Opções pendentes: build nativo em venv, monitorando recursos, ou pacote Debian `python3-yaml` 6.0.2 fora do venv (menos isolamento/reprodutibilidade). Nenhum requisito instalado no venv ainda.
- Antes/depois de obter source: RAM disponível 391–466 MiB, swap disponível 662–777 MiB, disco 7.1 GiB livre. Processos `n8n start`, `n8n task-runner`, `headroom` observados ativos. Não encerrados. WAHA/9router/Tailscale não apareceram no filtro de nomes; não houve interferência ou leitura de DBs.
- Recursos J4 durante diagnóstico: RAM disponível ~391–403 MiB; swap 766–777 MiB disponível (763–769 MiB usada); `/root` com 7.1 GiB livre. Sem compilar ou instalar dependências. Serviços não inspecionados em detalhe, não tocados.
- Commit diagnóstico `ed75cb7` criado; push inicial falhou com `ssh: Could not resolve hostname github.com: Try again` (DNS transitório no container). Repetir push e verificar SHA remoto.
- Build PyYAML puro foi executado no J4: comando `pip wheel --no-deps --no-build-isolation --no-cache-dir --wheel-dir .../pure_wheel .../pyyaml-6.0.5.tar.gz -C=with-libyaml=false`; gerou wheel `cp313-cp313-linux_armv7l`, 46,092 bytes, SHA256 `d0e8fc3e...49c5a7f`, sucesso. Sem libyaml-dev, sem build paralelo. Depois: RAM available ~443 MiB (antes ~440 MiB), swap available 663 MiB (antes 666 MiB), disk livre 7.1 GiB. PyYAML instalado; `yaml.__with_libyaml__` False.
- `pydantic-core==2.41.5` instala como wheel, mas incompatível com Pydantic 2.14.4, que requer exatamente 2.50.5 (SystemError ao importar). Wheel `pydantic-core==2.50.5` cp313 ARMv7 também existe; reinstalado. Dependências/imports completos passaram; `pip check` limpo; suíte no checkout remoto J4: 24 passed, 1 warning.
- Atenção: árvore `/root/Projetos` no J4 é main antiga, não branch fase1. Criado checkout temporário detached `/root/flowengine-diag-tmp/flowengine-phase1-test` do commit remoto `6a87d81`; tentou tests e encontrou checkout sem `flowengine/storage/migrations` (módulos de persistência ausentes). Suíte 24 passou no diretório de projeto J4 antigo, não valida persistência Fase 1. Tentativa de montar checkout remoto mais novo em diretório temp segue em progresso (pip install package); sem uso de DB produção.
- `PROOT_NO_SECCOMP=1` é variável do Termux ao invocar `proot-distro login`, não comando dentro do Debian; shell anterior executou venv com esse env aplicado corretamente no login. Push publicado até `6a87d81`; depois disso sem alterações/comits locais ainda.
- Próximo: retomar resultado do setup pip no checkout temporário Fase 1, instalar wheels locais PyYAML/Pydantic-core, requisitos restantes; executar suíte e smoke completo SQLite temp.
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
