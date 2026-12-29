## 2026-12-29 — Ambiente Oficial de Validação Redmi Note 11 e Tratamento de Warnings (Fase 1.9.4.2 Manutenção)

- **Ambiente oficial único**: Redmi Note 11 (aarch64, Android 13), Termux + Debian proot-distro, Python 3.13.5 no venv `/root/flowenv` (chroot Debian). **Não usar `.venv` local no repositório** — o venv `/root/flowenv` é o ambiente de referência para execução de testes e validação no dispositivo. Documentado em STATUS.md, PENDENCIAS.md, ROADMAP.md, README.md.
- **Acesso SSH autônomo**: alias `redmi-auto` (chave `id_ed25519_redmi_auto`, sem passphrase, socket não necessário).
- **Limpeza do repositório**: `.venv` removido integralmente — era residual, gitignored, untracked e symlink quebrado.
- **Warnings pytest (4 originais → 1 resolvido, 3 preservados por decisão)**:

| # | Warning | Arquivo/Linha | Decisão |
|---|---------|---------------|---------|
| 1 | `PytestDeprecationWarning` asyncio loop scope | `pyproject.toml:31` | **RESOLVIDO**: adicionado `asyncio_default_fixture_loop_scope = "function"` |
| 2 | `StarletteDeprecationWarning` httpx/TestClient | `fastapi/testclient.py:1` | **EXTERNO**: dependência starlette/fastapi; sem correção sem atualizar deps |
| 3 | `UserWarning` campo `json` shadow `BaseModel` | `flowengine/integrations/http/models.py:22` | **CONTRATO**: campo `json` intencional (semântica HTTP request body) |
| 4 | `UserWarning` campo `json` shadow `NodeConfig` | `flowengine/nodes/core_nodes.py:76` | **CONTRATO**: campo `json` intencional (semântica HTTP node config) |
| 5 | `UserWarning` SCRYPT_N=16384 abaixo de produção | `flowengine/integrations/credentials/sqlite_provider.py:279` | **SEGURANÇA**: testes usam N reduzido para velocidade; produção usa 32768 |

- **Resultado Redmi**: 732 passed, 2 skipped, 3 failed (flakies ambientais PRoot Grupo C: `test_total_timeout_streaming_blocks_during_read`, `test_cancel_during_redirect_discard`, `test_server_graceful_signal_shutdown[2]`). Todos passam isoladamente. `compileall`, `pip check`, `git diff --check` limpos. Nenhuma regressão funcional.
- **Apenas `pyproject.toml` alterado** no working tree (linha 31).

# Decisões

## 2026-12-24 — Integração de Eventos WAHA com EventDispatcher e Execução Durável (Fase 1.9.4.2)

- **Associações explícitas em YAML (Opção A)**: `events.waha.associations` mapeia `event_type -> list[workflow_id]` com validação estrita no startup (proibindo `*`, `?`, `all`, strings vazias e duplicatas) e exigência de restart para aplicar mudanças, evitando roteamento implícito/catch-all ou API/UI administrativa prematura.
- **Reuso de `pending_operations` com Migration v6 (`execution_id` nullable)**: Em vez de criar uma segunda fila para eventos ou linhas sintéticas em `executions`, `pending_operations.execution_id` tornou-se anulável no schema v6 para suportar `operation_type="dispatch_event"`, reaproveitando leases, backoff, recovery e `WorkflowWorker`.
- **Idempotência independente em dois níveis**: Webhook enfileira `dispatch_event` com chave `evtdsp-<sha256(source, session, event_id)>` e cada associação enfileira `execute_workflow` via `create_execution_with_operation` com chave `evtwf-<sha256(source, session, event_id, workflow_id)>`, garantindo isolamento por destino e segurança sob concorrência/reentrega.
- **Respeito estrito a `execution.enabled: false`**: Quando `execution.enabled` é `false`, webhooks continuam validando, persistindo e enfileirando `dispatch_event`, porém `WorkflowWorker` e `_handle_waha_event` recusam iniciar/completar execuções de workflows.
- **Escopo por `(event_id, session)` e recovery no startup**: `EventRepositories` filtra/atualiza por `(event_id, session)` e `Application.start()` chama `reset_processing()` + `Repositories.reconcile_orphan_events()` (em lotes transacionais sob lock compartilhado) para destravar eventos `processing` órfãos e recriar operações `dispatch_event` ausentes sem reabrir operações finalizadas.
- **Persistência atômica no webhook e validação estrita no startup (Correção 1.9.4.2)**: `Repositories.persist_event_with_operation()` unifica evento, deduplicação, chave de idempotência, operação e auditoria em única transação `BEGIN IMMEDIATE` (eliminando janela entre `persist()` e `enqueue()`). `_init_event_dispatcher()` valida 100% das associações antes de registrar handlers, falhando o startup diante de workflow inexistente ou desabilitado.

