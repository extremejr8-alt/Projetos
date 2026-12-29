# Roadmap

Etapas planejadas; nenhuma funcionalidade posterior à estrutura inicial é considerada implementada.

1. **Fundação** — estrutura, ambiente Python, configurações e documentação. Estrutura auditada; dependências fixadas e testes básicos aprovados.
2. **Núcleo mínimo** — definir modelos e contratos de workflows, com testes.
3. **Execução** — desenhar e validar execução controlada, concorrência e tratamento de falhas.
4. **Persistência e API** — avaliar SQLite e endpoints necessários, preservando operação local.
5. **Monitoramento e segurança** — adicionar somente controles e observabilidade justificados.
6. **Integração Finance Agent LI** — especificar contratos e integração após validação do núcleo.
7. **Editor visual** — avaliar interface visual após estabilizar contratos e API.

Critérios, escopo e ordem poderão ser ajustados com evidências e decisões futuras.

## Fase 1.9.4.2 — Integração de Eventos WAHA com EventDispatcher e Execução Durável (concluída no host + validada no Redmi Note 11)

- `flowengine/config/__init__.py`: `WahaEventsSettings` e `EventsSettings` com validação estrita de `events.waha.associations` (sem wildcards/catch-all).
- `flowengine/storage/migrations/_006_pending_operations_nullable_execution_id.py`: schema v6 com `pending_operations.execution_id` anulável para operações `dispatch_event`.
- `flowengine/events/dispatcher.py` e `flowengine/events/repositories.py`: match exato `(source, event_type)`, handlers sync/async com isolamento, consultas/transições por `(event_id, session)` e `reset_processing()`.
- `flowengine/storage/repositories/__init__.py`: `persist_event_with_operation()` (transação única `BEGIN IMMEDIATE` para evento + dedup + `idempotency_keys` + `pending_operations` + `event_log`) e `reconcile_orphan_events()` (reconciliação em lotes no startup).
- `flowengine/core/__init__.py`, `flowengine/api/__init__.py`, `flowengine/worker/consumer.py`: lifecycle de `Application.event_dispatcher`, validação estrita de associações no startup (sem registro parcial), webhook atômico enfileirando `dispatch_event`, `WorkflowWorker` processando `dispatch_event` com trava `execution.enabled: false` e idempotência por `(evento, workflow)`.
- 32 testes em `tests/test_waha_event_dispatch.py`; suite total **735 passed, 2 skipped** no host.
- **Validação Redmi Note 11 (aarch64, Android 13, Termux + Debian proot-distro, Python 3.13.5 /root/flowenv)**: ✅ CONCLUÍDA (2026-12-29) — **732 passed, 2 skipped, 3 flakies ambientais (Grupo C)**. Testes WAHA direcionados: 76 passed, 0 failed. Apenas `pyproject.toml` alterado (`asyncio_default_fixture_loop_scope = "function"`). `.venv` residual removido do repo. Nenhuma regressão funcional.

## Fase 1.8.4 — Gerenciamento Operacional de Plugins (concluída no host)

- Consultas tipadas imutáveis, `activate_plugin()`, `deactivate_plugin(cascade=False)`, proteção de execuções em andamento e segurança concorrente com `RLock`.
- 10 novos testes em `tests/test_plugins_operational.py`; suite total **354 passed** no host.
- Pendente: validação real no J4 ARMv7.

## Fase 1.8.3 — Integração do Plugin Manager com Application (concluída no host)

- `PluginSettings` em `flowengine/config/__init__.py` e integração de `Application.plugin_manager` em `start()` / `stop()`.
- 9 novos testes em `tests/test_plugins_application.py`; suite total **344 passed** no host.
- Pendente: validação real no J4 ARMv7.

## Fase 1.8.2 — Plugin Manager e Descoberta (concluída no host)

- `flowengine/plugins/manager.py`: `PluginManager`, `PluginRecord`, `_ScopedNodeRegistry`.
- Descoberta segura em `plugins/` sem executar código, resolução topológica de dependências, detecção de ciclos, rollback parcial no `NodeRegistry`, desativação seletiva e unloading controlado.
- 20 novos testes em `tests/test_plugins_manager.py`; suite total **335 passed** no host.
- Pendente: validação real no J4 ARMv7.

