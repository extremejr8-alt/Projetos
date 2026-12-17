# Pendências

## Fase 1.4

- Validar no J4 a correção de concorrência em cancel endpoint e a suite após SHA posterior a `360bea2`.
- Carga J4 curta 1/2/4 concluída; sustentar carga maior em duração/volume ainda pendente sob baseline safeguards.

- Reproduzir concorrência/recovery no J4 ARMv7 no HEAD atualizado; os testes até aqui rodaram apenas em host Python 3.14.
- Fazer carga gradual J4 temporária, medir throughput/latência/RSS/RAM/swap/errors/locks/recovery e confirmar serviços individualmente antes/depois. Parar em sinais de pressão.
- Cobrir limites e tempos de backoff, retry max_attempts, claim/recovery lease expirado/esgotado, API filtros/paginação e todas transições inválidas.
- Crash/restart após commits de execução/step/op, durante retry e antes/depois conclusão; confirmar estado idempotente sem duplicação local.
- `BEGIN IMMEDIATE` resolveu race observada; analisar impacto de serialização e busy timeout sob concorrência real. Não aumentar timeout sem evidência.
- Novos testes crash pós-commit, retry cap e delays passaram em J4 SHA `5da0047`.
- CHECK `execution_steps.status` foi adicionado no schema v1, ainda precisa J4 retest. Validar possíveis DB preexistentes antes de rollout; neste estágio nenhum DB de produção foi migrado.
- SQLite local dedup/lease não garante exactly-once de efeitos externos; processo pode cair após efeito remoto antes de confirmação local. Integrações exigem idempotency/reconciliation do destino.
- Backup pré-migration e supervisão de boot continuam pendentes; não usar DB produção.

- Validar concorrência e persistência SQLite multi-processo no ARMv7 sob carga representativa antes de deployment real.
- API permanece sem autenticação: manter bind loopback até autorização segura.
- Backup automático antes de migrations não implementado; antes de qualquer DB de produção, fazer backup SQLite API e validar integrity.
- Não há worker/executor; `execution.enabled` permanece false. Idempotência local não garante exactly-once em efeitos externos.
- Matriz filtros/paginação host+J4 concluída (43 testes). Events não oferecem paginação no contrato atual.
- Backoff API validado na suíte. Aviso upstream Starlette/TestClient permanece; revisar quando dependências estabilizarem.
- Fase 1.4: carga sustentada + matriz J4 comprovadas. Aguarda decisão de aprovação.
- Supervisão/boot e operação persistente no Android não validadas; não configurar autostart nesta fase.
- Recuperar e confirmar consumo/estado WAHA, 9router e Tailscale por observabilidade específica; não foram verificados individualmente nesta sessão. n8n/task-runner/Headroom observados ativos.
- Sem executor/worker de workflows; executions são apenas registros e operações precisam de consumidor seguro. `execution.enabled` deve permanecer false.
- API de persistência ainda sem autenticação; manter somente em loopback/rede privada até implementar autorização.
- `backup_enabled` é configuração reservada; backup automático antes de migration ainda não está implementado. Antes do DB J4, fazer backup pela SQLite backup API e validar integridade.
- A camada de conexão síncrona usa lock de processo e SQLite; validar multi-processo e persistência real no ARMv7. Smoke no J4 bloqueado: Termux Python falha para dependência Rust `pydantic-core`; Debian proot falha ao iniciar venv por assertion nativa. Retomar após corrigir toolchain/proot, usando só DB temporário.
- Idempotência cobre deduplicação local, não exatamente-uma-vez em integrações externas.
- O Git local ainda não tem commit inicial; todos os arquivos do projeto permanecem untracked para revisão.
- Definir política de atualização das versões fixadas antes de atualizar dependências.
- `fastapi.testclient.TestClient` emite aviso upstream de depreciação para HTTPX; testes passam. Rever estratégia quando a dependência recomendar migração estável.
- Servidor persistente `manage.py start` não foi deixado rodando; validar manualmente no dispositivo/porta de destino.
- `status` agora consulta a API externa; testar bind/rede no dispositivo e comportamento se API estiver indisponível.
- Supervisão de boot continua externa por SO (Termux:runit/Termux:Boot, systemd, Windows Service Control Manager); não há serviço de boot incluído.
- J4 Plus não disponível nesta execução; arquitetura/consumo/permissões Termux/Debian e autostart precisam de validação no aparelho.
- Shutdown gracioso e status foram exercitados em subprocessos locais; repetir no J4 antes de deployment real.
- Métricas locais não representam hardware J4; carga, idle e restart devem ser repetidos no telefone.
- SQLite WAL passou neste filesystem Linux local; Android shared storage não recomendado, usar `$HOME` privado e validar locks após reinício no telefone.
- Termux/Debian, `runit` e `systemd` podem não estar instalados; selecionar supervisor conforme ambiente real.
- Atualização segura requer backup, parar serviço e impedir duas instâncias; procedimento documentado no README.