## 2026-12-21 — Gerenciamento Operacional de Plugins e Proteção de Execuções (Fase 1.8.4)

- **Respostas imutáveis (`frozen=True` dataclass) nas consultas**: `list_plugins_query()` e `get_plugin_query()` retornam `PluginQueryResponse` com tuplas em vez de `PluginRecord`, garantindo que consultas nunca alterem estado nem exponham listas mutáveis internas.
- **Recusa padrão de dependentes ativos com cascata explícita**: `deactivate_plugin()` recusa a operação quando há dependentes ativos; `cascade=True` precisa ser solicitado explicitamente e desativa em ordem inversa sem afetar plugins independentes.
- **Proteção dupla para execuções em andamento**: `NodeRegistry` mantém contagem leve de uso ativo (`acquire_nodes`/`release_nodes`) atualizada por `WorkflowEngine.execute_sync`/`execute_async`, combinada com inspeção de execuções `running` no SQLite via `Application._active_nodes_from_db()`. Limitação: execuções externas que não passem por `WorkflowEngine` nem gravem `running` no mesmo SQLite não são visíveis em memória.
- **Separação entre YAML e estado operacional**: `activate_plugin()` e `deactivate_plugin()` alteram apenas o estado em memória; o arquivo YAML nunca é modificado automaticamente, garantindo retorno à configuração original no restart.

## 2026-12-21 — Integração do Plugin Manager com Application (Fase 1.8.3)

- **Plugins habilitados após `register_core_nodes()`**: `Application.start()` inicializa banco e registra nodes core antes de descobrir/carregar plugins, garantindo que plugins não sobrescrevam nodes core e que falhas isoladas de plugins não impeçam o startup do FlowEngine.
- **`plugins.enabled` independente de `execution.enabled`**: `plugins.enabled` (default `true`) controla apenas a descoberta/registro de plugins no `NodeRegistry`, enquanto `execution.enabled` (default `false`) continua bloqueando execução automática de workflows.
- **Versão padrão do `PluginManager` na `Application`**: mantido `engine_version="1.0.0"` como referência de contrato de plugins na `Application` enquanto `project.version` permanece `"0.1.0"`, evitando rejeitar plugins cujo `min_engine_version` padrão é `"1.0.0"`.

## 2026-12-20 — Plugin Manager, Descoberta Segura e Rastreamento no NodeRegistry (Fase 1.8.2)

- **Descoberta sem execução de código**: `PluginManager.discover()` lê apenas manifestos `plugin.yaml`/`plugin.json` ou identifica entrypoints (`plugin.py`, `__init__.py`, `.py`) sem chamar `importlib` durante a descoberta. Código Python só é importado em `load_plugin()`/`load_all()`.
- **Rastreamento seletivo via `_ScopedNodeRegistry`**: Em vez de alterar `NodeRegistry` para armazenar dono de cada node, `PluginManager` passa um proxy leve `_ScopedNodeRegistry` para `plugin.register(registry)`. Ele registra os tipos adicionados pelo plugin, bloqueia conflitos sem `replace=True` e permite rollback parcial e remoção seletiva em `disable_plugin()`.
- **Limites de descarregamento em Python**: `unload_plugin()` remove módulos do plugin de `sys.modules` e invalida caches de importação, mas a liberação real de memória depende do garbage collector caso referências externas ou threads permaneçam ativas.

## 2026-12-19 — Sistema de Plugins: Contratos e Metadados (Fase 1.8.1)

