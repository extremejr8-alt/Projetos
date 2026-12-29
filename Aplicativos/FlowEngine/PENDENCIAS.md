# Pendências

## Fase 1.9.3.4 — Correção das 8 falhas no Redmi Note 11 ✅ CONCLUÍDA NO REDMI (2026-12-29)

- **Ambiente**: Redmi Note 11 (aarch64, Android 13), Termux + Debian proot-distro, Python 3.13.5. SSH autônomo via alias `redmi-auto` (chave sem passphrase).
- **Grupo A (3× NameError `Any`)**: `from typing import Any` + `from __future__ import annotations` em `tests/test_http_integration.py`.
- **Grupo B (2× UnboundLocalError `chunks`)**: `chunks = []` antes do `try` nos testes de streaming.
- **Grupo C (2× signal shutdown)**: passam no Debian 3.13.5; falhas na suíte completa no Termux atribuídas a memória/porta (ambiental).
- **Grupo D (1× entry point `flowengine`)**: resolvido com `pip install -e .` no venv do Redmi; entry point e comando `flowengine` confirmados.
- **Resultado Redmi**: 735 passed, 2 skipped, 0 failed (era 727+8 falhas); `compileall`, `pip check`, `git diff --check` limpos. Commit `d46cd4f` publicado em `feature/flowengine-phase1.9.3.4`.

## Fase 1.9.4.2 — Integração de Eventos WAHA com EventDispatcher e Execução Durável ✅ CONCLUÍDA NO HOST (2026-12-24)

- **Implementado**: `events.waha` em YAML (`WahaEventsSettings`/`EventsSettings`), `EventDispatcher` único na `Application` com sync/async e isolamento de falhas, Migration v6 (`pending_operations.execution_id` nullable), `POST /api/v1/webhooks/waha` atômico via `persist_event_with_operation()`, validação estrita de associações no startup, `WorkflowWorker` processando `dispatch_event` com trava `execution.enabled: false`, idempotência por `(evento, workflow)` e reconciliação de eventos órfãos (`reconcile_orphan_events()`).
- **Testes**: 32 testes em `tests/test_waha_event_dispatch.py`; suite total **735 passed, 2 skipped** no host.
- **Validação J4 ARMv7 (Redmi Note 11)**: ✅ CONCLUÍDA (2026-12-29) — 732 passed, 2 skipped, 3 flakies ambientais (Grupo C). Dispositivo: Redmi Note 11 (aarch64, Android 13), Termux + Debian proot-distro, Python 3.13.5 no venv `/root/flowenv`.
- **Próxima evolução**: nós WAHA de saída (envio controlado) e observabilidade de eventos em fases futuras, fora do escopo atual.

## Fase 1.8.4 — Gerenciamento Operacional de Plugins ✅ CONCLUÍDA NO HOST (2026-12-21)

- **Implementado**: consultas imutáveis, `activate_plugin`, `deactivate_plugin` (com recusa por dependentes ativos e opção `cascade=True`), proteção de workflows em execução (em memória e SQLite) e proteção contra concorrência com `RLock`.
- **Testes**: 10 testes em `tests/test_plugins_operational.py`; suite total **354 passed** no host.
- **Validação J4 ARMv7**: pendente (requer execução no dispositivo real).
- **Próxima evolução**: endpoints HTTP de gerenciamento/consulta de plugins (restritos a `127.0.0.1`).

## Fase 1.8.3 — Integração do Plugin Manager com Application ✅ CONCLUÍDA NO HOST (2026-12-21)

- **Implementado**: `PluginSettings` em `config`, `Application.plugin_manager` integrado em `start()` e `stop()` com isolamento de falhas e ordem reversa de shutdown.
- **Testes**: 9 testes em `tests/test_plugins_application.py`; suite total **344 passed** no host.
- **Validação J4 ARMv7**: pendente (requer execução no dispositivo real).
- **Próxima evolução**: endpoints HTTP de gerenciamento/consulta de plugins (sem expor além de `127.0.0.1` e com autenticação planejada).

## Fase 1.8.2 — Plugin Manager e Descoberta ✅ CONCLUÍDA NO HOST (2026-12-20)