## Fase 1.8.1 — Contrato e Metadados dos Plugins (concluída)

- `flowengine/plugins/`: `__init__.py`, `models.py`, `interface.py`, `exceptions.py`.
- `PluginMetadata`: id `namespace/name`, nome, descrição, versão semântica, min_engine_version, autor, dependências. Imutável, validação estrita.
- `PluginDependency`: plugin_id obrigatório, min_version opcional.
- `PluginStatus`: DISCOVERED, VALIDATED, LOADED, ACTIVE, DISABLED, FAILED com helpers.
- `PluginInterface` (ABC): `metadata`, `register(registry)`, `shutdown()` opcional. Sem sandbox.
- Exceções: `PluginError`, `PluginValidationError`, `PluginLoadError`, `PluginDependencyError`, `PluginConflictError`.
- 37 testes em `tests/test_plugins_contract.py`; suite total **315 passed**.
- **Escopo deliberado**: apenas contratos. Plugin Manager, descoberta, carregamento dinâmico para 1.8.2+.

## Fase 1.7 — Ciclo de Vida e Operação Controlada do Worker (concluída)

- `Application.worker` exposto para integração API.
- Endpoint `GET /api/v1/worker/status` com métricas e status.
- Espera adaptativa (`min_poll_interval`, `max_poll_interval`, `backoff_multiplier`) para reduzir CPU em idle.
- Encerramento gracioso via SIGTERM/SIGINT.
- 15 novos testes em `tests/test_worker_lifecycle.py`; suite completa **277 passed**.

## Fase 1.6 — API de execução e fila persistente (concluída)

- `flowengine.worker`: `WorkflowWorker` consome `pending_operations` do SQLite com reserva atômica (`claim_operation`), controle de leases, concorrência configurável, backoff exponencial, classificação de erros recuperáveis/não recuperáveis, `release_lease` e graceful shutdown.
- `flowengine.cli` / `flowengine/__main__.py` / `manage.py worker`:
  - `validate`, `run`, `executions list`, `executions show` com redação de dados sensíveis.
  - `execution.enabled: false` preservado por padrão; execução local explícita via `FLOWENGINE_EXECUTION_ENABLED=true` ou `execution.enabled: true` em config.
- Exemplo `examples/simple.yaml` e 23 novos testes em `tests/test_worker_and_cli.py` (suite completa: 244 testes).

## Fase 1.5.4 — Execution Engine (concluída)

