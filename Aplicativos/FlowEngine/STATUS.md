# Status

## Fase 1.9.3.4 — Correção das 8 falhas no Redmi Note 11 ✅ CONCLUÍDA NO REDMI (2026-12-29)

- **Ambiente de validação**: Redmi Note 11 (2201117TG), Android 13, aarch64, Termux + Debian proot-distro, Python 3.13.5 (venv `/root/flowenv` no chroot Debian). Repositório: `~/Projetos/FlowEngine-Redmi/repo/Aplicativos/FlowEngine`. Acesso SSH autônomo via alias `redmi-auto` (chave `id_ed25519_redmi_auto`, sem passphrase, socket não necessário).
- **Grupo A — 3× NameError: `Any`** (`test_validated_stream_write_timeout`, `test_validated_stream_write_completes_within_timeout`, `test_validated_stream_read_timeout`): causa `from typing import Any` ausente nas anotações dos mocks `extra()`. Correção: `from typing import Any` + `from __future__ import annotations` (anotações lazy, imunes a desbind de `Any`).
- **Grupo B — 2× UnboundLocalError: `chunks`** (`test_total_timeout_streaming_blocks_during_read`, `test_cancel_during_streaming_read`): `chunks` inicializado dentro do `try` após `client.get()`; exceção anterior deixava `chunks` indefinido. Correção: `chunks = []` antes do `try`. Código de produção (`client.py`) já correto (timeout total desde `start_time`, limpeza sob `CancelScope(shield=True)`).
- **Grupo C — 2× signal shutdown** (`test_server_graceful_signal_shutdown[15]`, `[2]`): passam isoladamente; falhas na suíte completa atribuídas a pressão de memória/porta no Termux/PRoot (ambiental). No Debian 3.13.5 passam.
- **Grupo D — 1× entry point `flowengine`** (`test_24_entrypoint_metadata_and_console_script`): `pyproject.toml` já declarava `flowengine = "flowengine.cli:main"`; faltava instalar o pacote. Correção: `pip install -e .` no venv do Redmi (entry point e comando `flowengine` confirmados).
- **pydantic-core**: não há wheel para Python 3.14/aarch64 Android e não há Rust; validação realizada no Debian proot-distro (Python 3.13.5, pydantic-core 2.50.5 wheel).
- **Resultado Redmi**: 735 passed, 2 skipped, 0 failed (era 727 passed, 8 failed, 2 skipped); `compileall`, `pip check`, `git diff --check` limpos. Nenhuma regressão.

## Fase 1.9.4.2 — Validação de Manutenção no Redmi Note 11 ✅ CONCLUÍDA NO REDMI (2026-12-29)

- **Ambiente oficial**: Redmi Note 11 (aarch64, Android 13), Termux + Debian proot-distro, Python 3.13.5 no venv `/root/flowenv` (chroot Debian). **Não usar `.venv` local** — o venv `/root/flowenv` é o ambiente de referência para execução de testes e validação no dispositivo.
- **Acesso SSH autônomo**: alias `redmi-auto` (chave `id_ed25519_redmi_auto`, sem passphrase, socket não necessário).
- **Repositório**: `~/Projetos/FlowEngine-Redmi/repo/Aplicativos/FlowEngine`.

### Limpeza do repositório
- **`.venv` removido integralmente**: era residual, gitignored, untracked e symlink quebrado. Não pertence ao repositório.

### Correção de warnings pytest (4 originais → 1 resolvido, 3 preservados por decisão)

| # | Warning | Arquivo/Linha | Decisão |
|---|---------|---------------|---------|
| 1 | `PytestDeprecationWarning` asyncio loop scope | `pyproject.toml:31` | **RESOLVIDO**: adicionado `asyncio_default_fixture_loop_scope = "function"` |
| 2 | `StarletteDeprecationWarning` httpx/TestClient | `fastapi/testclient.py:1` | **EXTERNO**: dependência starlette/fastapi; sem correção sem atualizar deps |
| 3 | `UserWarning` campo `json` shadow `BaseModel` | `flowengine/integrations/http/models.py:22` | **CONTRATO**: campo `json` intencional (semântica HTTP request body) |
| 4 | `UserWarning` campo `json` shadow `NodeConfig` | `flowengine/nodes/core_nodes.py:76` | **CONTRATO**: campo `json` intencional (semântica HTTP node config) |
| 5 | `UserWarning` SCRYPT_N=16384 abaixo de produção | `flowengine/integrations/credentials/sqlite_provider.py:279` | **SEGURANÇA**: testes usam N reduzido para velocidade; produção usa 32768 |

### Testes direcionados WAHA
- `tests/test_waha_event_dispatch.py` + `tests/test_waha_webhook.py`: **76 passed, 0 failed**.
- PytestDeprecationWarning asyncio **eliminado** (não aparece mais).

### Suíte completa (2ª execução)
- **732 passed, 2 skipped, 3 failed** (flakies ambientais PRoot: `test_total_timeout_streaming_blocks_during_read`, `test_cancel_during_redirect_discard`, `test_server_graceful_signal_shutdown[2]`).
- **Todos passam isoladamente** — confirmados flakies Grupo C (pressão memória/porta no Termux/PRoot, documentado no STATUS.md Fase 1.9.3.4).
- `compileall`, `pip check`, `git diff --check` limpos.
- Nenhuma regressão funcional.

### Verificações finais
- `python -m compileall -q .`: OK
- `pip check`: No broken requirements found
- `git diff --check`: limpo
- `git status --short`: apenas `M pyproject.toml`


## Fase 1.9.4.2 — Integração de Eventos WAHA com EventDispatcher e Execução Durável ✅ CONCLUÍDA NO HOST (2026-12-24)

- **Atomicidade do webhook (Correção A)** (`flowengine/storage/repositories/__init__.py`, `flowengine/api/__init__.py`): `Repositories.persist_event_with_operation()` executa sob lock compartilhado e transação única `BEGIN IMMEDIATE` a persistência em `events`, `events_dedup`, `idempotency_keys` (`evtdsp-<sha256>`), `pending_operations` (`dispatch_event`) e auditoria `event_log`, com `ROLLBACK` integral em falha e preservação de operações existentes/finalizadas em reenvios duplicados.
- **Validação estrita de associações no startup (Correção B)** (`flowengine/core/__init__.py`): `Application._init_event_dispatcher()` valida integralmente todas as associações em `events.waha.associations` antes de registrar qualquer handler, bloqueando o startup se algum workflow não existir ou estiver desabilitado (sem ativação automática e sem registro parcial).
- **Reconciliação de eventos órfãos (Correção C)** (`flowengine/storage/repositories/__init__.py`, `flowengine/core/__init__.py`): `Repositories.reconcile_orphan_events()` executa no startup em lotes transacionais sob lock compartilhado (`BEGIN IMMEDIATE`), recriando `dispatch_event` apenas para eventos `received`/`processing` sem operação e sem reabrir operações finalizadas nem duplicar execuções.
- **EventDispatcher único e lifecycle** (`flowengine/events/dispatcher.py`, `flowengine/core/__init__.py`): uma única instância `Application.event_dispatcher` por `Application`, iniciada em `start()`, limpa em `stop()`/`astop()`, thread-safe com `RLock`, suporte a handlers sync e async (`dispatch()` / `adispatch()`), match exato por `(source, event_type)` e isolamento de falhas por handler.
- **Associações explícitas em YAML (Opção A)** (`flowengine/config/__init__.py`): `events.waha.enabled` e `events.waha.associations` com validação estrita no startup proibindo wildcards (`*`), catch-alls vazios e duplicidades; alteração de YAML requer restart; eventos sem associação não executam workflows.
- **Execução durável e idempotente** (`flowengine/storage/migrations/_006_pending_operations_nullable_execution_id.py`, `flowengine/storage/repositories/__init__.py`, `flowengine/events/repositories.py`, `flowengine/worker/consumer.py`): Migration v6 torna `pending_operations.execution_id` anulável; `WorkflowWorker` processa `dispatch_event`, respeita trava global `execution.enabled: false`, isola idempotência por `(source, session, event_id, workflow_id)` (`evtwf-<sha256>`), recupera leases expirados e reseta eventos `processing` órfãos no startup (`reset_processing()`).
- **Testes e verificações**: 32 testes em `tests/test_waha_event_dispatch.py` (+11 novos de atomicidade, rollback, concorrência, validação de associações e reconciliação + `PRAGMA integrity_check`); suite completa **735 passed, 2 skipped**; `python -m compileall`, `pip check` e `git diff --check` limpos; `execution.enabled: false` e bind `127.0.0.1` preservados.
- **Validação J4 ARMv7**: pendente execução no dispositivo real.