- **Aproveitamento do NodeRegistry existente**: Plugins registram nodes via `NodeRegistry.register()` — sem alterar o registry, sem nova camada de abstração.
- **Metadados imutáveis (frozen=True)**: `PluginMetadata` usa Pydantic `frozen=True` + `extra="forbid"` para garantir imutabilidade e rejeitar campos desconhecidos. Isso simplifica cache, serialização e evita mutação acidental.
- **Namespace obrigatório no id**: Formato `namespace/name` (ex: `com.example/my-plugin`) previne colisões e permite organização. Validado por regex no Pydantic.
- **Sem sandbox / trusted code only**: Documentação explícita no `PluginInterface` de que plugins executam no mesmo processo com acesso total. Decisão consciente por performance e simplicidade; isolamento (se necessário) virá via processos separados ou WASM no futuro.
- **Dependências declarativas apenas**: `PluginDependency` lista dependências; resolução de ordem de carregamento e verificação de versões fica para Plugin Manager (1.8.2). Não implementamos resolver de grafo agora.
- **Estados simples e explícitos**: `PluginStatus` como classe com constantes (não Enum) permite uso direto em strings/JSON sem conversão. Helpers `is_valid()` e `is_terminal()` para lógica de transição.
- **Exceções hierárquicas**: `PluginError` base + 4 especializadas permite `except PluginError` para pegar todos ou tratamento específico.
- **Escopo deliberadamente limitado**: Esta fase NÃO implementa Plugin Manager, descoberta, carregamento dinâmico, endpoints. Evita feature creep; cada fase tem entrega testável e revisável.

## 2026-12-18 — Persistência Incremental e Retomada Inteligente (Fase 1.5.6)

- **Persistência por nó sem mudança de schema**: `WorkflowEngine.execute_sync()` aceita `repo`, `attempt` e `completed_steps` opcionais (mantendo uso standalone sem SQLite nos testes de runtime). Cada nó é gravado como `running` antes da execução e finalizado imediatamente após.
- **Reconstrução de roteamento condicional na retomada**: nós `core.condition` já persistem `{"result": ..., "branch": "true"|"false"}` em `output_data`; na retomada, `execute_sync()` reconstrói `NodeExecutionResult(next_nodes=[branch])` para reativar apenas o ramo correto sem re-executar o nó condicional.
- **Cancelamento persistente em dois níveis**: `_execute_workflow()` recusa execuções já `cancelled` com `NonRetryableOperationError`, e `execute_sync()` consulta o estado no SQLite antes de cada nó para interromper execuções canceladas durante o processamento.

## 2026-12-17 — Worker Consumer, Retry, Leases e CLI (Fase 1.5.5)

- **SQLite como fonte única de verdade**: `WorkflowWorker` consome `pending_operations` diretamente via `Repositories.claim_operation` / `finish_operation` / `release_lease`, sem fila paralela em memória.
- **Classificação de erros e backoff**: `finish_operation` recebeu `backoff_multiplier` e `non_retryable`; erros estruturais/validação (`WorkflowError`, `ValueError`, `KeyError`, `NonRetryableOperationError`) falham imediatamente sem retry; falhas transitórias aplicam backoff exponencial até `max_attempts`.
- **Garantias e limites de idempotência**: reserva atômica e leases impedem processamento simultâneo local; entrega é *at-least-once* (crash entre efeito externo e `finish_operation` pode reprocessar após expiração do lease).
- **Schema v1 preservado**: passos `skipped` do `WorkflowEngine` são persistidos em `execution_steps` com status `completed` e marcador `{"skipped": true}` em `output_data`, mantendo compatibilidade integral com `CHECK` e `schema_version == 1` da Fase 1.4.
- **`execution.enabled: false` mantido**: CLI `run` e `WorkerProcess` recusam execução por padrão; usuário deve habilitar explicitamente via `FLOWENGINE_EXECUTION_ENABLED=true` ou `execution.enabled: true`.

## 2026-12-17 — Execution Engine Modular (Fase 1.5.4)

- **Motor desacoplado de FastAPI e SQLite** (`flowengine.runtime.engine`, `flowengine.runtime.graph`): `WorkflowEngine` recebe `WorkflowDefinition` e usa apenas `NodeRegistry`, `NodeInterface` e `ExecutionContext`, mantendo `execution.enabled: false` na API/configuração.
- **Ordenação topológica determinística**: `WorkflowGraph` usa algoritmo de Kahn preservando a ordem declarativa dos nós para desempate, lançando `WorkflowCycleError` em ciclos.
- **Preflight explícito para nós não implementados**: `core.parallel`, `core.merge`, `core.http` e `core.subworkflow` falham explicitamente antes da execução com mensagem clara, evitando efeitos parciais.
- **Roteamento condicional e `skipped`**: conexões com `condition` são ativadas conforme `NodeExecutionResult.next_nodes`; nós cujas arestas de entrada estão todas inativas recebem status `skipped`.
- **Remoção de `eval()` em `ConditionNode`**: `_evaluate_expression` passou a usar `ast.parse(..., mode="eval")` com whitelist estrita de nós AST (comparações, operadores booleanos e literais).

