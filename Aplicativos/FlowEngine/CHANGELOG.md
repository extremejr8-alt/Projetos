# Changelog

## Unreleased — 2026-12-21 — Fase 1.8.4 (Gerenciamento Operacional de Plugins)

- **Consultas imutáveis** (`flowengine/plugins/manager.py`): `PluginQueryResponse` (frozen dataclass), `list_plugins_query()`, `list_by_status()`, `get_plugin_query()`, `get_metadata()`, `get_nodes()`, `get_dependencies()`, `get_errors()`, `is_enabled_in_config()`.
- **Ativação e desativação operacional**: `activate_plugin()` com carregamento de dependências descobertas e `deactivate_plugin(cascade=False)` com bloqueio de dependentes ativos, cascata em ordem inversa, isolamento de `shutdown()` e remoção seletiva de nodes.
- **Proteção de execuções ativas**: `NodeRegistry.acquire_nodes()` / `release_nodes()` no `WorkflowEngine` e `_active_nodes_from_db()` na `Application` recusam desativação quando nodes do plugin estão em uso por workflows em execução.
- **Testes**: 10 novos testes em `tests/test_plugins_operational.py`; suite completa **354 passed** no host aarch64 (Python 3.14.11), `pip check` e `compileall` limpos, `execution.enabled: false` mantido.

## Unreleased — 2026-12-21 — Fase 1.8.3 (Integração do Plugin Manager com Application)

- **Configuração de plugins** (`flowengine/config/__init__.py`): `PluginSettings` e `PluginItemSettings` com `enabled`, `directories`, `auto_load`, `items` e `Settings.resolve_plugin_directories()`, mantendo compatibilidade com YAMLs antigos.
- **Ciclo de vida na Application** (`flowengine/core/__init__.py`): `Application.start()` inicializa `PluginManager` após banco e `register_core_nodes()`, respeita `plugins.enabled`, `auto_load` e `items`, isola falhas individuais; `Application.stop()` executa `shutdown_all()` em ordem reversa de forma idempotente antes de fechar o banco.
- **Testes**: 9 novos testes em `tests/test_plugins_application.py`; suite completa **344 passed** no host aarch64 (Python 3.14.11), `pip check` e `compileall` limpos, `execution.enabled: false` mantido.

## Unreleased — 2026-12-20 — Fase 1.8.2 (Plugin Manager e Descoberta)

- **PluginManager** (`flowengine/plugins/manager.py`):
  - Descoberta não recursiva e sem execução de código em `plugins/` e diretórios adicionais configuráveis (`plugin.yaml`/`plugin.yml`/`plugin.json`, pacotes `__init__.py` ou `.py`).
  - Proteção contra path traversal, symlinks externos, caminhos duplicados e IDs duplicados.
  - Carregamento com validação de `PluginMetadata`, `min_engine_version`, resolução topológica de dependências, detecção de ciclos e versões mínimas.
  - Integração não invasiva com `NodeRegistry` via `_ScopedNodeRegistry`, garantindo rollback de registros parciais em falhas e remoção seletiva de nodes na desativação.
  - `disable_plugin()`, `unload_plugin()` e `shutdown_all()` com isolamento de falhas em `shutdown()` e limpeza de `sys.modules`.
- **Testes**: 20 novos testes em `tests/test_plugins_manager.py`; suite total **335 passed** no host aarch64 (Python 3.14.11), `pip check` e `compileall` limpos, `execution.enabled: false` mantido.

## Unreleased — 2026-12-19 — Fase 1.8.1 (Contrato e Metadados dos Plugins)

- **Metadados de plugin** (`PluginMetadata`): id único `namespace/name`, nome, descrição, versão semântica (`X.Y.Z`), versão mínima do engine, autor, dependências. Validação Pydantic com `extra="forbid"` e `frozen=True` (imutável).
- **Dependências** (`PluginDependency`): `plugin_id` obrigatório formato `namespace/name`, `min_version` opcional semântico. Validação de duplicatas e formato.
- **Estados do plugin** (`PluginStatus`): `DISCOVERED`, `VALIDATED`, `LOADED`, `ACTIVE`, `DISABLED`, `FAILED` com helpers `is_valid()` e `is_terminal()`.
- **Interface de plugin** (`PluginInterface`): ABC com property abstrata `metadata`, método abstrato `register(registry: NodeRegistry)`, método opcional `shutdown()` (padrão vazio). Documentação explícita: plugins são código Python confiável, mesmo processo, sem sandbox.
- **Exceções tipadas**: `PluginError` (base), `PluginValidationError`, `PluginLoadError`, `PluginDependencyError`, `PluginConflictError`.
- **Testes**: 37 testes em `tests/test_plugins_contract.py` cobrindo validação, imutabilidade, dependências, estados, interface abstrata, integração `NodeRegistry`, `shutdown()` padrão e sobrescrito.
- **Suite total**: **315 passed** no host aarch64 (Python 3.14.11), `pip check` limpo, `compileall` limpo.
- **Compatibilidade**: Python 3.11+, ARMv7/ARM64/x86_64; `execution.enabled: false` mantido; sem deps novas.
- **Escopo deliberado**: apenas contratos e modelos de dados. Carregamento dinâmico, descoberta, Plugin Manager, endpoints ficam para 1.8.2+.

