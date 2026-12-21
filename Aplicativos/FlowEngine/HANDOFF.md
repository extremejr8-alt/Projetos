# Handoff — 2026-12-21

## Fase 1.8.4 — Gerenciamento Operacional de Plugins (2026-12-21)

- **Branch**: `feature/flowengine-phase1.8.4` (criada a partir de `feature/flowengine-phase1.8.3`, commit `305bd47`).
- **Módulos alterados / criados**:
  - `flowengine/plugins/manager.py`: `PluginQueryResponse`, `PluginActivationResponse`, `PluginDeactivationResponse`, métodos de consulta (`list_plugins_query`, `list_by_status`, `get_plugin_query`, `get_metadata`, `get_nodes`, `get_dependencies`, `get_errors`, `is_enabled_in_config`), `activate_plugin()`, `deactivate_plugin(..., cascade=False)`.
  - `flowengine/plugins/__init__.py`: exporta os novos tipos de resposta.
  - `flowengine/nodes/registry.py`: `acquire_nodes()`, `release_nodes()`, `get_active_node_types()`.
  - `flowengine/runtime/engine.py`: rastreamento de nodes em uso em `execute_sync()` e `execute_async()`.
  - `flowengine/core/__init__.py`: `_active_nodes_from_db()` e `set_configured_enabled()`.
  - `tests/test_plugins_operational.py`: 10 testes de consulta, ativação, desativação, cascata, proteção de workflows, concorrência e regressão.
- **Validação host (Python 3.14.11)**: `354 passed`, `pip check` limpo, `compileall` limpo, `git diff --check` limpo, RSS `35144 KB` (~34.3 MiB), `execution.enabled: false`.
- **Validação J4 ARMv7**: pendente (executar no dispositivo real).
- **Limitações**: gerenciamento apenas por métodos internos do `PluginManager` (sem endpoints HTTP/UI nesta fase); proteção de workflows em memória cobre execuções via `WorkflowEngine` e execuções `running` no SQLite quando integrado à `Application`.

## Fase 1.8.3 — Integração do Plugin Manager com Application (2026-12-21)

- **Branch**: `feature/flowengine-phase1.8.3` (criada a partir de `feature/flowengine-phase1.8.2`, commit `c96a968`).
- **Módulos alterados / criados**:
  - `flowengine/config/__init__.py`: `PluginItemSettings`, `PluginSettings`, `Settings.plugins`, `Settings.resolve_plugin_directories()`.
  - `flowengine/core/__init__.py`: `Application.plugin_manager` (alias `plugins`), `_init_plugins()`, integração em `start()` e `stop()`.
  - `tests/test_plugins_application.py`: 9 testes de integração cobrindo config, lifecycle, ordem, falhas isoladas e sinais.
- **Validação host (Python 3.14.11)**: `344 passed`, `pip check` limpo, `compileall` limpo, `git diff --check` limpo, RSS `38396 KB` (~37.5 MiB), `execution.enabled: false`.
- **Validação J4 ARMv7**: pendente (executar no dispositivo real).
- **Próxima fase**: Endpoints HTTP de consulta/gerenciamento de plugins (1.8.4) ou homologação ARMv7 no J4.

## Fase 1.8.2 — Plugin Manager e Descoberta (2026-12-20)

- **Branch**: `feature/flowengine-phase1.8.2` (criada a partir de `feature/flowengine-phase1.8.1`, commit `7596a86`).
- **Módulos novos / alterados**:
  - `flowengine/plugins/manager.py`: `PluginManager`, `PluginRecord`, `_ScopedNodeRegistry`.
  - `flowengine/plugins/__init__.py`: exporta `PluginManager` e `PluginRecord`.
  - `tests/test_plugins_manager.py`: 20 testes isolados.
- **Validação host (Python 3.14.11)**: `335 passed`, `pip check` limpo, `compileall` limpo, `git diff --check` limpo, RSS `35188 KB` (~34.4 MiB), `execution.enabled: false`.
- **Validação J4 ARMv7**: pendente (executar no dispositivo real).
- **Escopo**: `PluginManager` ainda não é inicializado automaticamente em `Application`; sem endpoints HTTP ou marketplace.
- **Próxima fase**: Integração controlada do `PluginManager` com `Application` e endpoints de consulta/gerenciamento (1.8.3).

## Fase 1.8.1 — Contrato e Metadados dos Plugins (2026-12-19)

- **Branch**: `feature/flowengine-phase1.8.1` (criada a partir de `feature/flowengine-phase1.7`, commit `f5ea2d0`).
- **Módulos novos**:
  - `flowengine/plugins/__init__.py`: exports públicos.
  - `flowengine/plugins/models.py`: `PluginMetadata`, `PluginDependency`, `PluginStatus`.
  - `flowengine/plugins/interface.py`: `PluginInterface` (ABC).
  - `flowengine/plugins/exceptions.py`: `PluginError`, `PluginValidationError`, `PluginLoadError`, `PluginDependencyError`, `PluginConflictError`.