## 2026-12-17 — Execution Context, Node Interface e Node Registry (Fase 1.5.3)

**Execution Context** (`flowengine.runtime.execution_context`):
- Contexto isolado por execução (`ExecutionContext`) com thread-safe RLock para variáveis, node_results, outputs.
- Estados controlados: pending, queued, running, completed, failed, cancelled, interrupted; timestamps ISO 8601.
- Serialização JSON/dict para futura persistência em `executions`/`execution_steps`; factory `create_execution_context`.
- Não permite que uma execução altere acidentalmente o contexto de outra (isolamento por instância + lock).

**Node Interface** (`flowengine.nodes.interface`):
- `NodeInterface` (ABC) define contrato: metadata (type, name, version, category, tags), config_schema (Pydantic NodeConfig), inputs/outputs declarativos (NodeInput/NodeOutput).
- `execute_sync` obrigatório; `execute_async` opcional (default delega para sync); permite async onde necessário sem forçar.
- `validate_config` usa Pydantic `extra="forbid"`; `validate_inputs` aplica defaults; `format_error` padroniza erros.
- `NodeExecutionResult`: status (completed/failed/cancelled), output_data, error, next_nodes (para branching).

**Node Registry** (`flowengine.nodes.registry`):
- `NodeRegistry` singleton thread-safe (RLock); `register` com `replace` opcional para testes; `unregister`, `get`, `has_implementation`, `is_known_type`.
- Distinção clara: tipos declarados no schema (VALID_NODE_TYPES), tipos conhecidos (registry), tipos com implementação (registered).
- `check_workflow_compatibility` retorna: known_types, unknown_types, available_types, missing_implementations, executable (bool).
- `list_registered`/`list_known`/`list_available`/`get_metadata`/`get_config_schema`/`validate_config`/`get_all_metadata`.

**Core Nodes** (`flowengine.nodes.core_nodes`):
- 6 implementações registradas automaticamente em `Application.start()` via `register_core_nodes()`.
- `core.start`/`core.end`: entrada/saída workflow; passam input_data.
- `core.task`: ações seguras predefinidas (set_variable, increment, decrement, append, merge_dict, noop); **sem execução arbitrária de Python/shell**.
- `core.condition`: operadores seguros (==, !=, >, <, >=, <=, in, not_in, contains, not_contains, is_true, is_false, is_none, is_not_none) + expressões limitadas template `{{ var }}`; **sem `eval()` ou execução de código Python**.
- `core.delay`: `asyncio.sleep`/`time.sleep` com limite máximo 3600s (1 hora); validação Pydantic `ge=0, le=3600`.
- `core.transform`: substituição template `{{ input.var }}`, `{{ variables.var }}`, `{{ outputs.var }}`, `{{ results.node }}`; variáveis não resolvidas retornam "null"; pass-through de input_data.
- Schema-only (sem implementação): `core.parallel`, `core.merge`, `core.http`, `core.subworkflow`.

**Validator Integration**:
- `WorkflowValidator(check_implementations=False)` default mantém compatibilidade; `True` consulta NodeRegistry.
- `ValidationResult` inclui warnings para missing_implementations; não falha validação estrutural.
- `validate_workflow`/`validate_workflow_or_raise` aceitam `check_implementations`.

**API Enhancements**:
- `POST /api/v1/workflows/validate` retorna: valid, errors, warnings, node_count, connection_count, node_types, **known_types, available_types, missing_implementations, unknown_types, executable**.
- `GET /api/v1/workflows/schema` inclui: schema, node_types, **known_types, available_types, missing_implementations**.

**Testes**: 112 novos (execution_context, node_interface, node_registry, core_nodes, integration); suite total 198 passam.
**Compatibilidade**: Python 3.13+, ARMv7/ARM64/x86_64; sem deps nativas novas; `execution.enabled: false` mantido.

## 2026-12-17 — Integração Loader/Validator com API e Persistência (Fase 1.5.2)

## 2026-12-17 — Workflow Loader e Validator (Fase 1.5.1)