- `flowengine.runtime.graph`: `WorkflowGraph` com ordenação topológica (Kahn) e consultas de adjacência.
- `flowengine.runtime.engine`: `WorkflowEngine` (`execute_sync` / `execute_async`) independente de FastAPI, usando exclusivamente `NodeInterface` e `NodeRegistry`.
- Suporte completo aos 6 core nodes; falha explícita para os 4 nós schema-only (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`).
- Roteamento condicional, estado `skipped`, tratamento de erros (`continue_on_error`) e cancelamento.
- `ConditionNode._evaluate_expression` migrado para AST seguro (sem `eval()`).
- Testes: 23 novos em `tests/test_execution_engine.py`; suite completa `221 passed` em host aarch64 e J4 ARMv7 (`MAX_RSS_MIB=48.04` MiB); `execution.enabled: false` mantido.

## Fase 1.5.3 — Execution Context, Node Interface e Node Registry (concluída)

- `flowengine.runtime.execution_context`: Contexto isolado por execução (ExecutionContext).
  - Criação, isolamento, variáveis, resultados de nós, outputs, estados, serialização JSON.
  - Thread-safe com RLock; factory `create_execution_context`.
- `flowengine.nodes.interface`: Contrato padronizado de nós (NodeInterface).
  - Metadata, config schema (Pydantic), inputs/outputs declarativos.
  - `execute_sync` / `execute_async`; validação de inputs com defaults; erro estruturado.
- `flowengine.nodes.registry`: Registro centralizado (NodeRegistry).
  - Registro/consulta/remoção thread-safe; detecção de duplicatas; listagem.
  - Distingue: tipos declarados no schema, tipos conhecidos, tipos com implementação.
  - `check_workflow_compatibility` para validação de executabilidade.
  - Singleton global `get_node_registry()` com `reset_node_registry()` para testes.
- `flowengine.nodes.core_nodes`: 6 implementações core.
  - `core.start` / `core.end`: entrada/saída do workflow.
  - `core.task`: ações seguras predefinidas (set_variable, increment, append, merge_dict, noop).
  - `core.condition`: branching seguro (operadores + expressões limitadas, sem eval).
  - `core.delay`: pausa configurável com limite máximo (1 hora).
  - `core.transform`: transformação via template `{{ variable }}` com substituição segura.
  - `core.parallel`, `core.merge`, `core.http`, `core.subworkflow`: apenas no schema (sem implementação).
- Integração Validator ↔ NodeRegistry:
  - `WorkflowValidator(check_implementations=True)` verifica disponibilidade de implementações.
  - `ValidationResult` inclui warnings para tipos sem implementação.
  - `validate_workflow_or_raise` aceita `check_implementations`.
- API aprimorada:
  - `POST /api/v1/workflows/validate` retorna: `known_types`, `available_types`, `missing_implementations`, `unknown_types`, `executable`.
  - `GET /api/v1/workflows/schema` inclui `available_types` e `missing_implementations`.
- Testes: 112 novos testes (execution_context, node_interface, node_registry, core_nodes, integration).
- Suite completa: 198 testes passam; `pip check` limpo; `execution.enabled: false` mantido.
- Compatibilidade: Python 3.13+, ARMv7, ARM64, x86_64; sem dependências nativas novas.

## Fase 1.5.2 — Integração Loader/Validator com API e Persistência (concluída)

- Endpoints REST completos: `POST/GET/PUT/DELETE /api/v1/workflows`, `POST /api/v1/workflows/validate`, `GET /api/v1/workflows/schema`.
- Validação obrigatória em criação/atualização: sintática, estrutural e semântica antes de persistir.
- Repository `create_workflow`/`update_workflow` com parâmetro `validate=True` (default); `validate_workflow_definition` para validação standalone.
- `delete_workflow` com verificação de integridade (bloqueia se houver execuções associadas).
- JSON Schema gerado automaticamente dos modelos Pydantic (`WorkflowDefinition.model_json_schema()`).
- OpenAPI documentado via modelos de request/response Pydantic.
- Testes: 4 novos testes de API (validate, schema, delete, delete com execuções) + 82 anteriores = 86 testes.
- Suite completa: 86 testes passam; `pip check` limpo; `execution.enabled: false` mantido.

## Fase 1.5.1 — Workflow Loader e Validator (concluída)

- Loader: carregamento seguro de YAML (arquivo e memória), limites de tamanho, encoding, proteção contra path traversal, `yaml.safe_load` obrigatório.
- Models: `WorkflowDefinition`, `WorkflowNode`, `WorkflowConnection`, `WorkflowMetadata`, `WorkflowInputOutput`, `WorkflowExecutionConfig`; registro de tipos de nós (`core.start`, `core.end`, `core.task`, `core.condition`, `core.parallel`, `core.merge`, `core.delay`, `core.http`, `core.transform`, `core.subworkflow`).
- Validator: IDs únicos, tipos válidos, referências de conexão, detecção de ciclos (DFS), profundidade do grafo, nós de início/fim, avisos de inputs/outputs sobrepostos.
- Exceções tipadas: `WorkflowLoadError`, `WorkflowValidationError`, `WorkflowSecurityError`, `WorkflowFormatError`, `WorkflowCycleError`, etc.
- Testes: 39 testes cobrindo YAML válido/inválido, arquivo inexistente, vazio, encoding, IDs duplicados, tipos desconhecidos, referências inválidas, ciclos (2/3 nós), workflow sem nós, múltiplos caminhos, ordenação topológica, inputs/outputs inválidos, arquivos grandes, path traversal.
- Suite completa: 82 testes passam; `pip check` limpo; `execution.enabled: false` mantido.

## Fase 1.4 — Resiliência, concorrência e recuperação (aprovada)

Host tests cover multiprocess WAL reads/writes, idempotency races, terminal state guards, abrupt transaction rollback and busy timeout. A real concurrent same-key race was fixed with `BEGIN IMMEDIATE`. J4 ARMv7: 43 passed, carga sustentada 5 min (6559 ops, 21.8 ops/s, p50=11.1ms p95=66.5ms p99=159.9ms), integrity ok, zero erros.

## Fase 1 — Persistência inicial (parcial)

Schema v1, SQLite repositories, CRUD de workflows/versionamento, registros de execução/steps, queue/retries/idempotency leases, recovery conservador, API e métricas implementados nesta etapa. Execução de workflows permanece desativada e não existe worker/runner. Validação no host é requisito; validação no J4 e backup de produção antes de migration permanecem pendentes. Não declarar Fase 1 completa até validação ARMv7 e integração do motor de execução.

## Fase 1.3 — Process lifecycle

Shutdown SIGTERM/SIGINT, status via API e diagnóstico portátil implementados e testados em Linux ARM64/musl. Aprovação para implantação J4 ainda depende da validação no hardware, que não estava disponível.

## Fase 1.2 — Preparação J4

Auditoria host/documentação inicial concluída. Métricas são apenas do container Linux ARM64/musl e não qualificam o J4. Deployment bloqueado até validação no aparelho e correção/teste do shutdown graceful. Supervisor recomendado é específico do SO, não PID file portátil.

## Fase 1.1 — Core foundation

Configuração, SQLite básico, logging rotativo, lifecycle, health API e CLI implementados e cobertos por testes nesta etapa. A inicialização/check CLI foi executada com sucesso. O comando `start` tem configuração de serviço e ajuda validadas; um servidor persistente ainda precisa de validação manual. Isso não conclui motor de workflows ou persistência de domínio.

## Fase 1.8.5 — Validação, Integridade e Camada de Compatibilidade de Plugins (concluída no host)

- Modelos de relatório de validação frozen/imutáveis, consistentes com tipos existentes.
- Métodos `validate_plugin()` e `validate_all_plugins()` no `PluginManager`.
- Checks estruturais sem execução de código Python (manifestos, caminhos, symlinks).
- Checks de compatibilidade de versão e dependências usando metadados declarados.
- Guarda de ativação: `activate_plugin()` e `Application.start()` recusam plugins inválidos.
- Zero runtime changes para plugins já válidos; compatível com fases 1.8.1–1.8.4.
- Suite 354 passed; `pip check` e `compileall` limpos.

## Fase 1.8.6 — API REST de Gerenciamento de Plugins (concluída no host)

- Endpoints HTTP para consulta, validação, ativação e desativação de plugins.
- Modelos de resposta reutilizando tipos já existentes (PluginQueryResponse, PluginValidationReport etc.).
- Validação estrutural sem execução de código Python.
- Integração com Application.plugin_manager único.
- Segurança: bind 127.0.0.1, sem auth externa, sem exposição LAN/Internet.
- Zero novas dependências de runtime.
- Suite 354 passed; pip check e compileall limpos.

## Fase 1.9.2 — Sistema de Entrada de Eventos e Webhooks (concluída no host)

### Homologação 1.9.2.1 — J4 (2026-12-21)
- Commit: 14c72cd17a4993cbae91e53316822a47c5ddb482
- Ferramenta: `scripts/homologation_j4_1.9.2.1.py` — 23 sub-tests em 6 categorias
- Resultado: 23/23 passed (100%); falha C3 resolvida (caminho SQLite + busy_timeout)
- Próxima fase: 1.9.3 — Integração Google Sheets API; lógica avançada de deduplicação; nodes http_request e condition aprimorados

### Homologação 1.9.2.1 — J4 (2026-12-21)
- Ferramenta: `scripts/homologation_j4_1.9.2.1.py` — 23 sub-tests em 6 categorias
- Resultado: 22/23 passed (95.7%); 1 falha esperada (C3 concorrência SQLite no PRRoot)
- Próxima fase: 1.9.3 — Integração Google Sheets API; lógica avançada de deduplicação; nodes http_request e condition aprimorados

- Endpoint `POST /api/v1/events` — recebedor genérico de eventos externos com validação de formato, tamanho e Content-Type; persistência atomicamente deduplicada no SQLite; dispatch a handlers registrados sem executar workflows quando `execution.enabled` estiver desabilitado.
- Modelo `NormalizedEvent` em `flowengine/events/models.py` com campos `event_id`, `source`, `event_type`, `received_at`, `payload`, `metadata`, `correlation_id`.
- Persistência no SQLite com tabelas `events` + `events_dedup` e migrations versionadas; repositório `EventRepositories`; WAL preservado.
- Deduplicação atomicamente consistente por `(source, event_id)`; inserções concorrentes seguras; limites documentados.
- Event Dispatcher com registro de handlers por tipo e/origem; isolamento de falhas; recuperação de eventos pendentes; não executa workflows automáticos com execução desabilitada.
- Segurança: bind API preservado em `127.0.0.1`; validação de Content-Type; limite de payload 1 MiB; máscara de chaves sensíveis em logs (`[REDACTED]`); nenhum código executado recebido.
- Compatibilidade retroativa com fases 1.8.1–1.8.6; zero runtime changes para configuração existente.
- Novos arquivos: `flowengine/events/models.py`, `flowengine/events/repositories.py`, `flowengine/events/dispatcher.py`, `flowengine/events/__init__.py`.
- Próxima fase (1.9.3): integração Google Sheets API; lógica de deduplicação avançada; identificação de usuário a partir de payload WhatsApp; nodes `http_request` e `condition` aprimorados.

## Fase 1.9.3.1 — Credenciais com Fundação Criptográfica (concluída 2026-12-22)

- CredentialProvider abstrato + Env/SQLite implementations; DEK/KEK/Scrypt/ChaCha20-Poly1305; rotação de master key atômica.
- Migração v2: tabelas `credential_keys` + `credentials`; API CRUD + rotate.
- Suite 380 passed; sem novas deps.

## Fase 1.9.3.2 — HTTP Client e Core HTTP Node (concluída 2026-12-22)

- HTTPClient assíncrono (httpx) com SSRF protection, TLS, credential injection, timeouts granulares, limites body/redirect, streaming com timeout total.
- Core HTTP Node (`core.http`) com config completa: method, url, headers, query, json, data, timeout, credential_ref, redirects, max_body_size.
- Injeção via Application → WorkflowEngine → ExecutionContext.
- Suite 518 passed; sem novas deps.

## Fase 1.9.3.3 — Retry Policy e Resiliência HTTP (concluída 2026-12-22)

- RetryPolicy frozen: max_attempts, initial/max delay, backoff, jitter, retry_on conditions, respect_retry_after.
- RetryExecutor desacoplado de HTTP; callback on_retry; Retry-After header; cancelamento cooperativo.
- Integração HTTPNodeConfig.retry; preserva idempotency_key across retries.
- Suite 598 passed; sem novas deps.

## Fase 1.9.3.4 — Idempotência HTTP Persistente (concluída 2026-12-23)

- IdempotencyState enum: PENDING, RUNNING, SUCCEEDED, FAILED, UNKNOWN (terminal, bloqueia auto-retry).
- HTTPIdempotencyPolicy frozen: enabled, header_name, key_generation (AUTO/HEADER/CUSTOM), lease_seconds, retention_seconds, conflict_behavior (ERROR/USE_EXISTING).
- Fingerprint SHA-256: method + normalized URL + relevant headers (sem secrets) + normalized body (JSON sorted) + credential_ref.
- Tabela dedicada `http_idempotency` (Migração v3) — separada da `idempotency_keys` de operações.
- IdempotencyStore: SQLite com BEGIN IMMEDIATE, índices lease/state/fingerprint.
- IdempotencyManager: reserva atômica, deduplicação por fingerprint, lease control, transições de estado, recuperação leases expirados, limpeza por retenção.
- Comportamento conservador: UNKNOWN nunca auto-retry; lease expiry permite retry mas não assume remote não-processando; fingerprint mismatch = conflito.
- Integração: HTTPNodeConfig.idempotency opcional; RetryExecutor passa idempotency_key; Application inicializa manager e injeta via Engine→Context.
- Streaming não suportado para idempotency (documentado).
- 61 testes determinísticos (sem HTTP externo) em `tests/test_http_idempotency.py`.
- Suite 659 passed (598 + 61); pip check limpo; compileall limpo.