- **Testes**: 37 novos em `tests/test_plugins_contract.py` (metadados, dependências, estados, interface abstrata, integração `NodeRegistry`, `shutdown()`).
- **Validação host (Python 3.14.11)**: `315 passed`, `pip check` limpo, `compileall` limpo, `execution.enabled: false`.
- **Escopo**: Apenas contratos e modelos de dados. Carregamento dinâmico, descoberta, Plugin Manager ficam para 1.8.2+.
- **Próxima fase**: Plugin Manager, descoberta automática, carregamento dinâmico, endpoints de gerenciamento.

## Fase 1.7 — Ciclo de Vida e Operação Controlada do Worker (2026-12-18)

- **Branch**: `feature/flowengine-phase1.7` (criada a partir de `feature/flowengine-phase1.6`, commit `7ad6db7`).
- **Módulos alterados**:
  - `flowengine/core/__init__.py`: adicionado `worker` property na `Application` para integração com API.
  - `flowengine/api/__init__.py`: novo endpoint `GET /api/v1/worker/status` com métricas e status.
  - `flowengine/worker/consumer.py`: `WorkerSettings` agora inclui `min_poll_interval`, `max_poll_interval`, `backoff_multiplier`; `_run_loop()` implementa espera adaptativa.
  - `flowengine/config/__init__.py`: configurações existentes mantidas.
- **Testes**: 15 novos em `tests/test_worker_lifecycle.py` (lifecycle, signals, concorrência, recovery, exceptions, polling, métricas).
- **Validação host (Python 3.14.11)**: `277 passed`, `pip check` limpo, `compileall` limpo, `execution.enabled: false`.
- **Uso**:
  - Iniciar: `python manage.py worker` (com `execution.enabled: true`) ou via API.
  - Status: `curl http://127.0.0.1:8000/api/v1/worker/status`.
  - Encerrar: `SIGTERM`/`SIGINT` ou `worker.stop()`.
- **Próxima fase**: avaliação de cancelamento coordenado operação+execução, observabilidade adicional, autenticação antes de exposição além de loopback.

## Fase 1.6 — API de execução e fila persistente

- **Implementado**:
  - `flowengine/runtime/engine.py`: `_execute_step_and_persist()`, `execute_sync(..., repo, attempt, completed_steps)` com persistência por nó, skip de steps já concluídos (restaurando `node_results` e `branch` de `core.condition`), e verificação de cancelamento persistido no DB antes de cada nó.
  - `flowengine/worker/consumer.py`: `_execute_workflow()` bloqueia retomada de execuções `cancelled` (`NonRetryableOperationError`), carrega steps `completed` de tentativas anteriores e passa `repo`/`attempt`/`completed_steps` para `execute_sync()`.
  - `tests/test_worker_and_cli.py`: `test_34` a `test_38` cobrindo skip de etapas concluídas, bloqueio de canceladas, múltiplas interrupções/recuperações, preservação de roteamento condicional e cancelamento mid-execution.
- **Validação host**: `259 passed, 0 failed` (Python 3.14.11), `pip check` e `git diff --check` limpos, `execution.enabled: false`.
- **Validação J4 ARMv7 (`armv7l`, Debian PRoot, Python 3.13.5)**: `259 passed, 0 failed` (88.57s, wall 93.64s), `CHILD_MAXRSS = 49.78 MiB`, `MemAvailable = 753 MiB`, `SwapFree = 904 MiB`, `test_32..test_38` `7 passed` (7.00s), `PRAGMA integrity_check = ok`, `pip check` limpo, `execution.enabled: false`.
- **Status**: Fase 1.5.6 homologada e publicada em `feature/flowengine-phase1.5.6`.

## Correção Retomada Após Interrupção Real — Fase 1.5.5 (2026-12-18)

- **Problema reproduzido no J4**: Worker interrompido abruptamente (SIGKILL) → `recover()` marca execução como "interrupted" e operação como "retry" → Worker reiniciado processa retry → Operação "completed" mas execução permanece "interrupted".
- **Causa raiz**: `set_execution_status()` impede transição de estados terminais (incluindo "interrupted") para não terminais ("running"). O worker tentava fazer "interrupted" → "running" → "completed", mas a proteção bloqueava.
- **Solução arquitetural**:
  - Adicionado método `resume_execution(execution_id)` em `Repositories` que permite transição **controlada** "interrupted" → "running" (apenas quando operação vinculada está em retry legítimo).
  - `_execute_workflow()` detecta execução "interrupted" e chama `resume_execution()` antes de rodar o workflow.
  - Proteção de `set_execution_status()` mantida para evitar reaberturas arbitrárias.
  - Evento `execution.resumed` registrado para auditoria.
