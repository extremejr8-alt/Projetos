# Pendências

## Fase 1.5.2 — Integração Loader/Validator com API e Persistência (concluída no host aarch64)

- Endpoints REST: `POST/GET/PUT/DELETE /api/v1/workflows`, `POST /api/v1/workflows/validate`, `GET /api/v1/workflows/schema` implementados.
- Validação obrigatória em criação/atualização: sintática, estrutural e semântica antes de persistir.
- Repository `create_workflow`/`update_workflow` com `validate=True` (default); `validate_workflow_definition` standalone.
- `delete_workflow` com verificação de integridade (bloqueia se houver execuções).
- JSON Schema automático via `WorkflowDefinition.model_json_schema()`; OpenAPI via modelos Pydantic.
- Testes: 4 novos testes API (validate, schema, delete, delete com execuções) + 82 anteriores = 86 testes.
- Suite completa: 86 testes passam; `pip check` limpo; `git diff --check` limpo.
- `execution.enabled: false` mantido.
- **Validação host aarch64**: 86 passed, live server OK, memória OK, bind 127.0.0.1 OK

## Fase 1.5.2 — Validação J4 ARMv7 ✅ CONCLUÍDA (2026-12-17)

- Suite completa: 86 testes passam (57.37s, 0 falhas) ✅
- 11 endpoints live server: ALL PASSED ✅
- Memória: RSS idle 30.3 MiB, delta +2.6 MiB (10 workflows) ✅
- Bind 127.0.0.1: confirmado ✅
- `execution.enabled: false`: confirmado ✅
- Banco produção: não acessado ✅
- Serviços: n8n, Headroom, 9router ativos e inalterados ✅
- Dependências ARMv7: PyYAML 6.0.5 puro, Pydantic 2.14.4, pydantic-core 2.50.5 (wheel), FastAPI 0.168.1, Uvicorn 0.57.0

## Fase 1.5.3 — Execution Context, Node Interface e Node Registry ✅ CONCLUÍDA (2026-12-17)

- **ExecutionContext**: isolado por execução, thread-safe, serialização JSON/dict, variáveis, node_results, outputs, estados com timestamps.
- **NodeInterface**: contrato ABC com metadata, config_schema (Pydantic), inputs/outputs, execute_sync/execute_async, validação, erro estruturado.
- **NodeRegistry**: singleton thread-safe, registro/consulta/listagem, compatibilidade workflow (known/available/missing/unknown/executable).
- **Core Nodes (6)**: core.start, core.end, core.task (ações seguras), core.condition (operadores + expressões limitadas), core.delay (limite 1h), core.transform (template substitution).
- **Schema-only nodes**: core.parallel, core.merge, core.http, core.subworkflow (sem implementação).
- **Validator integration**: `check_implementations=True` distingue tipos conhecidos de executáveis; warnings para missing.
- **API**: validate/schema endpoints expõem disponibilidade de implementações.
- **Testes**: 112 novos testes (execution_context, node_interface, node_registry, core_nodes, integration).
- **Suite**: 198 testes passam; `pip check` limpo; `execution.enabled: false` mantido.
- **Compatibilidade**: Python 3.13+, ARMv7/ARM64/x86_64; sem deps nativas novas.

## Validação Fase 1.5.3 — Host aarch64 ✅ CONCLUÍDA (2026-12-17)

- **Suite completa**: 198 testes passam (0 falhas) em 20.6s
- **Testes específicos**: 15 execution_context + 17 node_interface + 21 node_registry + 49 core_nodes + 10 integration = 112 novos
- **Serialização/Deserialização**: ✅ to_dict/from_dict preserva estado completo
- **Isolamento concorrente**: ✅ 10 threads × 100 variáveis, sem vazamento
- **ConditionNode seguro**: ✅ 14 operadores + expressões; injeção `__import__('os').system()` bloqueada (retorna False)
- **Cancelamento async DelayNode**: ✅ `asyncio.CancelledError` propagado
- **Validator+Registry**: ✅ known/available/missing/unknown/executable corretos
- **API `/validate`**: known_types, available_types, missing_implementations, unknown_types, executable
- **API `/schema`**: available_types (6), missing_implementations (4: parallel, merge, http, subworkflow)
- **pip check**: ✅ limpo
- **Memória RSS**: 80.3 MiB peak
- **RAM/Swap**: MemAvailable 2.0 GB, SwapFree 2.8 GB
- **execution.enabled: false**: ✅ confirmado

## Validação Fase 1.5.3 — J4 ARMv7 (BLOQUEADA — dispositivo inacessível)

- **Status**: Não foi possível conectar ao Samsung Galaxy J4 Plus (ARMv7 32-bit, armv7l) via SSH
- **Tentativa**: Scan de rede 192.168.1.0/24, 192.168.0.0/24, 10.0.0.0/24 com chave `~/.ssh/id_ed25519_j4` — todos timeout
- **Pré-requisito**: Dispositivo deve estar online na mesma rede, com Termux + SSH daemon ativo, Debian PRoot instalado
- **Ação necessária**: Conectar fisicamente ao J4, verificar IP, garantir SSH/Termux ativos, então executar validação

### Checklist J4 (pendente execução no dispositivo):
  - [ ] `uname -m` → `armv7l`
  - [ ] Python 3.13.5 armv7l
  - [ ] `pip check` limpo
  - [ ] Suite 198 testes: 0 falhas
  - [ ] Testes específicos: isolamento, serialização, sync/async, registry concorrência, 6 core nodes, condition safe, async cancel, validator+registry
  - [ ] Memória RSS < 100 MiB
  - [ ] Bind 127.0.0.1 confirmado
  - [ ] `execution.enabled: false` confirmado
  - [ ] Banco produção não acessado
  - [ ] Serviços n8n/Headroom/9router/WAHA/Tailscale inalterados

## Fase 1.5.4 — Próximos passos

- Runtime de execução de workflows (engine, scheduler, task runners).
- Worker/consumer para processar operações enfileiradas.
- Testes de integração completos: Loader → Validator → API → Repository → Runtime.
- Documentação de contratos de execução (inputs/outputs, step results, error handling).

## Fase 1.4 — aprovada

- Carga sustentada + matriz J4 comprovadas.
- Matriz filtros/paginação host+J4 concluída (43 testes). Events não oferecem paginação no contrato atual.
- Backoff API validado na suíte. Aviso upstream Starlette/TestClient permanece; revisar quando dependências estabilizarem.
- Supervisão/boot e operação persistente no Android não validadas; não configurar autostart nesta fase.
- Sem executor/worker de workflows; `execution.enabled` deve permanecer false.
- API de persistência ainda sem autenticação; manter somente em loopback/rede privada até implementar autorização.
- `backup_enabled` é configuração reservada; backup automático antes de migration não implementado.
- Validação multi-processo e persistência real no ARMv7: Smoke no J4 bloqueado por toolchain (Termux Python falha para `pydantic-core`; Debian proot assertion nativa).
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