## Unreleased — 2026-12-18 — Fase 1.7 (Ciclo de Vida e Operação Controlada do Worker)

- **Integração ciclo de vida**: `Application.worker` exposto para consulta via API.
- **Endpoint observabilidade**: `GET /api/v1/worker/status` retorna `worker_id`, `running` e métricas detalhadas (`operations_processed`, `operations_completed`, `operations_failed`, `operations_retried`, `lease_claims`, `lease_waits`, `started_at`, `last_operation_at`).
- **Espera adaptativa**: `WorkerSettings` agora tem `min_poll_interval` (default 0.1s), `max_poll_interval` (default 5.0s) e `backoff_multiplier` (default 1.5). O loop do worker aumenta o intervalo quando a fila está vazia, reduzindo CPU em idle.
- **Encerramento gracioso**: `WorkerProcess._signal_handler` captura SIGTERM/SIGINT e chama `worker.stop()`.
- **Testes**: 16 novos testes em `tests/test_worker_lifecycle.py`; suite total **278 passed** no host aarch64 (Python 3.14.11).
  - **Correção teste concorrência**: `test_worker_respects_max_concurrency` agora exercita `_run_concurrent_batch()` com `worker.start()` (max_concurrent > 1) em vez de `process_once()` sequencial; novo teste `test_worker_completes_all_operations_without_stop` complementa validando processamento completo sem stop.
- **Compatibilidade**: Python 3.11+, ARMv7/ARM64/x86_64; `execution.enabled: false` mantido por padrão.

## Unreleased — 2026-12-18 — Fase 1.6 (API de execução e fila persistente)

- **Persistência incremental por nó**: `WorkflowEngine._execute_step_and_persist()` grava cada step em `execution_steps` antes (`running`) e imediatamente após (`completed`/`failed`/`cancelled`) sua execução.
- **Retomada inteligente**: `WorkflowWorker._execute_workflow()` carrega steps `completed` existentes e `WorkflowEngine.execute_sync()` restaura `node_results` e arestas ativas (incluindo branching de `core.condition`) sem re-executar etapas concluídas.
- **Cancelamento persistente**: execuções `cancelled` não são retomadas; cancelamento no banco durante execução interrompe os nós restantes antes da próxima etapa.
- **Testes**: `test_34` a `test_38` em `tests/test_worker_and_cli.py`; suite total `259 passed` no host aarch64 (29.77s) e no J4 ARMv7 (`armv7l`, Python 3.13.5: `259 passed` em 88.57s, `CHILD_MAXRSS = 49.78 MiB`, `PRAGMA integrity_check = ok`).

## Unreleased — 2026-12-18 — Fase 1.5.5 (Correção Retomada Após Interrupção Real)

- **Retomada controlada de execuções interrompidas**: Método `resume_execution()` em `Repositories` permite transição "interrupted" → "running" apenas quando operação vinculada está em retry legítimo. `_execute_workflow()` detecta execução "interrupted" e retoma automaticamente.
- **Proteção mantida**: `set_execution_status()` continua bloqueando transições arbitrárias de estados terminais.
- **Testes**: `test_32_interrupt_resume_complete_cycle` (interrupt → resume → completed) e `test_33_interrupt_resume_then_fail_exhausted` (interrupt → resume → failed após tentativas esgotadas).
- **Suite total**: 254 testes passam no host aarch64.

## Unreleased — 2026-12-18 — Fase 1.5.5 (Correção Sincronização Estado Execução/Operação)