Novo módulo `flowengine.workflow` com separação clara: `loader.py` (carregamento seguro YAML), `models.py` (Pydantic models com `extra="forbid"`), `validator.py` (validação semântica com DFS para ciclos), `exceptions.py` (hierarquia tipada).
- Loader usa exclusivamente `yaml.safe_load`; sem `unsafe_load` ou construtores customizados. Limites de 1 MiB para arquivo e conteúdo. Path traversal bloqueado via `base_dir` resolve + `relative_to`. Encoding UTF-8 forçado.
- Models definem contrato inicial: id, name, version, metadata, nodes, connections, inputs, outputs, execution config. 10 node types `core.*` registrados; expansão via registro, não hardcoded.
- Validator detecta ciclos (DFS com cores WHITE/GRAY/BLACK), profundidade máxima, nós início/fim, referências inválidas, IDs duplicados. Avisas (não erros) para nós inalcançáveis e overlap inputs/outputs.
- Exceções incluem location (arquivo/linha) e details para debugging; não expõem stack traces internos na API.
- `execution.enabled` permanece false; Loader/Validator não executam código, apenas validam estrutura.

## 2026-12-17 — Paginação repository determinística

Listagem repository rejeita `limit < 1` e `offset < 0`; ordering por timestamp usa ID como desempate determinístico. API já impõe limites 1..100. Sem alteração de contrato ou paginação de events.

## 2026-12-17 — Carga sustentada J4 5 minutos

Teste controlado 300s em `/root/flowengine-diag-tmp/sustained-14b/load.sqlite3` (banco temporário, produção preservada). Concorrência gradual 1→2→3 workers; 6559 inserts, 21,8 ops/s, p50=11,1ms p95=66,5ms p99=159,9ms, integrity_check=ok, WAL ativo, zero erros, peak RSS harness 35,8 MiB, max WAL 4,6 MiB, RAM/swap estáveis. Limites de parada: erro, integrity≠ok, OOM, swap thrash, disco cheio — nenhum acionado.

## 2026-12-17 — CHECK de estados de steps

Adicionar `CHECK` ao schema v1 para o conjunto de estados de step validado pelo repository. Schema v1 ainda não está deployed em produção (execution desativado, testes isolados); não requer migration corretiva. Guardrail de DB protege contra callers que contornem Python.

## 2026-12-17 — Concorrência da fila e terminalidade

`enqueue` inicia `BEGIN IMMEDIATE` antes de validar/criar a chave idempotente. A restrição UNIQUE já impede duplicata física; reserva serializada garante que concorrentes devolvam a mesma operação em vez de vazar `IntegrityError`. Chave terminal não pode ser reutilizada; reconcile explicitamente. Resultados terminais de execution e step não podem ser sobrescritos. Guarantees são locais ao SQLite; chamadas externas ainda podem repetir após crash entre efeito remoto e confirmação local.

## 2026-12-16 — Persistência v1 com SQLite nativo

Usar migrations SQL versionadas e repositories sobre a conexão `sqlite3` existente; sem ORM/dependências. WAL/FK/busy timeout mantidos. Uma RLock protege a conexão compartilhada no processo; transações SQLite serializam claims entre processos. `execution.enabled` permanece false: persistir execução não autoriza executar definição arbitrária.

## 2026-12-16 — Recovery conservador e idempotência local

Após restart, executions/steps em running tornam-se interrupted. Operações com lease expirado podem voltar à retry queue; nada externo é executado automaticamente. Chaves únicas deduplicam registros locais; integração futura deve reconciliar efeitos remotos e não anunciar exactly-once.

## 2026-12-15 — Pacotes Python usam `__init__.py`

A solicitação listou `init.py`, mas o formato convencional e reconhecido pelo Python é `__init__.py`; foi usado para permitir importação de pacote. Sem código funcional adicional.

## 2026-12-15 — Dependências fixadas

A auditoria fixou as seis dependências solicitadas conforme versões instaladas, em `requirements.txt` e `pyproject.toml`. HTTPX consta como dependência principal por ter sido solicitado na instalação inicial; Pytest permanece extra de teste em `pyproject.toml`.

## 2026-12-15 — Testes da fundação

Testes diretos validam import, versão, YAMLs e campos essenciais da configuração. Nenhum componente funcional foi criado.

## 2026-12-15 — Git somente local

Git inicializado no projeto, sem remoto e sem commit, conforme solicitado.

## 2026-12-15 — Configuração tipada e caminhos do projeto