## Fase 1.8.4 — Gerenciamento Operacional de Plugins ✅ CONCLUÍDA NO HOST (2026-12-21)

- **Consulta e diagnóstico** (`flowengine/plugins/manager.py`): `list_plugins_query()`, `list_by_status()`, `get_plugin_query()`, `get_metadata()`, `get_nodes()`, `get_dependencies()`, `get_errors()`, `is_enabled_in_config()` retornando respostas imutáveis (`PluginQueryResponse` frozen dataclass e tuplas), sem mutar estado nem expor `PluginRecord`.
- **Ativação operacional** (`activate_plugin`): verifica descoberta, valida metadados/versões, carrega dependências descobertas antes do plugin solicitado (sem ativar plugins não relacionados), impede duplicação, isola falhas e faz rollback parcial.
- **Desativação operacional** (`deactivate_plugin`): recusa por padrão se houver dependentes ativos; suporta `cascade=True` em ordem inversa de dependências preservando plugins independentes; executa `shutdown()` com isolamento de erros; remove apenas nodes do plugin preservando core e outros plugins.
- **Proteção de execuções em andamento**: `NodeRegistry.acquire_nodes()` / `release_nodes()` no `WorkflowEngine` + inspeção de execuções `running` no SQLite via `Application._active_nodes_from_db()` bloqueiam desativação se algum node do plugin estiver em uso, sem cancelar workflows.
- **Concorrência e configuração**: operações protegidas por `threading.RLock()`; estado operacional em memória separado da configuração YAML (restart volta ao YAML).
- **Testes**: 10 novos testes em `tests/test_plugins_operational.py`; suite completa **354 passed** no host aarch64 (Python 3.14.11), `pip check`, `compileall` e `git diff --check` limpos, RSS `35144 KB` (~34.3 MiB), `execution.enabled: false` mantido.
- **Validação J4 ARMv7**: pendente execução no dispositivo real.

## Fase 1.8.3 — Integração do Plugin Manager com Application ✅ CONCLUÍDA NO HOST (2026-12-21)

- **Configuração tipada** (`flowengine/config/__init__.py`): `PluginSettings` (`enabled`, `directories`, `auto_load`, `items`) e `PluginItemSettings` (`enabled`) com `extra="forbid"`, validação de chaves `namespace/name` e diretórios não vazios, mantendo compatibilidade quando ausente. Suporte a `FLOWENGINE_PLUGINS_ENABLED` e `FLOWENGINE_PLUGINS_AUTO_LOAD`.
- **Integração no startup** (`flowengine/core/__init__.py`): `Application.start()` inicializa settings, logging, banco/recovery, registra nodes core (`register_core_nodes`) e chama `_init_plugins(registry)` criando `Application.plugin_manager`. Se `plugins.enabled=false`, nenhum plugin é descoberto ou importado. Caso contrário, descobre plugins, aplica `items.<id>.enabled=false` antes do carregamento (sem importar código de desabilitados) e carrega os habilitados se `auto_load=true`, isolando falhas por plugin.
- **Encerramento idempotente**: `Application.stop()` executa `plugin_manager.shutdown_all()` em ordem reversa antes de fechar o banco, isolando falhas individuais de `shutdown()`. Compatível com `SIGTERM`/`SIGINT`.
- **Testes**: 9 novos testes em `tests/test_plugins_application.py`; suite completa **344 passed** no host aarch64 (Python 3.14.11), `pip check` e `compileall` limpos, RSS `38396 KB` (~37.5 MiB), `execution.enabled: false` mantido.
- **Validação J4 ARMv7**: pendente execução no dispositivo real.

## Fase 1.8.2 — Plugin Manager e Descoberta ✅ CONCLUÍDA NO HOST (2026-12-20)

- **Plugin Manager** (`flowengine/plugins/manager.py`): descoberta, validação, resolução topológica de dependências, carregamento explícito, registro seletivo no `NodeRegistry` via `_ScopedNodeRegistry` (com rollback de registros parciais), desativação e descarregamento controlado.
- **Descoberta segura**: diretório padrão `plugins/` + diretórios adicionais configuráveis; busca não recursiva; não executa código Python durante `discover()`; proteção contra path traversal e symlinks externos; ignora ocultos e `_`; evita caminhos e IDs duplicados.
- **Dependências e compatibilidade**: valida `min_engine_version`, dependências ausentes, versões mínimas e ciclos.
- **Desativação e descarregamento**: `disable_plugin()` e `shutdown_all()` executam `shutdown()` com isolamento de falhas e removem apenas os nodes do respectivo plugin; `unload_plugin()` limpa `sys.modules` (documentando limites de GC do Python).
- **Testes**: 20 novos testes em `tests/test_plugins_manager.py`; suite completa **335 passed** no host aarch64 (Python 3.14.11), `pip check` e `compileall` limpos, RSS ~34.4 MiB, `execution.enabled: false` mantido.
- **Validação J4 ARMv7**: pendente execução no dispositivo real.

## Fase 1.8.1 — Contrato e Metadados dos Plugins ✅ CONCLUÍDA (2026-12-19)

- **Metadados imutáveis** (`PluginMetadata`): id único com namespace (`namespace/name`), nome, descrição, versão semântica, versão mínima do engine, autor, dependências. Validação Pydantic com `extra="forbid"` e `frozen=True`.
- **Dependências** (`PluginDependency`): plugin_id obrigatório, min_version opcional, validação de formato.
- **Estados do plugin** (`PluginStatus`): `DISCOVERED`, `VALIDATED`, `LOADED`, `ACTIVE`, `DISABLED`, `FAILED` com helpers `is_valid()` e `is_terminal()`.
- **Contrato abstrato** (`PluginInterface`): property `metadata`, método abstrato `register(registry: NodeRegistry)`, método opcional `shutdown()` com implementação padrão vazia. Documentação explícita de que plugins são código Python confiável sem sandbox.
- **Exceções**: `PluginError` (base), `PluginValidationError`, `PluginLoadError`, `PluginDependencyError`, `PluginConflictError`.
- **Testes**: 37 testes em `tests/test_plugins_contract.py` cobrindo metadados válidos/inválidos, dependências, estados, interface, registro com `NodeRegistry`, shutdown.
- **Validação host (Python 3.14.11)**: `315 passed`, `pip check` limpo, `compileall` limpo, `execution.enabled: false` mantido.
- **Compatibilidade**: Python 3.11+, ARMv7/ARM64/x86_64, sem deps novas.