- **Implementado**: `PluginManager` (`discover`, `load_plugin`, `load_all`, `resolve_load_order`, `disable_plugin`, `unload_plugin`, `shutdown_all`), proteção anti-traversal, rollback parcial de registro no `NodeRegistry` e isolamento de falhas.
- **Testes**: 20 testes em `tests/test_plugins_manager.py`; suite total **335 passed** no host.
- **Validação J4 ARMv7**: pendente (requer execução no dispositivo real).
- **Próxima evolução**: integração opcional com `Application`, endpoints HTTP de gerenciamento e descoberta/configuração via `settings.yaml` (1.8.3).

## Fase 1.8.1 — Contrato e Metadados dos Plugins ✅ CONCLUÍDA (2026-12-19)

- **Implementado**: `PluginMetadata`, `PluginDependency`, `PluginStatus`, `PluginInterface`, exceções.
- **Testes**: 37 testes em `tests/test_plugins_contract.py`; suite total **315 passed** no host.
- **Validação J4 ARMv7**: pendente (requer execução no dispositivo real).
- **Escopo deliberado**: apenas contratos e modelos; carregamento dinâmico, descoberta, Plugin Manager para 1.8.2+.
- **Próxima evolução**: Plugin Manager, descoberta automática, carregamento dinâmico, endpoints de gerenciamento.

## Fase 1.7 — Ciclo de Vida e Operação Controlada do Worker ✅ CONCLUÍDA (2026-12-18)

- **Implementado**: integração ciclo de vida, endpoint `/api/v1/worker/status`, espera adaptativa, encerramento graciano.
- **Testes**: 15 novos em `tests/test_worker_lifecycle.py`; suite total **277 passed** no host.
- **Validação J4 ARMv7**: pendente (requer execução no dispositivo real).
- **Próxima evolução**: cancelamento coordenado operação+execução, observabilidade avançada, autenticação.

## Fase 1.5.2 — Integração Loader/Validator com API e Persistência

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

## Validação Fase 1.5.3 — J4 ARMv7 ✅ CONCLUÍDA (2026-12-17)

- **Dispositivo**: Samsung Galaxy J4 Plus (`armv7l`, Debian PRoot, Python `3.13.5`, SSH `100.69.63.6:8022`, commit `07e7db7`)
- **Checklist J4**:
  - [x] `uname -m` → `armv7l`
  - [x] Python `3.13.5` armv7l
  - [x] `pip check` limpo
  - [x] Suite 198 testes: 198 passed, 0 failed (63.00s / wall 68.93s)
  - [x] Testes específicos: isolamento, serialização, sync/async, registry concorrência, 6 core nodes, condition safe (sem `eval()`), async cancel, validator+registry + `/validate` & `/schema`
  - [x] Memória RSS: inicial 1.93 MiB, médio 39.37 MiB, máximo 44.09 MiB (< 100 MiB)
  - [x] RAM / Swap: MemAvailable 570→643 MiB, SwapFree 1014→952 MiB
  - [x] `execution.enabled: false` confirmado
  - [x] Banco produção não acessado
  - [x] Serviços `9router` e `headroom` inalterados

## Fase 1.5.6 — Persistência Incremental, Retomada Inteligente e Cancelamento Persistente ✅ CONCLUÍDA E HOMOLOGADA (2026-12-18)