Pydantic valida seções e limites numéricos; YAML é lido com `safe_load`. Caminhos relativos ancoram no diretório raiz configurado, evitando dependência de separadores específicos de plataforma.

## 2026-12-15 — SQLite nativo sem schema de domínio

`sqlite3` da biblioteca padrão reduz dependências. Inicialização habilita foreign keys e tenta WAL, sem criar tabelas de workflow. Transações usam context manager; falhas revertem automaticamente.

## 2026-12-15 — Status por HTTP e shutdown Uvicorn

O comando status verifica `/health` e `/api/v1/system/info`; não tenta adivinhar PID/serviço em plataformas diferentes. `uvicorn.Server.should_exit` recebe SIGTERM/SIGINT para deixar lifespan encerrar recursos.

## 2026-12-15 — Gerenciamento do processo por sistema operacional

Não adotar PID file ou daemonização própria como solução multiplataforma. Delegar boot/restart ao supervisor disponível (Termux:runit/Termux:Boot, systemd ou Windows Service Control Manager) e expor readiness pela API. Android pode suspender processos independentemente da aplicação.

## 2026-12-15 — Dados SQLite no armazenamento privado

Manter DB em filesystem privado do Debian/Termux; não presumir lock/WAL corretos em armazenamento compartilhado Android. Backup antes de upgrade.

## 2026-12-15 — Lifespan e health readiness

Uma instância `Application` coordena configuração, logging e banco. FastAPI lifespan chama os mesmos métodos; `/health` verifica aplicação e banco, enquanto `/api/v1/system/info` expõe apenas nome, versão e estado.

## 2026-12-18 — Submissão de execução pela API

A API não executa workflows diretamente. `POST /api/v1/executions` registra execution e operação `execute_workflow` na mesma transação SQLite e responde HTTP 202. O Worker é o único consumidor e executor da fila.

A submissão exige `execution.enabled: true`; caso contrário retorna HTTP 409 sem gravações. O padrão de produção permanece `false`.

`Idempotency-Key` identifica a requisição completa: workflow, trigger_type, trigger_data e input_data. Repetições idênticas retornam os registros existentes enquanto a operação estiver pendente, em retry ou processing. Requisições diferentes e chaves finalizadas são rejeitadas.

A criação é atômica com `BEGIN IMMEDIATE`; não foi necessária alteração de schema.

## 2026-12-18 — Fase 1.7: Ciclo de Vida e Operação Controlada do Worker

- **Worker integrado ao Application**: `Application.worker` exposto para que a API possa consultar status e métricas. O Worker não é iniciado automaticamente pela API — deve ser iniciado separadamente via `manage.py worker` ou quando `execution.enabled: true`.
- **Espera adaptativa**: O loop do Worker agora aumenta o intervalo entre polls quando a fila está vazia (`min_poll_interval` → `max_poll_interval` com `backoff_multiplier`), reduzindo CPU em ambientes idle. O intervalo diminui novamente quando há trabalho.
- **Observabilidade via API**: Novo endpoint `/api/v1/worker/status` expõe métricas do Worker (operations_processed/completed/failed/retried, lease_claims/waits, timestamps). O endpoint retorna `running: false` quando Worker não está attached.
- **Encerramento gracioso**: `WorkerProcess` captura SIGTERM/SIGINT e chama `worker.stop()`, que libera leases e encerra o loop cooperative.
- **execution.enabled: false** mantido como padrão. O Worker só executa quando explicitamente habilitado via config ou variável de ambiente.

## 2026-12-21 — Validação, Integridade e Camada de Compatibilidade de Plugins (Fase 1.8.5)

- **Modelos de relatório imutáveis (`frozen=True`)**: `PluginValidationReport`, `PluginCompatibilityReport` seguem o padrão `extra="forbid"` de `PluginMetadata`/`PluginDependency`, garantindo segurança para inspeção concorrente e imutabilidade garantida.
- **Validação estrutural sem execução de código**: todos os checks (manifestos, caminhos, symlinks) são feitos usando `os`, `pathlib`, `json`, `yaml` — `importlib`, `register()`, `shutdown()` NÃO são chamados durante validação. Isso atende ao requisito de proteger startup/activation de plugins inválidos.
- **Duas fases de validação**: (1) estrutural → `PluginValidationReport`; (2) compatibilidade → `PluginCompatibilityReport`. Isso separa concerns de "o plugin existe e tem formato correto" de "o plugin é compatível com a versão atual do engine".
- **Guarda de ativação**: `activate_plugin()` e `Application.start()` agora chamam validação antes do carregamento. Plugins com relatório `"invalid"` são bloqueados e permanecem em status `FAILED`. Falhas são isoladas sem afetar outros plugins.
- **Zero runtime changes**: plugins já válidos continuam funcionando exatamente como antes; nenhuma mudança de comportamento para `execution.enabled: false`, API `127.0.0.1`, ou DB de produção.
- **Compatibilidade retroativa**: totalmente compatível com fases 1.8.1–1.8.4; todos os 354 testes continuam passando após adições de 1.8.5.
- **Nenhuma nova dependência de runtime**: todas as verificações usam stdlib + tipos Pydantic já existentes no projeto.