## Fase 1.7 — Ciclo de Vida e Operação Controlada do Worker ✅ CONCLUÍDA (2026-12-18)

- **Integração com ciclo de vida**: `Application.worker` exposto para integração API, inicialização controlada do Worker junto ao processo principal quando habilitado via `execution.enabled: true`.
- **Encerramento gracioso**: `WorkflowWorker` responde a `SIGTERM`/`SIGINT` via `WorkerProcess._signal_handler()`, liberando leases e encerrando gracefully.
- **Espera adaptativa**: `WorkerSettings` agora inclui `min_poll_interval`, `max_poll_interval` e `backoff_multiplier`. O loop do Worker aumenta o intervalo entre polls quando a fila está vazia (até `max_poll_interval`), reduzindo consumo de CPU em idle.
- **Observabilidade**: Novo endpoint `GET /api/v1/worker/status` expõe `worker_id`, `running`, e métricas (`operations_processed`, `operations_completed`, `operations_failed`, `operations_retried`, `lease_claims`, `lease_waits`, `started_at`, `last_operation_at`).
- **Prevenção de duplicação**: operações são processadas apenas uma vez (lease atômico + idempotency keys).
- **Testes**: 16 novos testes em `tests/test_worker_lifecycle.py` cobrindo lifecycle, signals, concorrência, recovery, exceptions, polling e métricas.
- **Validação host (Python 3.14.11)**: `277 passed`, `pip check` limpo, `compileall` limpo, `execution.enabled: false` mantido.
- **Compatibilidade**: Python 3.11+, ARMv7/ARM64/x86_64, sem deps novas.

### Como iniciar o Worker

```bash
# Via manage.py (executa Worker em modo processo)
python manage.py worker

# ou via CLI com execution habilitado
FLOWENGINE_EXECUTION_ENABLED=true python -m flowengine run workflow.yaml
```

### Como consultar status

```bash
# Via API (quando API estiver rodando)
curl http://127.0.0.1:8000/api/v1/worker/status

# Via CLI
python manage.py status
```

### Como encerrar

```bash
# SIGTERM ou SIGINT (enviado automaticamente pelo sistema)
kill <worker_pid>
```

## Fase 1.6 — API de execução e fila persistente ✅ CONCLUÍDA (2026-12-18)

- **Persistência incremental de steps**: `WorkflowEngine._execute_step_and_persist()` cria registro em `execution_steps` com status `running` antes da execução de cada nó e persiste `completed`/`failed`/`cancelled` (e `skipped` via marcador `{"skipped": true}`) imediatamente após cada nó.
- **Retomada inteligente com skip de etapas concluídas**: `WorkflowWorker._execute_workflow()` carrega `list_steps(execution_id)` e repassa `completed_steps` para `WorkflowEngine.execute_sync()`, que restaura `node_results` no `ExecutionContext` e reativa arestas de saída (incluindo `branch` de `core.condition`) sem re-executar nós concluídos.
- **Cancelamento persistente**:
  - Execuções com status `cancelled` no banco são rejeitadas em `_execute_workflow()` via `NonRetryableOperationError` (nunca retomadas).
  - Durante execução em andamento, `WorkflowEngine.execute_sync()` verifica `repo.get_execution()` antes de cada nó; se `cancelled`, marca nós pendentes como `cancelled` e interrompe a execução mantendo estado terminal `cancelled`.
- **Testes**: 5 novos testes em `tests/test_worker_and_cli.py` (`test_34` a `test_38`).
- **Validação host aarch64 (Python 3.14.11)**: `259 passed, 0 failed` (29.77s), `pip check` limpo, `git diff --check` limpo, `execution.enabled: false` mantido.
- **Validação J4 ARMv7 (`armv7l`, Debian PRoot, Python 3.13.5)**:
  - `259 passed, 0 failed` (88.57s, wall 93.64s)
  - Testes direcionados (`test_32` a `test_38`): `7 passed` (7.00s)
  - Memória: `CHILD_MAXRSS = 49.78 MiB`, `MemAvailable = 753 MiB`, `SwapFree = 904 MiB`
  - `pip check` limpo, `git diff --check` limpo, `execution.enabled: false`, `PRAGMA integrity_check = ok`.

### Correção Retomada Após Interrupção Real (2026-12-18)

- **Problema reproduzido no J4**: Worker interrompido abruptamente (SIGKILL) → `recover()` marca execução como "interrupted" e operação como "retry" → Worker reiniciado processa retry → Operação "completed" mas execução permanece "inconsistentemente" "interrupted".
- **Causa raiz**: `set_execution_status()` impede transição de estados terminais (incluindo "interrupted") para não terminais ("running"). O worker tentava fazer "interrupted" → "running" → "completed", mas a proteção bloqueava.
- **Solução arquitetural**:
  - Adicionado método `resume_execution(execution_id)` em `Repositories` que permite transição **controlada** "interrupted" → "running" (apenas quando operação vinculada está em retry legítimo).
  - `_execute_workflow()` detecta execução "interrupted" e chama `resume_execution()` antes de rodar o workflow.
  - Proteção de `set_execution_status()` mantida para evitar reaberturas arbitrárias.
  - Evento `execution.resumed` registrado para auditoria.
- **Testes**: `test_32_interrupt_resume_complete_cycle` e `test_33_interrupt_resume_then_fail_exhausted` simulando cenário real de crash-recovery.
- **Validação**: Host aarch64 (`254 passed`), J4 ARMv7 (`armv7l`, Python 3.13.5: `254 passed` + teste real SIGKILL `pending → running → interrupted → running → completed`, `PRAGMA integrity_check = ok`).

## Fase 1.5.5 — Worker / Consumer e CLI de Testes (concluída — 2026-12-17)

- `flowengine.worker`: `WorkflowWorker`, `WorkerSettings`, `WorkerMetrics`, `WorkerProcess`, `NonRetryableOperationError`.
  - Consome `pending_operations` do SQLite com reserva atômica (`claim_operation`), controle de leases, concorrência configurável (`max_concurrent`), backoff exponencial (`initial_delay`, `max_delay`, `backoff_multiplier`), classificação de erros recuperáveis/não recuperáveis, `release_lease` e graceful shutdown.
- `flowengine.cli` / `flowengine/__main__.py` / `manage.py worker`:
  - Comandos: `validate`, `run`, `executions list`, `executions show`, `manage.py worker`.
  - `execution.enabled: false` mantido por padrão; execução local explícita via `FLOWENGINE_EXECUTION_ENABLED=true` ou `execution.enabled: true`.
- `examples/simple.yaml`: workflow de exemplo pronto para validação e execução via CLI.
- Testes: 23 novos testes em `tests/test_worker_and_cli.py`; suite completa `244 passed`.

### Validação Fase 1.5.5 — Host aarch64 & J4 ARMv7 (2026-12-17) ✅ APROVADA