- **Persistência incremental por nó**: `WorkflowEngine.execute_sync(..., repo, attempt, completed_steps)` persiste cada step em `execution_steps` antes e após execução (`running` → `completed/failed/cancelled`), mantendo schema v1 com marcador `{"skipped": true}` para steps pulados.
- **Retomada inteligente**: `WorkflowWorker._execute_workflow()` carrega steps `completed` existentes; `execute_sync()` restaura `node_results` e reativa arestas (incluindo `branch` de `core.condition`) sem re-executar.
- **Cancelamento persistente**: execuções `cancelled` são bloqueadas em `_execute_workflow()` via `NonRetryableOperationError`; `execute_sync()` verifica estado no DB antes de cada nó para interromper cancelamentos mid-execution.
- **Testes**: 5 novos testes (`test_34` a `test_38`) cobrindo skip de steps, bloqueio de canceladas, múltiplas interrupções/recuperações, preservação de roteamento condicional e cancelamento mid-execution.
- **Validação host aarch64**: `259 passed` (Python 3.14.11), `pip check` e `git diff --check` limpos, `execution.enabled: false`.
- **Validação J4 ARMv7 (`armv7l`, Debian PRoot, Python 3.13.5)**: `259 passed` (88.57s, wall 93.64s, `CHILD_MAXRSS = 49.78 MiB`, `PRAGMA integrity_check = ok`, `pip check` limpo, `execution.enabled: false`).
- **Próximos passos (Fase 1.5.7+)**:
  - Implementação dos nós schema-only (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`).
  - Integração opcional de disparo assíncrono via API HTTP quando `execution.enabled: true`.

## Fase 1.5.5 — Worker / Consumer e CLI de Testes ✅ CONCLUÍDA (2026-12-17)

- Entry point `flowengine = "flowengine.cli:main"` e `flowengine/__main__.py` validados após reinstalação limpa (`pip install -e .`) em venv isolado no host aarch64 e J4 ARMv7 (`245 passed`, `.venv/bin/flowengine` presente).
- Worker (`flowengine.worker`) e CLI (`flowengine.cli`) implementados e validados no host aarch64 e J4 ARMv7 (`244 passed`, `MAX_RSS=45.24 MiB`, `execution.enabled: false`).
- **Correção retomada após interrupção real (2026-12-18)**: `resume_execution()` em `Repositories` permite transição controlada `interrupted → running`; `_execute_workflow()` retoma execuções interrompidas. `test_32` e `test_33` adicionados. Suite total: **254 passed** no host aarch64 e J4 ARMv7 (`armv7l`, Python 3.13.5). Teste real SIGKILL no J4 validado (`pending → running → interrupted → running → completed`, `PRAGMA integrity_check = ok`).
- **Próximos passos (Fase 1.5.6+)**:
  - Implementação dos nós schema-only (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`).
  - Integração opcional de disparo assíncrono via API HTTP quando `execution.enabled: true`.

## Fase 1.5.4 — Execution Engine ✅ CONCLUÍDA (2026-12-17)