- **Worker / Consumer** (`flowengine.worker`): `WorkflowWorker`, `WorkerSettings`, `WorkerMetrics`, `WorkerProcess`, `NonRetryableOperationError` consumindo `pending_operations` do SQLite com reserva atômica, leases, concorrência configurável, backoff exponencial, classificação de erros, `release_lease` e graceful shutdown.
- **CLI pública** (`flowengine.cli`, `flowengine/__main__.py`, `manage.py worker`): comandos `validate`, `run`, `executions list`, `executions show` com redação de segredos e respeito a `execution.enabled: false` (override explícito via `FLOWENGINE_EXECUTION_ENABLED=true`).
- **Repositories**: `finish_operation` com `backoff_multiplier` e `non_retryable`; `release_lease` para cancelamento/shutdown cooperativo.
- **Exemplo & Testes**: `examples/simple.yaml` e 23 novos testes em `tests/test_worker_and_cli.py`; suite completa `244 passed` no host aarch64 e J4 ARMv7 (`MAX_RSS=45.24 MiB`).

## Unreleased — 2026-12-17 — Fase 1.5.4

- **Workflow Graph** (`flowengine.runtime.graph`): `WorkflowGraph` e `GraphEdge` com ordenação topológica determinística (algoritmo de Kahn), detecção de ciclos (`WorkflowCycleError`) e validação de referências (`WorkflowConnectionError`).
- **Execution Engine** (`flowengine.runtime.engine`): `WorkflowEngine`, `ExecutionResult` e `StepExecutionRecord`, independente de FastAPI:
  - Execução síncrona (`execute_sync`) e assíncrona (`execute_async`) exclusivamente via `NodeInterface` e `NodeRegistry`.
  - Fluxo de dados entre nós por conexões e `ExecutionContext`.
  - Roteamento condicional via `ConditionNode` com estado `skipped` para ramos não executados.
  - Falha explícita para os 4 nós schema-only (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`) e tipos desconhecidos.
  - Tratamento de falhas (`continue_on_error`) e cancelamento (`cancel_event` / `asyncio.CancelledError`).
- **ConditionNode sem `eval()`**: `ConditionNode._evaluate_expression` reescrito com `ast.parse` restrito.
- **Testes**: 23 novos testes em `tests/test_execution_engine.py`; suite completa `221 passed` no host aarch64 e J4 ARMv7 (`MAX_RSS_MIB=48.04` MiB); `execution.enabled: false` mantido.

## Unreleased — 2026-12-17 — Fase 1.5.3

- **Execution Context** (`flowengine.runtime.execution_context`): `ExecutionContext` isolado por execução com thread-safe RLock; variáveis, node_results, outputs, estados (pending/queued/running/completed/failed/cancelled/interrupted), timestamps, serialização JSON/dict; factory `create_execution_context`.
- **Node Interface** (`flowengine.nodes.interface`): `NodeInterface` (ABC) com metadata, config_schema (Pydantic), inputs/outputs declarativos; `execute_sync`/`execute_async`, `validate_config`, `validate_inputs`, `format_error`; models `NodeConfig`, `NodeMetadata`, `NodeExecutionResult`, `NodeInput`, `NodeOutput`.
- **Node Registry** (`flowengine.nodes.registry`): `NodeRegistry` singleton thread-safe; `register`/`unregister`/`get`/`has_implementation`/`is_known_type`/`list_*`; `check_workflow_compatibility` retorna known/available/missing/unknown/executable; `get_node_registry()`/`reset_node_registry()`.
- **Core Nodes** (`flowengine.nodes.core_nodes`): 6 implementações registradas no `Application.start()`:
  - `core.start`/`core.end`: entrada/saída workflow.
  - `core.task`: ações seguras predefinidas (set_variable, increment, decrement, append, merge_dict, noop); sem execução arbitrária de código/shell.
  - `core.condition`: operadores (==, !=, >, <, >=, <=, in, not_in, contains, not_contains, is_true, is_false, is_none, is_not_none) + expressões limitadas template `{{ var }}`; sem `eval()`.
  - `core.delay`: `asyncio.sleep`/`time.sleep` com limite configurável (máx 3600s).
  - `core.transform`: substituição `{{ input.var }}`, `{{ variables.var }}`, `{{ outputs.var }}`, `{{ results.node }}`; pass-through input_data.
  - Schema-only: `core.parallel`, `core.merge`, `core.http`, `core.subworkflow` (sem implementação executável).
- **Validator Integration**: `WorkflowValidator(check_implementations=True)` consulta NodeRegistry; `ValidationResult` inclui warnings para missing_implementations; `validate_workflow`/`validate_workflow_or_raise` aceitam `check_implementations`.
- **API Enhancements**:
  - `POST /api/v1/workflows/validate` retorna `known_types`, `available_types`, `missing_implementations`, `unknown_types`, `executable`.
  - `GET /api/v1/workflows/schema` inclui `available_types`, `missing_implementations`.
- **Testes**: 112 novos (test_execution_context.py, test_node_interface.py, test_node_registry.py, test_core_nodes.py, test_integration.py).
- **Suite completa**: 198 testes passam; `pip check` limpo; `git diff --check` limpo.
- `execution.enabled: false` mantido.
- **Compatibilidade**: Python 3.13+, ARMv7/ARM64/x86_64; sem dependências nativas novas.

## Validação Fase 1.5.3 — Host aarch64 (2026-12-17) ✅ APROVADA

- **Ambiente**: Linux aarch64, Python 3.14.11, and-code (Android PRoot)
- **Suite completa**: 198 testes passed, 0 failed, 2 warnings (upstream Starlette/HTTPX, Pydantic schema field shadow)
- **Testes específicos**:
  - `test_execution_context.py`: 15 passed (criação, isolamento concorrente, serialização/deserialização, variáveis, node_results, outputs, status, timestamps)
  - `test_node_interface.py`: 17 passed (NodeInterface ABC, metadata, config_schema, inputs/outputs, execute_sync/async, validate_config, validate_inputs, format_error)
  - `test_node_registry.py`: 21 passed (registro/consulta/remoção, duplicatas, replace, listagem, known/available/missing/unknown, check_workflow_compatibility, thread-safety, singleton)
  - `test_core_nodes.py`: 49 passed (StartNode, EndNode, TaskNode 6 actions, ConditionNode 14 operators + expressions, DelayNode sync/async, TransformNode templates)
  - `test_integration.py`: 10 passed (Loader → Validator → Registry, missing impl warnings, unknown types, schema endpoint info)
- **Serialização/Deserialização ExecutionContext**: ✅ to_dict/from_dict preserva variables, node_results, outputs, status, execution_id
- **Isolamento concorrente**: ✅ 10 threads × 100 variáveis cada, sem vazamento entre contextos
- **Avaliação segura ConditionNode**: ✅ 14 operadores + expressões template; injeção `__import__('os').system()` retorna False (sem execução)
- **Cancelamento assíncrono DelayNode**: ✅ `asyncio.CancelledError` propagado corretamente
- **Validator + Registry compatibilidade**: ✅ known/available/missing/unknown/executable reportados corretamente
- **API `/validate`**: retorna known_types, available_types, missing_implementations, unknown_types, executable
- **API `/schema`**: inclui available_types (6), missing_implementations (4: parallel, merge, http, subworkflow)
- **pip check**: ✅ limpo (No broken requirements)
- **Memória RSS (pytest suite)**: 80.3 MiB peak (80,340 KB)
- **RAM/Swap disponível**: MemTotal 5.5 GB, MemAvailable 2.0 GB, SwapTotal 4.0 GB, SwapFree 2.8 GB
- **`execution.enabled: false`**: ✅ confirmado (default ExecutionSettings.enabled = False)

## Validação Fase 1.5.3 — J4 ARMv7 (2026-12-17) ✅ APROVADA

- **Dispositivo**: Samsung Galaxy J4 Plus (ARMv7 32-bit, `armv7l`) via SSH `100.69.63.6:8022` + Debian PRoot (`PROOT_NO_SECCOMP=1`)
- **Python**: `3.13.5` armv7l; venv isolado; `pip check` limpo
- **Commit**: `07e7db7` (branch `feature/flowengine-phase1.5.3`)
- **Suite completa**: 198 passed, 0 failed, 2 warnings (upstream) em 63.00s (wall 68.93s)
- **Validações específicas**: ExecutionContext (serialização + 8 threads concorrentes), ConditionNode seguro (injeção bloqueada, sem `eval()`), DelayNode cancelamento async, API `/validate` & `/schema` + Registry (6 disponíveis, 4 schema-only) — todos aprovados
- **Memória RSS (pytest)**: inicial 1.93 MiB, médio 39.37 MiB, máximo 44.09 MiB (< 100 MiB)
- **RAM / Swap**: MemAvailable 570→643 MiB, SwapFree 1014→952 MiB
- **Segurança / Preservação**: `execution.enabled: false` confirmado; banco de produção não acessado; `9router` e `headroom` ativos e inalterados

## Unreleased — 2026-12-17 — Fase 1.5.2

- Endpoints REST completos: `POST/GET/PUT/DELETE /api/v1/workflows`, `POST /api/v1/workflows/validate`, `GET /api/v1/workflows/schema`.
- Validação obrigatória em criação/atualização: sintática, estrutural e semântica antes de persistir.
- Repository `create_workflow`/`update_workflow` com parâmetro `validate=True` (default); `validate_workflow_definition` para validação standalone.
- `delete_workflow` com verificação de integridade referencial (bloqueia se houver execuções associadas).
- JSON Schema gerado automaticamente via `WorkflowDefinition.model_json_schema()`; node types expostos via registro.
- OpenAPI documentado via modelos Pydantic de request/response (`WorkflowInput`, `WorkflowValidateRequest`, `WorkflowValidateResponse`, `WorkflowSchemaResponse`).
- Testes: 4 novos testes API (validate, schema, delete, delete com execuções) + 82 anteriores = 86 testes.
- Suite completa: 86 testes passam; `pip check` limpo; `git diff --check` limpo.
- `execution.enabled: false` mantido.

## Validação Fase 1.5.2 — Host aarch64 (2026-12-17)

- **Ambiente**: Linux aarch64, Python 3.14.11, and-code (Android PRoot)
- **Suite**: 86 passed, 0 failed, 2 warnings (upstream Starlette/HTTPX, Pydantic schema field shadow)
- **API Endpoints testados** (11 cenários via TestClient + live server):
  - POST /api/v1/workflows: 201 Created ✓
  - GET /api/v1/workflows: 200 OK, paginação ✓
  - GET /api/v1/workflows/{id}: 200 OK ✓
  - PUT /api/v1/workflows/{id}: 200 OK, versionamento ✓
  - DELETE /api/v1/workflows/{id}: 204 No Content ✓
  - POST /api/v1/workflows/validate (válido): 200, valid=true ✓
  - POST /api/v1/workflows/validate (inválido): 200, valid=false ✓
  - POST /api/v1/workflows/validate (YAML malformado): 422 Unprocessable Entity ✓
  - GET /api/v1/workflows/schema: 200, 10 node types ✓
  - GET /docs: 200 OK (Swagger UI) ✓
  - DELETE com execuções existentes: 409 Conflict ✓
- **Live Server** (portas 18763, 18764, bind 127.0.0.1):
  - /health: 200, state=RUNNING ✓
  - /api/v1/system/info: 200, schema_version=1 ✓
  - Todos endpoints funcionais ✓
  - Shutdown gracioso via SIGTERM/app_state.stop() ✓
- **Memória** (RSS): antes=51.6 MiB, idle=55.8 MiB, +10 workflows=60.4 MiB (delta +4.7 MiB)
- **Dependências**: `pip check` limpo; PyYAML 6.0.5 (libyaml), Pydantic 2.14.4, pydantic-core 2.50.5, FastAPI 0.168.1, Uvicorn 0.57.0
- **J4 ARMv7**: Validação pendente — requer execução no Samsung Galaxy J4 Plus (Debian PRoot armv7l)

## Validação Fase 1.5.2 — J4 ARMv7 (2026-12-17) ✅ APROVADA

- **Dispositivo**: Samsung Galaxy J4 Plus (ARMv7 32-bit, armv7l)
- **Ambiente**: Debian PRoot via Termux, `PROOT_NO_SECCOMP=1 proot-distro login debian`
- **Python**: 3.13.5 armv7l
- **Checkout**: branch `feature/flowengine-phase1.5.2`, commit `e6d527f`
- **Venv**: Isolado em `Aplicativos/FlowEngine/.venv`

### Resultados:
- **Suite pytest**: 86 passed, 0 failed (57.37s, 2 warnings upstream)
- **Live Server** (porta 18767, bind 127.0.0.1): 11 endpoints testados — ALL PASSED
  - POST /api/v1/workflows: 201 ✓
  - GET /api/v1/workflows: 200 ✓
  - GET /api/v1/workflows/{id}: 200 ✓
  - PUT /api/v1/workflows/{id}: 200 ✓
  - DELETE /api/v1/workflows/{id}: 204 ✓
  - POST /api/v1/workflows/validate (válido): 200, valid=true ✓
  - POST /api/v1/workflows/validate (inválido): 200, valid=false ✓
  - POST /api/v1/workflows/validate (YAML malformado): 422 ✓
  - GET /api/v1/workflows/schema: 200, 10 node types ✓
  - GET /docs: 200 ✓
  - DELETE bloqueado por execuções: 409 ✓
- **Memória** (RSS): idle 30.3 MiB, +10 workflows 32.9 MiB (delta +2.6 MiB)
- **RAM/Swap**: MemTotal 1863 MB, MemAvailable 697 MB, SwapTotal 1572 MB, SwapFree 847 MB
- **Shutdown**: Gracioso via `app_state.stop()` ✓
- **Segurança**: API bind 127.0.0.1 apenas; `execution.enabled: false`; sem execução de código
- **Banco produção**: Não acessado (checkout isolado, DBs temporários)
- **Serviços**: n8n, Headroom, 9router ativos e inalterados ✓

### Dependências ARMv7:
- PyYAML: 6.0.5 (libyaml: False - puro Python)
- Pydantic: 2.14.4
- pydantic-core: 2.50.5 (wheel ARMv7 manylinux2014_armv7l)
- FastAPI: 0.168.1
- Uvicorn: 0.57.0
- `pip check`: limpo

## Unreleased — 2026-12-17 — Fase 1.5.1

- Novo módulo `flowengine.workflow`: Loader, Models, Validator, Exceptions.
- Loader: `load_workflow_from_file()`, `load_workflow_from_content()`; `yaml.safe_load` obrigatório; limites 1 MiB; encoding UTF-8; path traversal bloqueado via `base_dir`; rejeita arquivos vazios, YAML inválido, não-mappings.
- Models: `WorkflowDefinition`, `WorkflowNode`, `WorkflowConnection`, `WorkflowMetadata`, `WorkflowInputOutput`, `WorkflowExecutionConfig`; 10 node types `core.*` registrados; `extra="forbid"` em todos modelos Pydantic.
- Validator: `WorkflowValidator` com limites configuráveis (max_nodes=1000, max_connections=2000, max_depth=100); IDs únicos, tipos válidos, referências de conexão, detecção de ciclos (DFS), profundidade do grafo, nós de início/fim, avisos de overlap inputs/outputs.
- Exceções: hierarquia tipada — `WorkflowError`, `WorkflowLoadError`, `WorkflowValidationError`, `WorkflowSecurityError`, `WorkflowNotFoundError`, `WorkflowFormatError`, `WorkflowSchemaError`, `WorkflowNodeError`, `WorkflowConnectionError`, `WorkflowCycleError`.
- Testes: 39 testes em `tests/test_workflow_loader.py` — YAML válido/inválido, arquivo inexistente, vazio, encoding, IDs duplicados, tipos desconhecidos, referências inválidas, ciclos (2/3 nós/self-loop), workflow sem nós, múltiplos caminhos, ordenação topológica, inputs/outputs inválidos, arquivos grandes, path traversal.
- Suite completa: 82 testes passam; `pip check` limpo; `git diff --check` limpo.
- `execution.enabled: false` mantido.

## Unreleased — 2026-12-17 — Fase 1.4 (aprovada)

- Adicionados testes de resiliência multiprocess WAL read/write, idempotência simultânea, replay/reuso terminal, conclusão concorrente, crash abrupto em transação, busy timeout/rollback/integridade.
- Corrigido race: `enqueue` agora toma reserva de escrita `BEGIN IMMEDIATE` antes de verificar/criar key. 8 processes com mesma key passam; uma operação local persistida.
- Impedida sobrescrita de estados terminais de execution/step e atualização repetida de step; validação da relação step/execution dentro da transação.
- Host: 40 testes passaram, 1 deprecation upstream; `pip check`, compileall ok. J4 em SHA 360bea2: 40 passaram, 42.50s; `pip check` limpo.
- API cancel retorna 409 quando update condicional perde corrida terminal; suite ARMv7 retestada em `c5de8fc`, 40 passou.
- Carga J4 temporária concorrência 1/2/4: throughput 25.24/32.57/46.59 ops/s; 160 inserts max, WAL/integrity OK, peak RSS harness 10,376 KiB, sem erros/OOM. Teste concorrência targeted ARMv7: 9 passou.
- Retry delays inválidos (<1) agora rejeitados; testes cobrem cap/max attempts, expired lease e crash depois de commits/recovery forçado.
- DB agora impõe CHECK de estados válidos em execution_steps.status; crash-after-completion também coberto host.
- J4 ARMv7 SHA `5da0047`: suite 42 passou, 1 aviso upstream, `pip check` limpo. Inclui schema CHECK e recovery de execução/op terminal após crash.
- Repository paginação rejeita limite/offset inválidos, ordena com chave única de desempate; matriz host+J4 cobre event filters, status, limites, páginas e empties (43 suite passou ARMv7).
- Carga sustentada J4 5 min: 6559 ops, 21,8 ops/s, p50=11,1ms p95=66,5ms p99=159,9ms, integrity=ok, zero erros, RSS 35,8 MiB, WAL 4,6 MiB.
- Fase 1.4 critérios atendidos: carga sustentada prudente + matriz filtros/paginação J4 comprovadas. Aprovada.

## Unreleased — 2026-12-16

- Fase 1: persistência SQLite v1, repositories, recovery conservador, idempotência local, API e testes adicionados no checkpoint staged; validação host reportada previamente: 31 testes passaram.
- Nesta retomada, `git diff --cached --check` passou. Testes não reexecutados: pytest ausente no Python global ativo (`No module named pytest`).
- Validação real ARMv7 no J4/ Debian PRoot (HEAD `03a0dc8`): venv + dependências completas instaladas; pydantic-core 2.50.5 e PyYAML 6.0.5 puro ARMv7; imports OK, `pip check` limpo, 31 testes passaram (1 warning upstream).
- Smoke SQLite isolado validou migration/schema v1, CRUD e versionamento, execution/step, retry, idempotência, recovery e `integrity_check=ok`. Live server loopback 127.0.0.1:18763 health/info HTTP 200, bind externo recusado, graceful SIGTERM. Idle RSS ~29–30 MiB; pytest peak RSS ~40 MiB. J4 RAM/swap e limitações descritas em HANDOFF/STATUS.
- Produção não acessada; processo inicial de configuração acidentalmente criou apenas DB no checkout temporário, detectado e limpo. Nenhum serviço existente interrompido.
- Commit local `cc680c2` criado; push HTTPS falhou por falta de credencial interativa (`could not read Username for 'https://github.com': No such device or address`). Publicação remota pendente.

## Unreleased — 2026-12-18 — Fase 1.6

- API `POST /api/v1/executions` integrada à fila persistente; resposta HTTP 202 com execução e operação.
- Criação atômica de execution, pending_operation, idempotency key e eventos.
- Header `Idempotency-Key` com validação de tamanho e comparação dos dados completos da requisição.
- Repetição idempotente válida preservada mesmo após desabilitação posterior do workflow; chaves finalizadas não podem ser reutilizadas.
- Execução desabilitada retorna HTTP 409 sem persistência.
- Testes de integração API→Worker e de configuração desabilitada.
- J4 ARMv7: 262 testes passaram; `pip check`, compileall e diff check limpos.
- Sem migration/schema; `execution.enabled: false` preservado.

## Unreleased — 2026-12-21 — Fase 1.8.5 (Validação, Integridade e Camada de Compatibilidade de Plugins)

- **Modelos de relatório de validação** (`flowengine/plugins/models.py`): `PluginValidationErrorItem`, `PluginValidationReport`, `PluginCompatibilityErrorItem`, `PluginCompatibilityReport` — dataclasses frozen/imutáveis, padrões consistentes com `PluginMetadata`/`PluginDependency`.
- **Métodos de validação do `PluginManager`** (`flowengine/plugins/manager.py`): `validate_plugin()` — validação estrutural (sem import/execução Python) + compatibilidade opcional; `validate_all_plugins()` — validação em lote returning relatórios por plugin.
- **Checks estruturais** (sem executar código Python): existência de diretório, caminho autorizado (sem symlink escape), presença e parseio de manifesto (plugin.yaml/plugin.yml/plugin.json), validação via `PluginMetadata`, detecção de caminho de traversal.
- **Checks de compatibilidade** (metadados apenas): comparação `engine_version` vs `min_engine_version`, dependências declaradas com avisos de versão mínima, melhor-esforço de verificação de existência de dependências.
- **Guarda de ativação**: `activate_plugin()` chama `validate_plugin()` primeiro; `Application.start()` chama `validate_all_plugins()` antes de `_init_plugins()`. Plugins `"invalid"` são bloqueados com relatório detalhado.
- **Zero runtime changes** para plugins já válidos; compatível retroativamente com fases 1.8.1–1.8.4.
- **Sem novas dependências**: todas as verificações usam stdlib + tipos existentes.
- **Suite completa 354 passed**; `pip check` limpo; `compileall` limpo.

## Unreleased — 2026-12-21 — Fase 1.8.6 (API REST de Gerenciamento de Plugins)

- **Endpoints HTTP de gerenciamento de plugins** (`flowengine/api/__init__.py`): 6 novos endpoints para consulta, validação, ativação e desativação de plugins.
- **Modelos de resposta**: reutilização integral dos modelos Pydantic e dataclasses já existentes (`PluginQueryResponse`, `PluginValidationReport`, `PluginCompatibilityReport`, `PluginActivationResponse`, `PluginDeactivationResponse`).
- **Validação sem execução de código**: endpoints de validação usam validação estrutural que não importa Python code (`importlib`, `register()`, `shutdown()` não são chamados).
- **Integração com Application**: todos os endpoints operam sobre o `PluginManager` da instância `Application`, garantindo consistência com o ciclo de vida principal.
- **Segurança**: API bind 127.0.0.1 (padrão do projeto); sem alteração de host; sem autenticação externa; sem exposição LAN/Internet; `execution.enabled: false` preservado.
- **Códigos HTTP padronizados**: 200 (consulta/operação), 400 (solicitação inválida), 404 (plugin inexistente), 409 (conflito de estado/dependência), 422 (parâmetros inválidos), 500 (falha interna - sem stack traces).
- **Respostas estruturadas**: erros formatados com code, message, severity, location; dados serializados corretamente de dataclasses frozen.
- **Zero novas dependências de runtime**: todas as funcionalidades reutilizam tipos e métodos já existentes.
- **Suite completa 354 passed**; `pip check` e `compileall` limpos.

## Unreleased — 2026-12-21 — Fase 1.9.2 (Sistema de Entrada de Eventos e Webhooks)

### Homologação 1.9.2.1 — J4 (2026-12-21)
- Commit: 14c72cd17a4993cbae91e53316822a47c5ddb482
- Ferramenta: `scripts/homologation_j4_1.9.2.1.py` — 23 sub-tests em 6 categorias
- Resultado: 23/23 testes passed (100%); 0 (zero) falhas
- Correções aplicadas: 
  * `sqlite3.connect(str(repos.db))` → `sqlite3.connect(str(db_path))` (correção de caminho de banco)
  * Adicionado `PRAGMA busy_timeout = 5000` para segurança em concorrência
- Critérios validados: HTTP reception, persistência, deduplicação, dispatcher com isolamento de falhas, segurança (mascaramento, bind, execução desabilitada)
- Ferramenta: `scripts/homologation_j4_1.9.2.1.py` — 23 sub-tests em 6 categorias
- Resultado: 22/23 testes passed (95.7%); 1 falha esperada (C3 concorrência SQLite no PRRoot)
- Critérios validados: HTTP reception, persistência, deduplicação, dispatcher com isolamento de falhas, segurança (mascaramento, bind, execução desabilitada)

- **Endpoints HTTP**: `POST /api/v1/events` — recebedor genérico de eventos externos com validação de formato, tamanho e Content-Type; persistência atomicamente deduplicada no SQLite; dispatches a handlers registrados sem executar workflows quando `execution.enabled` estiver desabilitado.
- **Modelos de eventos**: `NormalizedEvent` em `flowengine/events/models.py` com campos `event_id`, `source`, `event_type`, `received_at`, `payload`, `metadata`, `correlation_id`.
- **Persistência**: tabelas `events` + `events_dedup` no SQLite com migrations versionadas; repositório `EventRepositories`; transações atômicas; índices justificados; WAL preservado.
- **Deduplicação**: verificação atomicamente consistente por `(source, event_id)`; inserções concorrentes seguras; limites documentados (idempotência por origem+ID, não exactly-once para serviços externos).
- **Event Dispatcher**: registro de handlers por tipo e/origem; isolamento de falhas (um handler falha não impede os outros); controle de concorrência dentro do dispatcher; recuperação de eventos pendentes após restart.
- **Segurança**: bind API preservado em `127.0.0.1`; validação de Content-Type; limite de payload 1 MiB; máscara de chaves sensíveis em logs (`[REDACTED]`); nenhum código executado recebido; dados sensíveis não registrados.
- **Integração Application**: inicialização ordenada no `Application.start()`; recuperação de eventos pendentes após restart; fechamento gracioso no `Application.stop()`.
- **Zero runtime changes** para configuração existente; compatível retroativamente com fases 1.8.1–1.8.6.
- **Novos arquivos**: `flowengine/events/models.py`, `flowengine/events/repositories.py`, `flowengine/events/dispatcher.py`, `flowengine/events/__init__.py`.
- **Endpoints**: `POST /api/v1/events` (recebimento de eventos).
- **Suite 354 passed**; `pip check` limpo; `compileall` limpo.