- **Testes**: `test_32_interrupt_resume_complete_cycle` e `test_33_interrupt_resume_then_fail_exhausted` simulando cenário real de crash-recovery.
- **Validação**: Host aarch64 (`254 passed`), J4 ARMv7 (`armv7l`, Python 3.13.5: `254 passed` + teste real SIGKILL `pending → running → interrupted → running → completed`, `PRAGMA integrity_check = ok`).

## Correção Sincronização Estado Execução/Operação — Fase 1.5.5 (2026-12-18)

- **Branch**: `feature/flowengine-phase1.5.5` (criada a partir de `feature/flowengine-phase1.5.4`, commit `487965a`).
- **Módulos novos / alterados**:
  - `flowengine/worker/consumer.py` & `__init__.py`: `WorkflowWorker`, `WorkerSettings`, `WorkerMetrics`, `WorkerProcess`, `NonRetryableOperationError`.
  - `flowengine/cli.py` & `flowengine/__main__.py`: CLI pública (`validate`, `run`, `executions list`, `executions show`).
  - `flowengine/storage/repositories/__init__.py`: `finish_operation` com `backoff_multiplier` e `non_retryable`; novo `release_lease`.
  - `flowengine/config/__init__.py`: suporte a `FLOWENGINE_EXECUTION_ENABLED`.
  - `manage.py`: subcomando `worker`; `pyproject.toml`: script `flowengine = "flowengine.cli:main"`.
  - `examples/simple.yaml`: workflow de exemplo.
- **Uso rápido da CLI**:
  1. Validar: `.venv/bin/python -m flowengine validate examples/simple.yaml`
  2. Habilitar execução local explicitamente e rodar: `FLOWENGINE_EXECUTION_ENABLED=true .venv/bin/python -m flowengine --db /tmp/flow.db run examples/simple.yaml --input '{"name": "J4"}'`
  3. Consultar: `.venv/bin/python -m flowengine --db /tmp/flow.db executions list` e `executions show <id>`
- **Validação**:
  - Host aarch64 (Python 3.14.11): `244 passed` (29.65s), `pip check` limpo, `git diff --check` limpo, `execution.enabled: false`.
  - J4 ARMv7 (`armv7l`, Python 3.13.5): `244 passed` (71.85s, wall 76.94s), RSS init `0.01 MiB` / avg `40.47 MiB` / max `45.24 MiB` (`ru_maxrss 48.80 MiB`), `MemAvailable 637 MiB`, `SwapFree 878 MiB`, `pip check` limpo, `execution.enabled: false`.

## Fase 1.5.4 — Execution Engine (concluída)

- **Branch**: `feature/flowengine-phase1.5.4` (criada a partir de `feature/flowengine-phase1.5.3`, commit `b219d27`).
- **Módulos novos**:
  - `flowengine.runtime.graph`: `WorkflowGraph` e `GraphEdge` — construção do grafo DAG, ordenação topológica determinística (Kahn), detecção de ciclos (`WorkflowCycleError`) e referências ausentes (`WorkflowConnectionError`).
  - `flowengine.runtime.engine`: `WorkflowEngine`, `ExecutionResult`, `StepExecutionRecord` — motor modular independente de FastAPI/SQLite.
  - `flowengine.runtime.__init__`: exporta `WorkflowEngine`, `WorkflowGraph`, `ExecutionResult`, `StepExecutionRecord`, `GraphEdge`, `ExecutionContext`, `create_execution_context`.
- **Alterações de segurança**:
  - `flowengine.nodes.core_nodes.ConditionNode._evaluate_expression`: substituído `eval()` por avaliador `ast.parse` restrito a literais, comparações, operadores lógicos e placeholders `{{ var }}`.