## 2026-12-21 — API REST de Gerenciamento de Plugins (Fase 1.8.6)

- **Endpoints reutilizando modelos existentes**: todos os tipos de resposta (PluginQueryResponse, PluginActivationResponse, PluginDeactivationResponse, PluginValidationReport, PluginCompatibilityReport) seguem o padrão `frozen=True`/`extra="forbid"` já estabelecido em fases anteriores. Isso garante imutabilidade e segurança para inspeção concorrente.

- **Validação sem execução de código**: endpoints `GET /validate` e `POST /validate` usam `_structural_validate_plugin()` e `_compatibility_validate()` do PluginManager, que operam apenas sobre arquivos de manifesto (yaml/json) e metadados declarados. `importlib`, `register()`, `shutdown()` NÃO são chamados durante validação HTTP. Isso atende ao requisito de proteger startup/activation de plugins inválidos.

- **Integração única com PluginManager**: todos os endpoints API (`/plugins`, `/plugins/{id}/activate`, `/plugins/{id}/deactivate`) operam sobre o mesmo `PluginManager` instanciaçado na `Application`. Não há segundo PluginManager nem estado duplicado. A API obtém o gerenciador via `app_state.plugin_manager`.

- **Codigos HTTP padronizados**: seguem as convenções já estabelecidas no códigobase (200, 400, 404, 409, 422, 500). Respostas 500 não expõem stack traces, caminhos internos ou dados sensíveis. Mensagens de erro são formatadas para diagnóstico útil sem revelar informações sensíveis.

- **Concorrência segura**: reutilização dos `threading.RLock()` já existentes no PluginManager. A API não introduz locks globais desnecessários. Requisições simultâneas são seguras graças às proteções já presentes no gerenciador de plugins.

- **Compatibilidade retroativa**: totalmente compatível com fases 1.8.1–1.8.5. Zero runtime changes para plugins já válidos. Todos os 354 testes continuam passando.

- **Sem novas dependências de runtime**: todas as funcionalidades aproveitam tipos e métodos já existentes no projeto. Nenhuma nova biblioteca externa foi adicionada.

## 2026-12-21 — Sistema de Entrada de Eventos e Webhooks (Fase 1.9.2)

- **Event contract (`NormalizedEvent`)**: campos `event_id`, `source`, `event_type`, `received_at`, `payload`, `metadata`, `correlation_id`; todos opcionais exceto `event_id`, `source`, `event_type`, `received_at`; validação de tipos sem impor estrutura rígida no payload; máscara de chaves sensíveis (`[REDACTED]`) antes de logar.
- **Persistência no SQLite**: tabelas `events` + `events_dedup` com migrations versionadas; transações atômicas; índice composto em `(source, event_id)` para deduplicação; WAL preservado; repositório tipado `EventRepositories`.
- **Deduplicação**: verificação atomicamente consistente via `events_dedup` table (chave composta `source + event_id`); inserções concorrentes seguras através de `BEGIN IMMEDIATE`; limites documentados: idempotência por `(source, event_id)`, não exactly-once para serviços externos.
- **Event Dispatcher**: registro de handlers por `event_type` e/origem `source`; isolamento de falhas (um handler falha não impede os outros); controle de concorrência dentro do dispatcher; recuperação de eventos pendentes após restart; não executa workflows automáticos quando `execution.enabled` estiver desabilitado.
- **Webhook receiver (`POST /api/v1/events`)**: validação de Content-Type (`application/json`); limite de payload 1 MiB; parsers JSON inválido retorna 400; tamanho de payload excessivo retorna 413; endpoint restrito a loopback (mesmo padrão da API); não executa código recebido; nenhum workflow é iniciado automaticamente.
- **Integração Application**: inicialização ordenada no `Application.start()` — eventos persistidos ficam disponíveis via `repositories().list_pending()`; fechamento gracioso no `Application.stop()` — eventos com status `processing` são resetados a `received` para reprocessamento.
- **Zero runtime changes** para plugins/válidos existentes; compatível retroativamente com fases 1.8.1–1.8.6.
- **Novos arquivos**: `flowengine/events/models.py`, `flowengine/events/repositories.py`, `flowengine/events/dispatcher.py`, `flowengine/events/__init__.py`.
- **Endpoints**: `POST /api/v1/events` (recebimento de eventos).
- **Segurança**: bind API preservado em `127.0.0.1`; validação de Content-Type; limite de payload 1 MiB; máscara de chaves sensíveis em logs (`[REDACTED]`); nenhum código executado recebido; dados sensíveis não registrados.