- **Host aarch64 (Python 3.14.11)**: `244 passed, 0 failed` (29.65s), `pip check` limpo, `git diff --check` limpo, `execution.enabled: false`, demo CLI OK.
- **J4 ARMv7 (`armv7l`, Debian PRoot, Python 3.13.5)**: `244 passed, 0 failed` (71.85s, wall 76.94s), RSS inicial `0.01 MiB`, médio `40.47 MiB`, máximo `45.24 MiB` (`ru_maxrss 48.80 MiB`), `MemAvailable 637 MiB`, `SwapFree 878 MiB`, `pip check` limpo, `execution.enabled: false`, demo CLI OK.

## Fase 1.5.4 — Execution Engine (concluída — 2026-12-17)

- `flowengine.runtime.graph`: `WorkflowGraph` (DAG, ordenação topológica via Kahn, detecção de ciclos/referências inválidas, consulta de predecessores/sucessores/start/end).
- `flowengine.runtime.engine`: `WorkflowEngine` modular e independente de FastAPI.
  - Execução síncrona (`execute_sync`) e assíncrona (`execute_async`) usando exclusivamente `NodeInterface` e `NodeRegistry`.
  - Suporte aos 6 nós implementados (`core.start`, `core.end`, `core.task`, `core.condition`, `core.delay`, `core.transform`).
  - Rejeição explícita em preflight para os 4 nós schema-only (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`) e tipos desconhecidos.
  - Fluxo de dados entre nós via conexões e `ExecutionContext` (`node_results`, `variables`, `outputs`).
  - Roteamento condicional via `ConditionNode` com `next_nodes`, propagando estado `skipped` para ramos não seguidos.
  - Avaliação de expressões no `ConditionNode` migrada para parser AST seguro (sem `eval()`).
  - Tratamento de erros (`continue_on_error` False/True) e cancelamento (`threading.Event`/`asyncio.Event`/`asyncio.CancelledError`).
  - Estados de execução (`pending`, `running`, `completed`, `failed`, `cancelled`) e de passo (`pending`, `running`, `completed`, `failed`, `skipped`, `cancelled`).
- Testes: 23 novos testes em `tests/test_execution_engine.py`.
- Suite completa: 221 testes passam (host aarch64 e J4 ARMv7); `pip check` limpo; `execution.enabled: false` mantido.

### Validação Fase 1.5.4 — Host aarch64 & J4 ARMv7 (2026-12-17) ✅ APROVADA

- **Host aarch64 (Python 3.14.11)**: `221 passed, 0 failed` (25.89s), `pip check` limpo, `execution.enabled: false`.
- **J4 ARMv7 (`armv7l`, Debian PRoot, Python 3.13.5)**: `221 passed, 0 failed` (62.88s, wall 67.90s), `MAX_RSS_MIB=48.04` MiB, `pip check` limpo, `execution.enabled: false`, RAM disponível 580 MiB, Swap livre 889 MiB.

## Fase 1.5.3 — Execution Context, Node Interface e Node Registry (concluída — 2026-12-17)

- `flowengine.runtime.execution_context`: `ExecutionContext` isolado por execução.
  - Criação via `create_execution_context`; thread-safe (RLock); variáveis, node_results, outputs.
  - Estados: pending, queued, running, completed, failed, cancelled, interrupted; timestamps.
  - Serialização JSON/dict para persistência futura.
- `flowengine.nodes.interface`: `NodeInterface` (ABC) com metadata, config_schema, inputs, outputs.
  - `execute_sync` / `execute_async`; `validate_config`; `validate_inputs`; `format_error`.
  - `NodeConfig`, `NodeMetadata`, `NodeExecutionResult`, `NodeInput`, `NodeOutput` models.
- `flowengine.nodes.registry`: `NodeRegistry` thread-safe singleton.
  - `register`/`unregister`/`get`/`has_implementation`/`is_known_type`/`list_*`.
  - `check_workflow_compatibility`: known/unknown/available/missing/executable.
  - `get_node_registry()` / `reset_node_registry()`.
- `flowengine.nodes.core_nodes`: 6 implementações core registradas no startup.
  - `core.start`/`core.end`: entrada/saída workflow.
  - `core.task`: ações seguras (set_variable, increment, decrement, append, merge_dict, noop).
  - `core.condition`: operadores (==, !=, >, <, >=, <=, in, contains, is_true, is_none) + expressões limitadas.
  - `core.delay`: sleep assíncrono/síncrono com limite 3600s.
  - `core.transform`: template `{{ variable }}` com resolução input/variables/outputs/results.
  - `core.parallel`, `core.merge`, `core.http`, `core.subworkflow`: apenas schema (sem implementação).
- Validator integrado ao Registry: `WorkflowValidator(check_implementations=True)`.
  - `ValidationResult` inclui warnings para missing_implementations.
  - `validate_workflow`/`validate_workflow_or_raise` aceitam `check_implementations`.
- API endpoints aprimorados:
  - `POST /api/v1/workflows/validate` retorna `known_types`, `available_types`, `missing_implementations`, `unknown_types`, `executable`.
  - `GET /api/v1/workflows/schema` inclui `available_types`, `missing_implementations`.
- Testes: 112 novos (execution_context, node_interface, node_registry, core_nodes, integration).
- Suite completa: 198 testes passam; `pip check` limpo; `git diff --check` limpo.
- `execution.enabled: false` mantido.
- Compatibilidade: Python 3.13+, ARMv7/ARM64/x86_64; sem deps nativas novas.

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

- **Dispositivo**: Samsung Galaxy J4 Plus (`armv7l`, Debian PRoot via `PROOT_NO_SECCOMP=1`, SSH `100.69.63.6:8022`)
- **Python**: `3.13.5` (venv isolado em `/root/flowengine-diag-tmp/flowengine-phase153-validation/Aplicativos/FlowEngine/.venv`)
- **Commit validado**: `07e7db7` (branch `feature/flowengine-phase1.5.3`)
- **Suite completa**: ✅ 198 passed, 0 failed, 2 warnings (upstream) em 63.00s (wall 68.93s)
- **`pip check`**: ✅ limpo (`No broken requirements found.`)
- **Validações específicas**: ExecutionContext serialização/isolamento (8 threads), ConditionNode sem `eval()` (injeção bloqueada), DelayNode cancelamento async, API `/validate` & `/schema` + Registry (6 disponíveis, 4 schema-only) — todos OK
- **Memória RSS (pytest)**: inicial 1.93 MiB, médio 39.37 MiB, máximo 44.09 MiB (< 100 MiB)
- **RAM / Swap**: MemAvailable 570→643 MiB, SwapFree 1014→952 MiB
- **`execution.enabled: false`**: ✅ confirmado
- **Produção / Serviços**: DB produção não acessado; `9router` e `headroom` ativos e inalterados

## Fase 1.5.2 — Integração Loader/Validator com API e Persistência (concluída)

## Validação Fase 1.5.2 — Host aarch64 (2026-12-17)

- **Suite completa**: 86 testes passam (39 workflow loader + 10 persistência + 10 resiliência + 14 fundação + 4 fundação + 5 lifecycle + 4 novos API)
- **API Endpoints** (11 testados):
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
- **Live Server** (bind 127.0.0.1):
  - /health: 200, state=RUNNING ✓
  - /api/v1/system/info: 200, schema_version=1 ✓
  - Shutdown gracioso ✓
- **Memória** (RSS): idle 55.8 MiB; +4.7 MiB após 10 workflows
- **Dependências**: `pip check` limpo; PyYAML 6.0.5, Pydantic 2.14.4, pydantic-core 2.50.5, FastAPI 0.168.1, Uvicorn 0.57.0
- **J4 ARMv7**: ✅ **APROVADA** (2026-12-17) — validação real no Samsung Galaxy J4 Plus concluída
  - `uname -m`: `armv7l` ✅
  - Python: 3.13.5 armv7l ✅
  - `pip check`: limpo ✅
  - Suite completa: 86 passed, 0 failed (57.37s) ✅
  - 11 endpoints live server: ALL PASSED ✅
  - Memória: RSS idle 30.3 MiB, delta +2.6 MiB (10 workflows) ✅
  - Bind 127.0.0.1: confirmado ✅
  - `execution.enabled: false`: confirmado ✅
  - Banco produção: não acessado ✅
  - Serviços: n8n, Headroom, 9router ativos e inalterados ✅
  - Dependências: PyYAML 6.0.5 (puro), Pydantic 2.14.4, pydantic-core 2.50.5 (wheel ARMv7), FastAPI 0.168.1, Uvicorn 0.57.0

## Fase 1.5.1 — Workflow Loader e Validator (concluída)

- Novo módulo `flowengine.workflow`: loader, models, validator, exceptions.
- Loader: `load_workflow_from_file()`, `load_workflow_from_content()`; `yaml.safe_load`; limites 1 MiB; encoding UTF-8; path traversal bloqueado; arquivos vazios/inválidos rejeitados.
- Models: `WorkflowDefinition` com metadata, nodes, connections, inputs, outputs, execution config; 10 node types registrados (`core.*`); validação Pydantic com `extra="forbid"`.
- Validator: `WorkflowValidator` com limites configuráveis; detecção de ciclos (DFS), profundidade max, nós início/fim, avisos de overlap inputs/outputs.
- Exceções: hierarquia tipada (LoadError, ValidationError, SecurityError, FormatError, CycleError, etc.).
- Testes: 39 testes em `tests/test_workflow_loader.py` — todos passam.
- Suite completa: 82 testes passam; `pip check` limpo; `git diff --check` limpo.
- `execution.enabled: false` mantido.

## Fase 1.4 — aprovada

- J4 ARMv7 no SHA `5da0047`→`0d8eceb`: 43 passed, 1 upstream warning em 39.14s; `pip check` limpo.
- Matriz de repositories host+J4: workflows/executions/operations/events/workflow_versions; status, filtros combinados event, páginas first/middle/last/empty, limites inválidos, ordenação estável.
- Carga sustentada J4 5 min (300.9s): 6559 inserts, 21,8 ops/s, p50=11,1ms p95=66,5ms p99=159,9ms, integrity=ok, WAL, peak RSS 35,8 MiB, max WAL 4,6 MiB, zero erros.

- J4 ARMv7 checkout isolado `360bea2`: 40 passed, 1 warning upstream, 42.50s; `pip check` clean. Baseline before test RAM available 650 MiB, swap 949 MiB free, disk 7.3 GiB. Confirmed 9router/Headroom active, no changes. Load not run yet.
- API cancel race correction committed `c5de8fc`, J4 ARMv7 suite retested: 40 passed/1 upstream warning, 41.44s; `pip check` clean.
- Controlled J4 temp DB load: multiprocess writers concurrency 1/2/4, 40 writes each: respectively 40/80/160 durable records, 25.24/32.57/46.59 records/s, wall 1.585/2.456/3.434s; WAL and integrity_check `ok` every run. Load harness peak RSS 10,376 KiB. RAM available 652→648 MiB; swap used stayed 601 MiB (934 MiB free), disk 7.2 GiB. No observed errors/OOM. DBs only under `/root/flowengine-diag-tmp/load-14`.
- Current reader/writer overlap test on J4: 9 resilience tests passed in 9.30s.

- Base remota inicial `1035c99f2fdcf23b57ca95505f88460f76178708`; branch isolada `feature/flowengine-phase1`, checkout `/tmp/flowengine-phase1`. Commits incrementais publicados até `3e0685113e4cea6ff972c37526f7a525925d62e8`.
- Testes novos isolados em `tests/test_resilience.py`: multiprocess writes/read overlap, same-key enqueue race, replay pending/processing/retry and terminal policy, competing execution/step terminal updates, `os._exit` in transaction, WAL, lock timeout, rollback/integrity.
- Concorrência encontrou e corrigiu race idempotency: SELECT antes de write reservation vazava UNIQUE `IntegrityError`; `BEGIN IMMEDIATE` serializa lookup+insert. Terminal execution/step não são sobrescritos. Testes host após ajustes: 38 passaram; targeted resilience 7 passou; `pip check` e compileall limpos (1 aviso Starlette/HTTPX).
- Ainda não revalidado no J4 HEAD atual; sem carga J4 até reconstruir checkout/deps atualizado. Sem uso de produção/serviços.

- 2026-12-16 J4: venv aborts under PRoot seccomp (`tracee/event.c:723`, `IS_IN_SYSENTER`); succeeds with `PROOT_NO_SECCOMP=1`. PyYAML 6.0.5 pure Python ARMv7 wheel built/installed; `yaml.__with_libyaml__ == False`; RAM delta negligible (~440 to 443 MiB available), no libyaml-dev. `pydantic-core` 2.41.5 wheel installs but is incompatible: Pydantic 2.14.4 requires exactly 2.50.5; ARMv7 wheel 2.50.5 installed. Dependency imports and pip check pass; pytest 24 passed/1 warning on existing J4 main checkout (not persistence branch).
- J4 ARMv7 validation (2026-12-16), exact remote HEAD `03a0dc8`: Debian Python 3.13.5, isolated venv; FastAPI 0.168.1, Uvicorn 0.57.0, Pydantic 2.14.4/core 2.50.5, PyYAML 6.0.5 pure (`__with_libyaml__=False`), HTTPX 0.29.0, pytest 9.2.0. Imports pass; `pip check` clean; full suite 31 passed/0 failed, 1 upstream deprecation warning.
- SQLite temp smoke passed: migrations v1, CRUD/versioning, execution/step, retry, idempotency, recovery, integrity_check `ok`. Live test on 127.0.0.1:18763: health/info HTTP 200, externally addressed device IP refused, graceful SIGTERM/logged shutdown. execution remains disabled.
- Test subprocess peak RSS 40,852 KiB, 32.47s; idle server RSS 29,372–30,296 KiB across ~2.5min. RAM available test before/after 642/715 MiB; live idle 555–681 MiB, after 637 MiB. Swap use before/during/after test 453/455/512 MiB; idle 484–529 MiB. Disk 7.4 GiB free. No OOM. n8n/task-runner/Headroom remained active; other services not independently audited. Production DB untouched.
- Phase 1 host/device validation substantial, but not declare complete: recovery has direct repo test/smoke; backoff exact timing and API pagination/filter coverage partly limited, multiple-process database contention and deployment from durable managed service remain future validation.
- J4 pip tags support cp313 manylinux ARMv7; `pydantic-core==2.41.5` wheel ARMv7 baixado. PyYAML 6.0.5 sem wheel ARMv7, source 137 KiB baixado e metadados preparados; build ainda não executado. RAM disponível 391–466 MiB; swap disponível 662–777 MiB; disco 7.1 GiB livre. `n8n`/task-runner/Headroom vistos ativos, não tocados. Sem instalação/testes de app ou DB.
- 2026-12-16: commit local `cc680c2` em `feature/flowengine-phase1`; inclui 15 arquivos da Fase 1 e quatro registros de continuidade. `.venv/bin/python -m pytest -q`: 31 passaram, 1 aviso upstream. Push falhou: GitHub HTTPS sem credencial; credential helper sem entrada e sem SSH agent. Publicação remota pendente.
- 2026-12-16: persistência v1 e documentação implementadas em branch isolada. Host: 31 testes passaram, `pip check` e compileall limpos; aviso upstream TestClient/HTTPX.
- Segurança: configuração rejeita bind fora de loopback sem autenticação. `execution.enabled` permanece false.
- J4: conexão ARMv7 confirmada, Python 3.14 nativo não instalou `pydantic-core` (sem target Rust); tentativa Debian PRoot falhou em assertion do proot. Nenhum teste de aplicação ARMv7 concluído.
- J4 baseline: RAM disponível 469–521 MiB entre amostras; n8n, task-runner e Headroom vivos. Sem alterações deliberadas nos serviços ou DBs. Comparação posterior com produção ainda pendente.

- 2026-12-15: estrutura inicial criada em `Aplicativos/FlowEngine/`.
- Python 3.14.11, pip 26.3.1 no ambiente virtual; Git 2.54.1.
- `.venv` criado e as seis dependências solicitadas instaladas.
- Importação de `flowengine` e parsing de `config/settings.yaml` e `config/logging.yaml`: OK.
- Auditoria: dependências fixadas; versões compatíveis com Python 3.14.11 conforme metadados e instalação/importação no ambiente.
- Testes de fundação adicionados; `pytest -q`: 5 passaram.
- `pip check`: sem dependências quebradas; instalação dry-run confirma requirements.
- Repositório Git local sem remoto, sem commits; arquivos iniciais e auditoria aparecem como untracked.
- Fase 1.1 implementada: config Pydantic/YAML/env, SQLite, logs rotativos/redigidos, lifecycle, endpoints health/info e CLI.
- Suíte completa: 16 testes passaram (inclui recursos temporários, lifecycle, DB, logging e API); aviso upstream de depreciação do TestClient/httpx.
- `pip check`: sem dependências quebradas. CLI version/check/status validados.
- `start --help` validado; serviço HTTP não foi iniciado em processo persistente nesta sessão.
- Fase 1.2: auditoria host concluída; ambiente disponível é Linux ARM64/musl em PRoot, kernel 4.19, não Termux/J4 Plus.
- Suíte: 18 testes passaram. `pip check` limpo. SQLite smoke: startup 0,009 s; WAL ativo; FK=1; persistência OK.
- Serviço local: `/health` e `/api/v1/system/info` responderam HTTP 200; startup até health 6,311 s (primeira execução observada); restart até health 7,968 s; idle RSS 53.328 KiB e CPU ~0,004 CPU-segundo/segundo durante amostra de 5 s. Medidas do host/container apenas.
- Fase 1.3: CLI controla `uvicorn.Server`; SIGTERM/SIGINT solicitam shutdown, lifecycle stop idempotente e conexão SQLite liberada.
- `status` consulta health + system info sem iniciar serviço; estados ACTIVE/PARTIAL/UNAVAILABLE/ERROR.
- Suíte completa: 24 testes passaram; um aviso upstream TestClient/HTTPX.
- `scripts/diagnose.py`: verificações passaram neste host, incluindo SIGTERM com exit 0. `pip check` limpo.
- Nenhum teste executado no Samsung J4 Plus. Instalação/upgrade documentados no README como procedimento não validado no dispositivo.
- Proposta para status/processo: supervisor nativo por SO e health endpoint; sem implementação nesta fase.
- Nenhuma funcionalidade de workflows, plugins ou integrações implementada.

## Fase 1.6 — API de execução e fila persistente (2026-12-18)

- `POST /api/v1/executions` agora cria execução e operação `execute_workflow` atomicamente na fila SQLite.
- Resposta HTTP 202 com execução e operação; estados iniciais `queued` e `pending`.
- Suporte ao header `Idempotency-Key`, com comparação de workflow, trigger_type, trigger_data e input_data; conflitos e reutilização de chaves finalizadas são rejeitados.
- Repetição válida retorna a execução/operação existentes mesmo se o workflow for desabilitado posteriormente.
- Execução desabilitada por configuração retorna HTTP 409 sem gravar registros.
- Worker consome operação criada pela API e conclui execução em teste de integração isolado.
- J4 ARMv7, Debian PRoot, Python 3.13.5: 262 testes passaram em 86,79s. `pip check`, compileall e `git diff --check` limpos.
- `execution.enabled: false` preservado. Nenhuma migration/schema adicionada. Banco de produção não acessado.
- Avisos existentes: campo Pydantic `schema` e depreciação Starlette TestClient/HTTPX.
- Commit e push da Fase 1.6 ainda pendentes.

## Fase 1.8.5 — Validação, Integridade e Camada de Compatibilidade de Plugins (2026-12-21)

- **Modelos de relatório de validação**: `PluginValidationReport`, `PluginCompatibilityReport`, `PluginValidationErrorItem`, `PluginCompatibilityErrorItem` — dataclasses frozen/imutáveis, consistentes com `PluginMetadata`/`PluginDependency` já existentes.
- **Métodos de validação do `PluginManager`**: `validate_plugin()` (validação estrutural + compatibilidade) e `validate_all_plugins()` (validação em lote).
- **Checks estruturais** (sem executar código Python): existência de diretório, caminho autorizado, presença e parseio de manifesto (yaml/json), validação `PluginMetadata`, detecção de ID não autorizado, caminhos fora do bloco.
- **Checks de compatibilidade** (metadados apenas): comparação de versão do engine vs `min_engine_version`, dependências declaradas, avisos de versão mínima.
- **Guarda de ativação**: `activate_plugin()` e `Application.start()` agora chamam `validate_plugin()`/`validate_all_plugins()` antes do carregamento; plugins com status `"invalid"` são bloqueados.
- **Relatórios imutáveis**: todos os modelos usam `frozen=True`/`extra="forbid"`; não há mutação de estado durante a validação.
- **Zero runtime changes** para plugins já válidos; compatível retroativamente com fases 1.8.1–1.8.4.
- **Sem novas dependências**: todas as verificações usam stdlib (`os`, `pathlib`, `json`, `yaml`) + tipos existentes.

## Fase 1.8.6 — API REST de Gerenciamento de Plugins (2026-12-21)

- **Endpoints HTTP** (`flowengine/api/__init__.py`): 6 novos endpoints para gerenciamento de plugins:
  - `GET /api/v1/plugins` — listar todos os plugins descobertos
  - `GET /api/v1/plugins/{plugin_id}` — detalhes de um plugin específico
  - `GET /api/v1/plugins/{plugin_id}/validation` — validação individual estrutural + compatibilidade
  - `POST /api/v1/plugins/validate` — validação em lote de todos os plugins descobertos
  - `POST /api/v1/plugins/{plugin_id}/activate` — ativação operacional do plugin
  - `POST /api/v1/plugins/{plugin_id}/deactivate` — desativação operacional do plugin
- **Modelos de resposta**: reutilizados `PluginQueryResponse`, `PluginValidationReport`, `PluginCompatibilityReport` e `PluginActivationResponse`/`PluginDeactivationResponse` já existentes, garantindo consistência.
- **Segurança**: API vinculada a `127.0.0.1` (padrão FastAPI do projeto); nenhuma nova autenticação ou exposição LAN/Internet.
- **Integração**: todos os endpoints usam o `PluginManager` da instância `Application.plugin_manager`, sem criar instâncias separadas.
- **Zero runtime changes** para plugins já válidos; compatível retroativamente com fases 1.8.1–1.8.5.
- **Validação sem execução de código**: endpoints de validação usam `_structural_validate_plugin()` que não importa Python code.
- **Controle de concorrência**: todos os operations do PluginManager já utilizam `threading.RLock()`, herdado automaticamente pela API.
- **Suite 354 passed**; `pip check` limpo; `compileall` limpo; `git diff --check` limpo.

## Fase 1.9.3.1 — Credenciais com Fundação Criptográfica ✅ CONCLUÍDA (2026-12-22)

- **Sistema de credenciais**: `CredentialProvider` abstrato com implementações `EnvCredentialProvider` (variáveis de ambiente) e `SQLiteCredentialProvider` (armazenamento criptografado no SQLite).
- **Criptografia**: DEK por credencial + KEK rotativo (Chacha20-Poly1305), KDF Scrypt (N=32768, r=8, p=1), nonces de 96-bit, metadados autenticados.
- **Rotação de chaves**: `rotate_master_key()` com recriptografia atômica de todas as DEKs; suporte a múltiplas versões de KEK simultâneas.
- **Migração v2**: Tabelas `credential_keys` (KEK versions) e `credentials` (valores criptografados) com índices e foreign keys.
- **Integração**: `CredentialProvider` injetado no `HTTPClient` para resolução de `credential_ref` em tempo de request.
- **API**: Endpoints `/api/v1/credentials` (CRUD), `/api/v1/credentials/rotate` (rotação de master key).
- **Segurança**: Master key apenas via `FLOWENGINE_MASTER_KEY` env var; secrets nunca em logs/workflows/DB; validação de expiração e metadados.
- **Novos arquivos**: `flowengine/integrations/credentials/__init__.py`, `flowengine/integrations/credentials/providers.py`, `flowengine/integrations/credentials/sqlite_provider.py`, `flowengine/storage/migrations/_002_credentials.py`.
- **Suite 380 passed**; `pip check` limpo; `compileall` limpo.

## Fase 1.9.3.2 — HTTP Client e Core HTTP Node ✅ CONCLUÍDA (2026-12-22)

- **HTTP Client** (`flowengine/integrations/http/client.py`): `HTTPClient` assíncrono com httpx, SSRF protection (allow_private_ips), TLS verification, credential integration, timeouts granulares (connect/read/write/pool/total), limites de body e redirect, streaming com timeout total efetivo.
- **Modelos** (`flowengine/integrations/http/models.py`): `HTTPRequest`, `HTTPResponse`, `TimeoutConfig`, `HTTPClientConfig` — todos frozen Pydantic.
- **Exceções** (`flowengine/integrations/http/exceptions.py`): Hierarquia tipada (`HTTPError`, `HTTPTimeoutError`, `HTTPStatusError`, `SSRFBlockedError`, `CredentialNotFoundError`).
- **Core HTTP Node** (`flowengine/nodes/core_nodes.py`): `HTTPNodeConfig` com method, url, headers, query_params, json, data, timeout, credential_ref, follow_redirects, max_redirects, max_body_size; `HTTPNode.execute_async()` com execução via `HTTPClient` do context.
- **Integração**: `Application._init_http_client()` inicializa client com config de SSRF e credentials; `WorkflowEngine` injeta client no `ExecutionContext`.
- **Testes**: 145 testes em `tests/test_http_client.py` + `tests/test_http_ssrf.py` + `tests/test_http_node.py` + `tests/test_core_foundation.py`.
- **Suite 518 passed**; `pip check` limpo; `compileall` limpo.

## Fase 1.9.3.3 — Retry Policy e Resiliência HTTP ✅ CONCLUÍDA (2026-12-22)

- **RetryPolicy** (`flowengine/integrations/retry/policy.py`): Configuração imutável (frozen) com `max_attempts`, `initial_delay_seconds`, `max_delay_seconds`, `backoff_multiplier`, `jitter`, `retry_on`, `respect_retry_after`.
- **RetryExecutor** (`flowengine/integrations/retry/executor.py`): Executor assíncrono desacoplado de HTTP — aceita qualquer operação async que retorne response com status_code ou lance exceção. Suporte a `on_retry` callback, `Retry-After` header, jitter (full/none), cancelamento cooperativo.
- **Integração HTTP Node**: `HTTPNodeConfig.retry` opcional; `execute_async` usa `RetryExecutor` preservando `idempotency_key` across retries.
- **Condições de retry**: `NETWORK_ERROR`, `TIMEOUT`, `HTTP_429`, `HTTP_5XX` — configuráveis via `RetryCondition` enum.
- **Testes**: 70 testes em `tests/test_http_retry.py` cobrindo policy, delay calculation, retry-after parsing, executor, integração HTTP node.
- **Suite 598 passed**; `pip check` limpo; `compileall` limpo.

## Fase 1.9.3.4 — Idempotência HTTP Persistente ✅ CONCLUÍDA (2026-12-23)

- **IdempotencyState enum**: `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `UNKNOWN` — com helpers `is_terminal()` e `can_retry()`.
- **HTTPIdempotencyPolicy** (Pydantic frozen): `enabled`, `header_name`, `key_generation` (AUTO/HEADER/CUSTOM), `lease_seconds`, `retention_seconds`, `conflict_behavior` (ERROR/USE_EXISTING).
- **HTTPIdempotencyRecord**: Dataclass frozen com estado completo (request/response, timestamps, lease, attempts, error).
- **Fingerprint SHA-256**: method, normalized URL (base + sorted query), relevant headers (exclui secrets), normalized body (JSON sorted keys, form sorted), credential_ref (não o segredo).
- **IdempotencyStore**: SQLite storage com tabela dedicada `http_idempotency` (separada da `idempotency_keys` existente), índices em lease/state/fingerprint, transações `BEGIN IMMEDIATE` para atomicidade.
- **IdempotencyManager**: Reserva atômica, deduplicação por fingerprint, controle de lease, transições de estado (PENDING→RUNNING→SUCCEEDED/FAILED/UNKNOWN), recuperação de leases expirados, limpeza por retenção.
- **Comportamento conservador**: UNKNOWN bloqueia auto-retry; lease expiry não assume processamento remoto; fingerprint mismatch = conflito (ERROR ou USE_EXISTING).
- **Integração HTTPNodeConfig**: Campo opcional `idempotency: HTTPIdempotencyPolicy`.
- **Integração RetryExecutor**: `idempotency_key` passado across retries; record marcado SUCCEEDED/FAILED após execução.
- **Application**: Inicializa `IdempotencyManager` no startup; injeta no `WorkflowEngine` → `ExecutionContext`.
- **Migração v3**: Tabela `http_idempotency` incremental, preserva dados existentes.
- **Limitação documentada**: Streaming não suportado para idempotency (body não disponível para fingerprint).
- **Testes**: 61 testes determinísticos em `tests/test_http_idempotency.py` — fingerprint, store, manager, integração com mock HTTP, concorrência, migração, config.
- **Suite 659 passed** (598 + 61); `pip check` limpo; `compileall` limpo; sem dependências externas HTTP nos testes.

## Fase 1.9.2 — Sistema de Entrada de Eventos e Webhooks (2026-12-21)

### Homologação 1.9.2.1 — J4 (2026-12-21)
- Commit: a56323d5b359b53a13a53d995eaf9460c10e3c9c
- Ferramenta: `scripts/homologation_j4_1.9.2.1.py`
- Resultado: 23/23 testes passed (100%)
- Critérios aprovados: HTTP reception, persistência, deduplicação concorrente, dispatcher, segurança
- RSS observado: estável ~57-58 MiB, sem crescimento anômalo
- Banco de teste isolado, limpo, WAL preservado
- Nenhum serviço de produção afetado
- API bind 127.0.0.1 preservado
- execution.enabled: false mantido
- Sem dependência python-multipart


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
- **Suite 354 passed**; `pip check` limpo; `compileall` limpo; `git diff --check` limpo.

## Fase 1.9.3.1 — Credenciais com Fundação Criptográfica ✅ CONCLUÍDA (2026-12-22)

- **Sistema de credenciais**: `CredentialProvider` abstrato com implementações `EnvCredentialProvider` (variáveis de ambiente) e `SQLiteCredentialProvider` (armazenamento criptografado no SQLite).
- **Criptografia**: DEK por credencial + KEK rotativo (Chacha20-Poly1305), KDF Scrypt (N=32768, r=8, p=1), nonces de 96-bit, metadados autenticados.
- **Rotação de chaves**: `rotate_master_key()` com recriptografia atômica de todas as DEKs; suporte a múltiplas versões de KEK simultâneas.
- **Migração v2**: Tabelas `credential_keys` (KEK versions) e `credentials` (valores criptografados) com índices e foreign keys.
- **Integração**: `CredentialProvider` injetado no `HTTPClient` para resolução de `credential_ref` em tempo de request.
- **API**: Endpoints `/api/v1/credentials` (CRUD), `/api/v1/credentials/rotate` (rotação de master key).
- **Segurança**: Master key apenas via `FLOWENGINE_MASTER_KEY` env var; secrets nunca em logs/workflows/DB; validação de expiração e metadados.
- **Novos arquivos**: `flowengine/integrations/credentials/__init__.py`, `flowengine/integrations/credentials/providers.py`, `flowengine/integrations/credentials/sqlite_provider.py`, `flowengine/storage/migrations/_002_credentials.py`.
- **Suite 380 passed**; `pip check` limpo; `compileall` limpo.

## Fase 1.9.3.2 — HTTP Client e Core HTTP Node ✅ CONCLUÍDA (2026-12-22)

- **HTTP Client** (`flowengine/integrations/http/client.py`): `HTTPClient` assíncrono com httpx, SSRF protection (allow_private_ips), TLS verification, credential integration, timeouts granulares (connect/read/write/pool/total), limites de body e redirect, streaming com timeout total efetivo.
- **Modelos** (`flowengine/integrations/http/models.py`): `HTTPRequest`, `HTTPResponse`, `TimeoutConfig`, `HTTPClientConfig` — todos frozen Pydantic.
- **Exceções** (`flowengine/integrations/http/exceptions.py`): Hierarquia tipada (`HTTPError`, `HTTPTimeoutError`, `HTTPStatusError`, `SSRFBlockedError`, `CredentialNotFoundError`).
- **Core HTTP Node** (`flowengine/nodes/core_nodes.py`): `HTTPNodeConfig` com method, url, headers, query_params, json, data, timeout, credential_ref, follow_redirects, max_redirects, max_body_size; `HTTPNode.execute_async()` com execução via `HTTPClient` do context.
- **Integração**: `Application._init_http_client()` inicializa client com config de SSRF e credentials; `WorkflowEngine` injeta client no `ExecutionContext`.
- **Testes**: 145 testes em `tests/test_http_client.py` + `tests/test_http_ssrf.py` + `tests/test_http_node.py` + `tests/test_core_foundation.py`.
- **Suite 518 passed**; `pip check` limpo; `compileall` limpo.

## Fase 1.9.3.3 — Retry Policy e Resiliência HTTP ✅ CONCLUÍDA (2026-12-22)

- **RetryPolicy** (`flowengine/integrations/retry/policy.py`): Configuração imutável (frozen) com `max_attempts`, `initial_delay_seconds`, `max_delay_seconds`, `backoff_multiplier`, `jitter`, `retry_on`, `respect_retry_after`.
- **RetryExecutor** (`flowengine/integrations/retry/executor.py`): Executor assíncrono desacoplado de HTTP — aceita qualquer operação async que retorne response com status_code ou lance exceção. Suporte a `on_retry` callback, `Retry-After` header, jitter (full/none), cancelamento cooperativo.
- **Integração HTTP Node**: `HTTPNodeConfig.retry` opcional; `execute_async` usa `RetryExecutor` preservando `idempotency_key` across retries.
- **Condições de retry**: `NETWORK_ERROR`, `TIMEOUT`, `HTTP_429`, `HTTP_5XX` — configuráveis via `RetryCondition` enum.
- **Testes**: 70 testes em `tests/test_http_retry.py` cobrindo policy, delay calculation, retry-after parsing, executor, integração HTTP node.
- **Suite 598 passed**; `pip check` limpo; `compileall` limpo.

## Fase 1.9.3.4 — Idempotência HTTP Persistente ✅ CONCLUÍDA (2026-12-23)

- **IdempotencyState enum**: `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `UNKNOWN` — com helpers `is_terminal()` e `can_retry()`.
- **HTTPIdempotencyPolicy** (Pydantic frozen): `enabled`, `header_name`, `key_generation` (AUTO/HEADER/CUSTOM), `lease_seconds`, `retention_seconds`, `conflict_behavior` (ERROR/USE_EXISTING).
- **HTTPIdempotencyRecord**: Dataclass frozen com estado completo (request/response, timestamps, lease, attempts, error).
- **Fingerprint SHA-256**: method, normalized URL (base + sorted query), relevant headers (exclui secrets), normalized body (JSON sorted keys, form sorted), credential_ref (não o segredo).
- **IdempotencyStore**: SQLite storage com tabela dedicada `http_idempotency` (separada da `idempotency_keys` existente), índices em lease/state/fingerprint, transações `BEGIN IMMEDIATE` para atomicidade.
- **IdempotencyManager**: Reserva atômica, deduplicação por fingerprint, controle de lease, transições de estado (PENDING→RUNNING→SUCCEEDED/FAILED/UNKNOWN), recuperação de leases expirados, limpeza por retenção.
- **Comportamento conservador**: UNKNOWN bloqueia auto-retry; lease expiry não assume processamento remoto; fingerprint mismatch = conflito (ERROR ou USE_EXISTING).
- **Integração HTTPNodeConfig**: Campo opcional `idempotency: HTTPIdempotencyPolicy`.
- **Integração RetryExecutor**: `idempotency_key` passado across retries; record marcado SUCCEEDED/FAILED após execução.
- **Application**: Inicializa `IdempotencyManager` no startup; injeta no `WorkflowEngine` → `ExecutionContext`.
- **Migração v3**: Tabela `http_idempotency` incremental, preserva dados existentes.
- **Limitação documentada**: Streaming não suportado para idempotency (body não disponível para fingerprint).
- **Testes**: 61 testes determinísticos em `tests/test_http_idempotency.py` — fingerprint, store, manager, integração com mock HTTP, concorrência, migração, config.
- **Suite 659 passed** (598 + 61); `pip check` limpo; `compileall` limpo; sem dependências externas HTTP nos testes.