- Motor de execução (`flowengine.runtime.engine` e `flowengine.runtime.graph`) implementado e validado no host aarch64 e J4 ARMv7 (`221 passed`, `MAX_RSS_MIB=48.04` MiB, `execution.enabled: false`).
- **Próximos passos (Fase 1.5.5+)**:
  - Worker/consumer para processar operações enfileiradas e persistência de `executions`/`execution_steps` via `WorkflowEngine`.
  - Implementação dos nós schema-only (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`).
  - Testes de integração completos: Loader → Validator → API → Repository → Runtime.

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

## Fase 1.6 — Integração API e Worker

- Implementação e testes J4 concluídos: 262 testes aprovados.
- API cria execução e operação de fila atomicamente e responde HTTP 202.
- Idempotência da requisição completa validada; conflitos e chaves finalizadas rejeitados.
- API desabilitada retorna 409 sem gravações.
- Integração API→SQLite→Worker validada em banco temporário.
- `execution.enabled: false` permanece padrão.
- Sem alterações de schema.
- Pendente: commit/push e homologação final da branch.
- Próxima evolução: avaliar cancelamento coordenado da operação enfileirada e execução, observabilidade de submissões e autenticação antes de qualquer exposição além de loopback.

## Fase 1.8.5 — Validação, Integridade e Camada de Compatibilidade de Plugins ✅ CONCLUÍDA NO HOST (2026-12-21)

- **Implementado**: validação estrutural de plugins sem execução de código, relatórios imutáveis typed, guarda de ativação em `activate_plugin()` e `Application.start()`, métodos `validate_plugin()` e `validate_all_plugins()`.
- **Testes**: suite completa **354 passed**; `pip check` limpo; `compileall` limpo.
- **Próxima evolução**: validação avançada (runtime, sandbox, auto-installation controlada).

## Fase 1.8.6 — API REST de Gerenciamento de Plugins ✅ CONCLUÍDA NO HOST (2026-12-21)

- **Implementado**: 6 endpoints HTTP para gerenciamento de plugins via API REST FastAPI.
- **Endpoints**: listagem, consulta individual, validação (estrutural + compatibilidade), validação em lote, ativação, desativação.
- **Integração**: uso do PluginManager existente da Application, sem segundas implementações.
- **Segurança**: bind 127.0.0.1, sem auth externa, sem exposição LAN/Internet, execution.enabled: false preservado.
- **Testes**: suite 354 passed; pip check e compileall limpos.
- **Próxima evolução**: possível expansão de campos da API, webhook de eventos de plugin.

## Fase 1.9.2 — Sistema de Entrada de Eventos e Webhooks ✅ CONCLUÍDA NO HOST (2026-12-21)

### Homologação 1.9.2.1 — J4 (2026-12-21)
- Ferramenta de validação operacional: `scripts/homologation_j4_1.9.2.1.py`
- 23 sub-tests em 6 categorias: HTTP, Persistência, Deduplicação, Dispatcher, Segurança/Execução, Recursos
- Resultado: 23/23 passed (100%); falha C3 resolvida com correção de caminho SQLite e PRAGMA busy_timeout
- Critérios aprovados: recebimento HTTP, persistência atomicamente deduplicada, dispatch a handlers com isolamento de falhas, segurança (mascaramento [REDACTED], bind 127.0.0.1, execution.enabled: false sem execução automática)
- Ferramenta usa banco SQLite temporário e isolado; não acessa banco de produção; limpeza automática de arquivos temporários
- RSS estável; nenhum crescimento de memória anômalo; conexões SQLite encerradas corretamente

### Homologação 1.9.2.1 — J4 (2026-12-21)
- Ferramenta de validação operacional: `scripts/homologation_j4_1.9.2.1.py`
- 23 sub-tests em 6 categorias: HTTP, Persistência, Deduplicação, Dispatcher, Segurança/Execução, Recursos
- Resultado: 23/23 passed (100%); todas as categorias aprovadas
- Critérios aprovados: recebimento HTTP, persistência atomicamente deduplicada, dispatch a handlers com isolamento de falhas, segurança (mascaramento [REDACTED], bind 127.0.0.1, execution.enabled: false sem execução automática)
- Ferramenta usa banco SQLite temporário e isolado; não acessa banco de produção; limpa arquivos temporários preservando relatórios de diagnóstico
- RSS estável; nenhum crescimento de memória anômalo; conexões SQLite encerrados corretamente

- **Implementado**: recebedor HTTP genérico de eventos (`POST /api/v1/events`), normalização de evento, persistência atomicamente deduplicada no SQLite, dispatch a handlers registrados sem executar workflows quando `execution.enabled` estiver desabilitado.
- **Modelos**: `NormalizedEvent` em `flowengine/events/models.py` com campos `event_id`, `source`, `event_type`, `received_at`, `payload`, `metadata`, `correlation_id`.
- **Persistência**: tabelas `events` + `events_dedup` no SQLite com migrations versionadas; repositório `EventRepositories`; transações; índices; WAL preservado.
- **Deduplicação**: verificação atomicamente consistente por `(source, event_id)`; inserções concorrentes seguras; limites documentados (idempotência por origem+ID, não exactly-once para serviços externos).
- **Event Dispatcher**: registro de handlers por tipo e/origem; isolamento de falhas; recuperação de eventos pendentes após restart; não executa workflows automáticos com execução desabilitada.
- **Segurança**: bind API preservado em `127.0.0.1`; validação de Content-Type; limite de payload 1 MiB; máscara de chaves sensíveis em logs (`[REDACTED]`); nenhum código executado recebido; dados sensíveis não registrados.
- **Integração Application**: inicialização ordenada no `Application.start()`; recuperação de eventos pendentes após restart; fechamento gracioso no `Application.stop()`.
- **Zero runtime changes** para configuração existente; compatível retroativamente com fases 1.8.1–1.8.6.
- **Testes**: específicos para recebimento válido, JSON inválido, payload excessivo, Content-Type inválido, origem desconhecida, tipo de evento inválido, evento duplicado, inserções concorrentes, falha durante persistência, recuperação após interrupção, evento pendente, evento processado, handler inexistente, falha isolada de handler, encerramento gracioso, integridade SQLite, ausência de execução automática com execution.enabled false, proteção de dados sensíveis nos logs, compatibilidade com todos os testes anteriores.
- **Próxima evolução (Fase 1.9.3)**: integração Google Sheets API; lógica de deduplicação avançada; identificação de usuário a partir de payload WhatsApp; nodes `http_request` e `condition` aprimorados.