## 2026-12-23 — Idempotência HTTP Persistente (Fase 1.9.3.4)

- **Tabela dedicada `http_idempotency` (não reuso de `idempotency_keys`)**: a tabela existente `idempotency_keys` serve para deduplicação de operações na fila (execution-level), enquanto `http_idempotency` rastreia estado completo de requests HTTP (request/response, fingerprints, leases). Separação evita conflitos de semântica e permite evolução independente.
- **Fingerprint SHA-256 determinístico**: inclui method, normalized URL (base + sorted query params), relevant headers (prefixos `content-`, `accept`, `if-`, `range`, `x-`), normalized body (JSON sorted keys, form sorted), credential_ref. **Exclui secrets**: Authorization, Cookie, X-API-Key, etc. nunca entram no fingerprint. Mesmo fingerprint = mesma request semântica.
- **Key generation AUTO = fingerprint truncado**: `idemp-` + 32 chars do SHA-256. Garante que mesma request → mesma key. CUSTOM permite chave externa (ex: header do client); HEADER reservado para uso futuro.
- **Estado RUNNING com lease (não lock permanente)**: lease_seconds default 300s. Expiração permite retry mas NÃO assume que remote não está processando — documentado como *at-least-once* local, não exactly-once remoto.
- **UNKNOWN como estado terminal que BLOQUEIA auto-retry**: transição explícita via `mark_unknown()` (ex: erro não classificado, timeout de cliente, cancelamento manual). Requer intervenção manual. Conservador por design.
- **Conflito de fingerprint = ERROR por padrão**: mesma key, fingerprint diferente → `ValueError` (não sobrescreve silenciosamente). `USE_EXISTING` opcional retorna record existente sem executar.
- **Transações `BEGIN IMMEDIATE` para atomicidade**: todas as operações de reserva/update usam transação imediata; race conditions de lookup+insert serializadas pelo SQLite.
- **Migração v3 incremental**: adiciona tabela `http_idempotency` sem tocar tabelas existentes; `CREATE TABLE IF NOT EXISTS` + índices; idempotente.
- **Integração Application → WorkflowEngine → ExecutionContext → HTTPNode**: `Application.start()` inicializa `IdempotencyManager` com policy padrão; `WorkflowEngine` recebe e injeta no `ExecutionContext`; `HTTPNode` acessa via `context.get_idempotency_manager()`.
- **RetryExecutor preserva idempotency_key**: key passado a `execute_with_retry()` e disponível no callback `on_retry`; record marcado SUCCEEDED/FAILED após última tentativa.
- **Streaming NÃO suportado**: body streaming não está disponível para fingerprint no momento da reserva. HTTPNode hardcoda `stream=False`. Limitação documentada.
- **Zero external HTTP deps nos testes**: todos os 61 testes usam mock `AsyncMock` para HTTP client; SQLite em tmp_path; determinísticos e rápidos.
- **Alternativas consideradas**:
  - Reuse `idempotency_keys` table: rejeitado — semântica diferente (operação vs HTTP request), schema incompatível.
  - Lock distribuído (Redis): rejeitado — adiciona dependência externa; SQLite WAL + `BEGIN IMMEDIATE` suficiente para single-instance.
  - Exactly-once promise: rejeitado — impossível garantir sem cooperação do servidor remoto; documentado como *at-least-once local*.
- **Arquivos novos**: `flowengine/integrations/idempotency/__init__.py`, `models.py`, `fingerprint.py`, `store.py`, `manager.py`, `flowengine/storage/migrations/_003_http_idempotency.py`, `tests/test_http_idempotency.py`.
