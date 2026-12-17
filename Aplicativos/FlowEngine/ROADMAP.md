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
