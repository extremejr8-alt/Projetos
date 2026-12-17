# Decisões

## 2026-12-17 — Integração Loader/Validator com API e Persistência (Fase 1.5.2)

Endpoints REST completos para gerenciamento de workflows com validação integrada:
- `POST /api/v1/workflows` — cria workflow com validação completa (sintática + semântica) antes de persistir.
- `PUT /api/v1/workflows/{id}` — atualiza workflow com validação completa; incrementa versão apenas se definition_yaml mudou.
- `DELETE /api/v1/workflows/{id}` — exclui workflow com verificação de integridade referencial (bloqueia se houver execuções).
- `POST /api/v1/workflows/validate` — validação standalone sem persistência; retorna valid, errors, warnings, node_count, connection_count, node_types.
- `GET /api/v1/workflows/schema` — JSON Schema automático via `WorkflowDefinition.model_json_schema()` + lista de node types registrados.

Repository integrado:
- `create_workflow` e `update_workflow` aceitam parâmetro `validate: bool = True` (default); validação ocorre dentro da transação antes do INSERT/UPDATE.
- `validate_workflow_definition` método standalone para uso via API de validação.
- `delete_workflow` verifica execuções associadas antes de excluir; levanta `ValueError` se houver.

Modelos Pydantic de request/response para OpenAPI automático:
- `WorkflowInput`, `WorkflowValidateRequest`, `WorkflowValidateResponse`, `WorkflowSchemaResponse`.
- Validação de tamanho de payload (max 262144 chars para definition_yaml).

Ordem de rotas: endpoints estáticos (`/schema`, `/validate`) registrados antes de rotas com parâmetros (`/{workflow_id}`) para evitar conflito de path matching no FastAPI.

`execution.enabled` permanece false; nenhum código de workflow é executado.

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