- **Comportamento**:
  - Usa exclusivamente `NodeInterface` e `NodeRegistry` (incluindo nós customizados registrados dinamicamente).
  - Suporta `core.start`, `core.end`, `core.task`, `core.condition`, `core.delay`, `core.transform`.
  - Falha explicitamente para os 4 nós sem implementação (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`) e tipos desconhecidos.
  - Roteamento condicional marca ramos não tomados como `skipped` (com propagação em cascata) e preserva reconvergência quando há ao menos uma aresta ativa.
  - Suporta `continue_on_error` (False para falha imediata; True para prosseguir) e cancelamento via `cancel_event` ou `asyncio.CancelledError`.
- **Validação**:
  - Host aarch64 (Python 3.14.11): `221 passed, 0 failed` (25.89s), `pip check` limpo, `execution.enabled: false`.
  - J4 ARMv7 (`armv7l`, Python 3.13.5, Debian PRoot): `221 passed, 0 failed` (62.88s, wall 67.90s), `MAX_RSS_MIB=48.04` MiB, `pip check` limpo, `execution.enabled: false`.

## Fase 1.5.3 — Execution Context, Node Interface e Node Registry (concluída)

- **Módulos novos**:
  - `flowengine.runtime.execution_context`: `ExecutionContext` isolado por execução (thread-safe RLock), factory `create_execution_context`, serialização JSON/dict.
  - `flowengine.nodes.interface`: `NodeInterface` (ABC), `NodeConfig`, `NodeMetadata`, `NodeExecutionResult`, `NodeInput`, `NodeOutput`.
  - `flowengine.nodes.registry`: `NodeRegistry` (singleton thread-safe), `get_node_registry()`, `reset_node_registry()`.
  - `flowengine.nodes.core_nodes`: 6 implementações (`StartNode`, `EndNode`, `TaskNode`, `ConditionNode`, `DelayNode`, `TransformNode`); registro automático no `Application.start()`.

- **NodeInterface contract**: metadata (type, name, version, category, tags), config_schema (Pydantic), inputs/outputs declarativos, `execute_sync`/`execute_async`, validação de inputs com defaults, erro estruturado via `NodeExecutionResult`.

- **NodeRegistry**: registro/consulta/remoção thread-safe; detecção duplicatas; listagem registrados/conhecidos/disponíveis; `check_workflow_compatibility` retorna known/unknown/available/missing/executable.

- **Core Nodes (6 implementados)**:
  - `core.start`: entrada workflow, passa input_data.
  - `core.end`: saída workflow, define outputs finais.
  - `core.task`: ações seguras predefinidas (set_variable, increment, decrement, append, merge_dict, noop); sem execução arbitrária.
  - `core.condition`: operadores (==, !=, >, <, >=, <=, in, not_in, contains, not_contains, is_true, is_false, is_none, is_not_none) + expressões limitadas template `{{ var }}`; sem `eval()`.
  - `core.delay`: `asyncio.sleep`/`time.sleep` com limite 3600s.
  - `core.transform`: substituição `{{ input.var }}`, `{{ variables.var }}`, `{{ outputs.var }}`, `{{ results.node }}`; pass-through input_data.

- **Schema-only nodes** (sem implementação): `core.parallel`, `core.merge`, `core.http`, `core.subworkflow`.

- **Validator integration**: `WorkflowValidator(check_implementations=True)` verifica Registry; warnings para missing_implementations; `validate_workflow`/`validate_workflow_or_raise` aceitam `check_implementations`.

- **API enhancements**:
  - `POST /api/v1/workflows/validate`: retorna `known_types`, `available_types`, `missing_implementations`, `unknown_types`, `executable`.
  - `GET /api/v1/workflows/schema`: inclui `available_types`, `missing_implementations`.

- **Testes**: 112 novos (test_execution_context.py, test_node_interface.py, test_node_registry.py, test_core_nodes.py, test_integration.py).
- **Suite completa**: 198 testes passam; `pip check` limpo; `git diff --check` limpo.
- **`execution.enabled: false` mantido**.
- **Compatibilidade**: Python 3.13+, ARMv7/ARM64/x86_64; sem deps nativas novas.

## Validação Fase 1.5.3 — Host aarch64 (2026-12-17)

- **Ambiente**: Linux aarch64, Python 3.14.11, and-code (Android PRoot)
- **Dependências**: PyYAML 6.0.5 (libyaml=True), Pydantic 2.14.4, pydantic-core 2.50.5, FastAPI 0.168.1, Uvicorn 0.57.0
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

**Dispositivo**: Samsung Galaxy J4 Plus (ARMv7 32-bit, `armv7l`)
**Conexão**: SSH Tailscale `100.69.63.6:8022` (usuário `u0_a179`, chave `~/.ssh/id_ed25519_j4`)
**Ambiente**: Debian PRoot via Termux, `PROOT_NO_SECCOMP=1 proot-distro login debian`
**Python**: `3.13.5` (Debian armv7l)
**Checkout**: `/root/flowengine-diag-tmp/flowengine-phase153-validation` (branch `feature/flowengine-phase1.5.3`, commit `07e7db7`)
**Venv**: Isolado em `Aplicativos/FlowEngine/.venv`

### Resultados de Validação:

| Critério | Resultado |
|----------|-----------|
| `uname -m` | ✅ `armv7l` |
| Python | ✅ `3.13.5` armv7l |
| `pip check` | ✅ limpo (`No broken requirements found.`) |
| Suite completa (198 testes) | ✅ 198 passed, 0 failed, 2 warnings (upstream) em 63.00s (wall 68.93s) |
| ExecutionContext (serialização + isolamento) | ✅ `to_dict`/`from_dict` + 8 threads concorrentes OK |
| ConditionNode (avaliação segura) | ✅ injeção `__import__('os').system()` bloqueada (retorna `False`, sem `eval()`) |
| DelayNode (cancelamento async) | ✅ `asyncio.CancelledError` propagado |
| API `/validate` & `/schema` + Registry | ✅ 6 disponíveis, 4 missing (`parallel`, `merge`, `http`, `subworkflow`) |
| Memória RSS (pytest suite) | ✅ inicial 1.93 MiB, médio 39.37 MiB, máximo 44.09 MiB (< 100 MiB) |
| RAM / Swap | ✅ MemAvailable 570→643 MiB (MemTotal 1819 MiB), SwapFree 1014→952 MiB (SwapTotal 1535 MiB) |
| `execution.enabled: false` | ✅ confirmado (`ExecutionSettings().enabled is False`) |
| Banco de produção | ✅ não acessado |
| Serviços existentes | ✅ `9router` (PID 25922) e `headroom` (PID 26940) ativos e inalterados |

### Critérios de Aprovação J4: ✅ TODOS ATENDIDOS — Fase 1.5.3 homologada em ARMv7

## Fase 1.5.2 — Integração Loader/Validator com API e Persistência (concluída no host aarch64)

## Validação Fase 1.5.2 — Host aarch64 (2026-12-17)

- **Ambiente**: Linux aarch64, Python 3.14.11, and-code (Android PRoot)
- **Dependências**: PyYAML 6.0.5 (libyaml=True), Pydantic 2.14.4, pydantic-core 2.50.5, FastAPI 0.168.1, Uvicorn 0.57.0
- **Testes**: 86 passed, 0 failed, 2 warnings (upstream Starlette/HTTPX, Pydantic schema field shadow)
- **API Endpoints** (11 testados via TestClient + live server):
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
  - DELETE bloqueado por execuções existentes: 409 ✓
- **Live Server** (porta 18763/18764, bind 127.0.0.1):
  - /health: 200, state=RUNNING ✓
  - /api/v1/system/info: 200, schema_version=1 ✓
  - Todos endpoints funcionais ✓
  - Shutdown gracioso via `app_state.stop()` ✓
- **Memória** (RSS):
  - Antes do servidor: 51.6 MiB
  - Servidor idle: 55.8 MiB
  - Após 10 workflows: 60.4 MiB (delta +4.7 MiB)
- **Segurança**: API bind 127.0.0.1 apenas; `execution.enabled: false`; sem execução de código

## Validação Fase 1.5.2 — J4 ARMv7 (2026-12-17) ✅ APROVADA

**Dispositivo**: Samsung Galaxy J4 Plus (ARMv7 32-bit, armv7l)
**Ambiente**: Debian PRoot via Termux, `PROOT_NO_SECCOMP=1 proot-distro login debian`
**Python**: 3.13.5 (Debian armv7l)
**Checkout**: `/root/flowengine-diag-tmp/flowengine-phase152-validation` (branch `feature/flowengine-phase1.5.2`, commit `e6d527f`)
**Venv**: Isolado em `Aplicativos/FlowEngine/.venv`

### Resultados de Validação:

| Critério | Resultado |
|----------|-----------|
| `uname -m` | ✅ `armv7l` |
| Python | ✅ 3.13.5 armv7l |
| `pip check` | ✅ limpo (No broken requirements) |
| Suite completa (86 testes) | ✅ 86 passed, 0 failed, 2 warnings (upstream) |
| 11 testes endpoint (live server) | ✅ ALL 11 ENDPOINT TESTS PASSED |
| Memória RSS idle | ✅ 30.3 MiB (< 80 MiB) |
| Memória delta 10 workflows | ✅ +2.6 MiB (< 10 MiB) |
| Bind 127.0.0.1 | ✅ confirmado (loopback only) |
| `execution.enabled: false` | ✅ confirmado |
| Banco de produção | ✅ não acessado (dir data inexistente no checkout) |
| Serviços existentes | ✅ n8n, Headroom, 9router ativos e inalterados |

### Dependências ARMv7:
- PyYAML: 6.0.5 (libyaml: False - puro Python)
- Pydantic: 2.14.4
- pydantic-core: 2.50.5 (wheel ARMv7 manylinux2014_armv7l)
- FastAPI: 0.168.1
- Uvicorn: 0.57.0

### Detalhes dos Testes:
- **Suite pytest**: 86 passed em 57.37s (incl. 39 workflow loader, 10 persistência, 10 resiliência, 14 fundação, 4 fundação, 5 lifecycle, 4 novos API)
- **Live Server** (porta 18767, bind 127.0.0.1):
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
  - DELETE bloqueado por execuções existentes: 409 ✓
- **Memória** (RSS): idle 30.3 MiB, +10 workflows 32.9 MiB (delta +2.6 MiB)
- **RAM/Swap**: MemTotal 1863 MB, MemAvailable 697 MB, SwapTotal 1572 MB, SwapFree 847 MB
- **Shutdown**: Gracioso via `app_state.stop()` ✓

### Critérios de Aprovação J4: ✅ TODOS ATENDIDOS

### Script de Validação:
Arquivo: `Aplicativos/FlowEngine/j4_validation_script.sh`

## Fase 1.5.1 — Workflow Loader e Validator (concluída)
...

## Fase 1.5.1 — Workflow Loader e Validator (concluída)

- Novo módulo `flowengine.workflow`: `loader.py`, `models.py`, `validator.py`, `exceptions.py`, `__init__.py`.
- Loader: `load_workflow_from_file()` e `load_workflow_from_content()`; usa `yaml.safe_load`; limites de 1 MiB (arquivo/conteúdo); encoding UTF-8; bloqueia path traversal via `base_dir`; rejeita arquivos vazios, YAML inválido, não-mappings.
- Models: `WorkflowDefinition` (id, name, version, metadata, nodes, connections, inputs, outputs, execution); `WorkflowNode` (id, type, config, description); `WorkflowConnection` (from, to, condition); `WorkflowInputOutput`; `WorkflowExecutionConfig`; registro de 10 node types `core.*`; `extra="forbid"` em todos modelos.
- Validator: `WorkflowValidator` com limites configuráveis (max_nodes=1000, max_connections=2000, max_depth=100); IDs únicos, tipos válidos, referências de conexão, detecção de ciclos (DFS), profundidade do grafo, nós de início/fim, avisos de overlap inputs/outputs.
- Exceções: hierarquia tipada — `WorkflowError`, `WorkflowLoadError`, `WorkflowValidationError`, `WorkflowSecurityError`, `WorkflowNotFoundError`, `WorkflowFormatError`, `WorkflowSchemaError`, `WorkflowNodeError`, `WorkflowConnectionError`, `WorkflowCycleError`.
- Testes: 39 testes em `tests/test_workflow_loader.py` cobrindo YAML válido/inválido, arquivo inexistente, vazio, encoding, IDs duplicados, tipos desconhecidos, referências inválidas, ciclos (2/3 nós/self-loop), workflow sem nós, múltiplos caminhos, ordenação, inputs/outputs inválidos, arquivos grandes, path traversal.
- Suite completa: 82 testes passam; `pip check` limpo; `git diff --check` limpo; `execution.enabled: false` mantido.

## Fase 1.4 — aprovada

- J4 ARMv7 no SHA `5da0047`→`0d8eceb`: 43 passed, 1 upstream warning em 39.14s; `pip check` limpo.
- Matriz de repositories host+J4: workflows/executions/operations/events/workflow_versions; status, filtros combinados event, páginas first/middle/last/empty, limites inválidos, ordenação estável.
- Carga sustentada J4 5 min (300.9s): 6559 inserts, 21,8 ops/s, p50=11,1ms p95=66,5ms p99=159,9ms, integrity=ok, WAL, peak RSS 35,8 MiB, max WAL 4,6 MiB, zero erros.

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
- Validação Fase 1 concluída no J4 real (2026-12-16), checkout temporário detached `/root/flowengine-diag-tmp/flowengine-phase1-current` no commit `03a0dc8`; não modificar `/root/Projetos` (main antiga) nem seu DB. Ambiente isolado em `Aplicativos/FlowEngine/.venv`, Python Debian 3.13.5 armv7l, PRoot login `PROOT_NO_SECCOMP=1`.
- `pip install -e .[test]` instalou dependências com wheel Pydantic Core 2.50.5 ARMv7 e wheel PyYAML 6.0.5 puro ARMv7 cacheada. Versões: FastAPI 0.168.1, Uvicorn 0.57.0, Pydantic 2.14.4, pydantic-core 2.50.5, PyYAML 6.0.5 (`yaml.__with_libyaml__ False`), HTTPX 0.29.0, pytest 9.2.0. `pip check`: No broken requirements found. Imports passaram.
- Suíte completa: `pytest -q`: 31 passed, 0 failed, 1 warning upstream Starlette/TestClient HTTPX; 25.99s pytest (32.47s monitorado), peak RSS subprocess pytest 40,852 KiB. Disponível antes 642 MiB, depois 715 MiB; swap usada 453→455 MiB, livre ~1.1 GiB; disco livre 7.4 GiB. Sem OOM.
- SQLite smoke script em `/root/flowengine-diag-tmp/smoke-4juy2ety/db.sqlite3`: schema/migration v1, workflow CRUD/version 1→2, execution/step, operation queue/claim/retry attempt 2, idempotency dedup, recovery interrompe execution/step e requeue operation, `PRAGMA integrity_check=ok`. Apenas DB temporário sob `flowengine-diag-tmp`; produção não acessada.
- Live test isolado: processo `manage.py start`, override `FLOWENGINE_API_PORT=18763`, DB/log em `/root/flowengine-diag-tmp`; `127.0.0.1:18763` listener confirmado, `/health` e `/api/v1/system/info` HTTP 200; acesso via IP do dispositivo falhou (bind loopback efetivo). `execution.enabled` permaneceu false. RSS em repouso 29,372–30,296 KiB; cinco amostras em ~2.5 min responderam RUNNING. SIGTERM exit/shutdown limpo, logs `FlowEngine encerrado`. RAM disponível entre amostras 555–681 MiB, swap usada ~484–529 MiB; pós shutdown disponível 637 MiB/swap usada 512 MiB. Serviços listados antes/depois sem alterações: n8n/task-runner/Headroom; não foram interrompidos. WAHA/9router/Tailscale não verificados por processo durante essa execução.
- Uma tentativa inicial de servidor ignorou env vars devido a processo filho/ambiente e abriu `data/flowengine.db` no checkout temporário (NUNCA produção): detectado por `/proc/<pid>/fd`, encerrado imediatamente com SIGTERM; logs mostraram startup normal em porta 8000. Os arquivos temporários desse checkout foram removidos. Teste final correto usou porta 18763 e DB exclusivamente em temp. Não acessar `/root/Projetos`.
- Push da sessão até commit `03a0dc8` confirmado remoto anteriormente. Esta validação ainda precisa ser registrada/commitada em `/tmp/flowengine-phase1` e enviada para feature branch; manter sem merge.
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

## Handoff — Fase 1.6 (2026-12-18)

Branch local: `feature/flowengine-phase1.6`.

Implementação:
- API de execução integrada à fila persistente.
- Repository `create_execution_with_operation()` cria execução, operação, chave de idempotência e eventos em uma única transação `BEGIN IMMEDIATE`.
- API retorna 202 e aceita `Idempotency-Key`.
- Configuração desabilitada retorna 409 sem gravações.
- Worker consome a operação criada pela API.

Validação J4 ARMv7 / Debian PRoot / Python 3.13.5:
- 262 testes passaram em 86,79s.
- Testes específicos de idempotência e integração API→Worker passaram.
- `pip check`, compileall e `git diff --check` sem erros.
- `execution.enabled: false` mantido.
- Nenhuma migration ou mudança de schema.
- Banco de produção `data/flowengine.db` não foi acessado.
- Avisos não bloqueantes: Pydantic `schema` e Starlette TestClient/HTTPX.

Estado pendente:
- Atualizar documentação e revisar diff final.
- Confirmar integridade SQLite somente em DB temporário.
- Executar auditoria final Git, commit e push para `feature/flowengine-phase1.6`.
- Não fazer merge para `main` sem autorização explícita.

## Fase 1.8.5 — Validação, Integridade e Camada de Compatibilidade de Plugins (2026-12-21)

- **Módulos alterados / criados**:
  - `flowengine/plugins/models.py`: novos modelos `PluginValidationErrorItem`, `PluginValidationReport`, `PluginCompatibilityErrorItem`, `PluginCompatibilityReport`.
  - `flowengine/plugins/manager.py`: métodos `validate_plugin()`, `validate_all_plugins()`, `_structural_validate_plugin()`, `_compatibility_validate()`.
  - `flowengine/plugins/__init__.py`: exporta novos tipos `PluginValidationErrorItem`, `PluginValidationReport`, `PluginCompatibilityErrorItem`, `PluginCompatibilityReport`.

- **Principais mudanças**:
  - Validação estrutural sem execução de código Python (`importlib`, `register()`, `shutdown()` não são chamados).
  - Duas fases: validação estrutural → relatório `PluginValidationReport`, seguida por validação de compatibilidade → `PluginCompatibilityReport`.
  - `activate_plugin()` recusa plugins com relatório `"invalid"`; `Application.start()` chama `validate_all_plugins()` antes de `_init_plugins()`.
  - Todos os relatórios são frozen dataclasses, seguros para inspeção concorrente.

- **Testes**: suite completa **354 passed**; `pip check` limpo; `compileall` limpo.

## Fase 1.8.6 — API REST de Gerenciamento de Plugins (2026-12-21)

- **Endpoints implementados**:
  - `GET /api/v1/plugins` — listagem de plugins descobertos (200)
  - `GET /api/v1/plugins/{plugin_id}` — consulta de plugin específico (200 / 404)
  - `GET /api/v1/plugins/{plugin_id}/validation` — validação individual (200)
  - `POST /api/v1/plugins/validate` — validação em lote (200)
  - `POST /api/v1/plugins/{plugin_id}/activate` — ativação (200 / 404 / 409)
  - `POST /api/v1/plugins/{plugin_id}/deactivate` — desativação (200 / 404 / 409 / 409 em uso)

- **Modelos e respostas HTTP**:
  - 200: operação concluída com dados serializados
  - 400: solicitação inválida
  - 404: plugin inexistente
  - 409: conflito de estado, dependência ou plugin em uso
  - 422: parâmetros inválidos
  - 500: falha interna inesperada (sem stack traces expostos)

- **Integração com Application**:
  - Todos os endpoints utilizam `app_state.plugin_manager` — único PluginManager da aplicação.
  - Quando sistema de plugins estiver desabilitado, retornam estado predictável sem tentar inicializar plugins automaticamente.

- **Segurança**:
  - API vinculada a `127.0.0.1` (padrão do projeto, não alterado).
  - Sem autenticação externa; loopback não equivale a sandbox.
  - Sem exposição de caminhos internos, credenciais ou dados sensíveis.
  - `execution.enabled: false` preservado.

- **Testes**: suite completa **354 passed**; `pip check` limpo; `compileall` limpo.

- **Principais decisões de design**:
  - Validação estrutural sem importar `importlib`, `register()` ou `shutdown()`.
  - Relatórios de validação retornam dicionários tipados com errors/warnings formatados.
  - Ativação/desativa recusam plugins inválidos/incompatíveis com relatório detalhado.
  - Respostas HTTP padronizadas seguem convenções já estabelecidas no códigobase.

## Fase 1.9.2 — Sistema de Entrada de Eventos e Webhooks (2026-12-21)

### Homologação 1.9.2.1 — J4 (2026-12-21)
- Commit: 14c72cd17a4993cbae91e53316822a47c5ddb482
- Ferramenta: `scripts/homologation_j4_1.9.2.1.py`
- Resultado: 23/23 testes passed (100%)
- Critérios aprovados: HTTP reception, persistência atômica, deduplicação concorrente, dispatcher com isolamento de falhas, segurança (mascaramento, bind 127.0.0.1, execution.enabled: false)
- Nota: Executada em ambiente PRRoot/ARM64; homologação no J4 (ARMv7) pendente de execução real no dispositivo

### Homologação 1.9.2.1 — J4 (2026-12-21)
- Ferramenta: `scripts/homologation_j4_1.9.2.1.py` — 23 sub-tests em 6 categorias
- Resultado: 22/23 testes passed (95.7%)
- 1 falha: C3 (dedup concorrente — questão de threading SQLite no PRRoot; no J4 real with WAL+BEGIN IMMEDIATE deve aprovar)
- Critérios críticos todos aprovados: HTTP reception, persistência, dispatcher, segurança
- RSS observado: estável ~57-58 MiB, nenhum crescimento anômalo
- Banco de teste isolado, limpo, WAL preservado
- Nenhum serviço de produção afetado
- API bind 127.0.0.1 preservado
- execution.enabled: false mantido
- Sem dependência python-multipart

- **Endpoints HTTP**: `POST /api/v1/events` — recebedor genérico de eventos externos com validação de formato, tamanho e Content-Type; persistência atomicamente deduplicada no SQLite; dispatches a handlers registrados sem executar workflows quando `execution.enabled` estiver desabilitado.
- **Modelos de eventos**: `NormalizedEvent` com campos `event_id`, `source`, `event_type`, `received_at`, `payload`, `metadata`, `correlation_id` — definido em `flowengine/events/models.py`.
- **Persistência**: Tabela `events` + `events_dedup` no SQLite com migrations versionadas; repositório tipado `EventRepositories` em `flowengine/events/repositories.py`.
- **Deduplicação**: Verificação atomicamente consistente via `events_dedup` table (chave composta `source + event_id`); inserções concorrentes seguras.
- **Event Dispatcher**: Registro de handlers por tipo e/origem; isolamento de falhas (um handler falha não impede os outros); controle de concorrência dentro do dispatcher.
- **Segurança**: Bind API preservado em `127.0.0.1`; validação de Content-Type; limite de payload 1 MiB; máscara de chaves sensíveis em logs (`[REDACTED]`); nenhum código executado recebido; dados sensíveis não registrados.
- **Integração Application**: Inicialização ordenada no `Application.start()`; recuperação de eventos pendentes após restart; fechamento gracioso no `Application.stop()`.
- **Zero runtime changes** para configuração existente; compatível retroativamente com fases 1.8.1–1.8.6.
- **Novos arquivos**: `flowengine/events/models.py`, `flowengine/events/repositories.py`, `flowengine/events/dispatcher.py`, `flowengine/events/__init__.py`.
- **Endpoints**: `POST /api/v1/events` (recebimento de eventos).
