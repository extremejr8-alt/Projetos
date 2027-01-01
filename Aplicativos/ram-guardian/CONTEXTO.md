# CONTEXTO — RAM Guardian

Ambiente oficial: Redmi Note 11 `2201117TG`/`spes`, Android 13, aarch64, Termux, usuário `u0_a302`. Repositório `/data/data/com.termux/files/home/Projetos-GitHub`, projeto `Aplicativos/ram-guardian`, branch `feature/ram-guardian-phase1.3`.

Fase 1.4: inventário `/proc`, dependências observacionais, políticas YAML schema 1, executor SIGTERM fail-closed com pidfd, auditoria, relatórios, CLI e boot opt-in. Monitor existente é o serviço foreground; não existe daemon paralelo. Gerenciamento permanece desabilitado por padrão.

Segurança: identidade PID+starttime+nome+ação; reclassificação após scan; inventário parcial bloqueia; sem pidfd execução real bloqueia; sem SIGKILL. Android pode ocultar dados. Testes: `PYTHONPATH=src pytest -q`, `python -m compileall -q src tests`, `git diff --check`.


Revisão de segurança publicada em 2027-01-01: schema separado para políticas protegidas/gerenciadas; qualquer política inválida bloqueia ações; PPID não é tratado como dependência funcional; a identidade é revalidada depois de pidfd_open; resultado de política e resultado de execução são campos distintos; varredura com corrida/desaparecimento fica parcial. A validação dos novos testes ainda precisa ser executada no Redmi antes de habilitar qualquer operação ativa.
