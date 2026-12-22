# FlowEngine — Relatório de Auditoria Arquitetural e Planejamento Fase 1.9.3

**Branch:** `feature/flowengine-phase1.9.3` (origem: `feature/flowengine-phase1.9.2.1`, commit `42e044a26232b20c7aa96de7cc11cb36721bcbbf`)
**Data:** 2026-12-22
**Ambiente:** Debian PRoot ARM64 (Python 3.14.11), homologação J4 ARMv7 pendente

---

## 1. Diagnóstico da Arquitetura Atual

### 1.1 Visão Geral do Sistema

O FlowEngine é um motor de workflows assíncrono/síncrono com:
- **Arquitetura em camadas**: Config → Storage → Runtime → Nodes → Plugins → API
- **Persistência**: SQLite com WAL, migrações versionadas, repositórios tipados
- **Execução**: DAG topológica (Kahn), `WorkflowEngine` modular, `ExecutionContext` isolado por execução
- **Nodes**: 6 core implementados + 4 schema-only (`core.parallel`, `core.merge`, `core.http`, `core.subworkflow`)
- **Plugins**: Sistema completo (descoberta, validação, carregamento, ativação/desativação operacional, API REST)
- **Eventos**: Receptor HTTP genérico (`POST /api/v1/events`), normalização, persistência deduplicada, dispatcher com isolamento de falhas
- **Worker**: Consome `pending_operations` do SQLite, leases atômicos, backoff exponencial, recovery de interrupções
- **Segurança**: Bind API `127.0.0.1`, `execution.enabled: false` por padrão, redação de segredos em logs, sem `eval()`

### 1.2 Componentes Principais e Localização

| Componente | Arquivo(s) | Status |
|------------|------------|--------|
| Configuração tipada (YAML + env) | `flowengine/config/__init__.py` | ✅ Completo |
| SQLite + Repositories | `flowengine/storage/__init__.py`, `repositories/__init__.py` | ✅ Completo |
| Migrações versionadas | `flowengine/storage/migrations/__init__.py` | ✅ v1 |
| ExecutionContext isolado | `flowengine/runtime/execution_context.py` | ✅ Completo |
| WorkflowGraph (DAG) | `flowengine/runtime/graph.py` | ✅ Completo |
| WorkflowEngine (sync/async) | `flowengine/runtime/engine.py` | ✅ Completo |
| NodeInterface (ABC) | `flowengine/nodes/interface.py` | ✅ Completo |
| NodeRegistry (thread-safe) | `flowengine/nodes/registry.py` | ✅ Completo |
| Core Nodes (6 implementados) | `flowengine/nodes/core_nodes.py` | ✅ 6/10 |
| Schema-only nodes (4) | `flowengine/workflow/models.py:VALID_NODE_TYPES` | ⚠️ Sem impl. |
| Plugin System | `flowengine/plugins/` | ✅ Completo |
| Event System | `flowengine/events/` | ✅ Completo |
| Worker/Consumer | `flowengine/worker/consumer.py` | ✅ Completo |
| API REST (FastAPI) | `flowengine/api/__init__.py` | ✅ Completa |
| Application Lifecycle | `flowengine/core/__init__.py` | ✅ Completo |

### 1.3 Baseline de Testes

```
Suite completa: 354 passed, 2 warnings (upstream Starlette/HTTPX, Pydantic schema)
pip check: limpo
compileall: limpo
git diff --check: limpo
Memória RSS (pytest): ~40-80 MiB peak
```

### 1.4 Dependências Atualmente Declaradas

| Dependência | Versão | Uso Atual |
|-------------|--------|-----------|
| `fastapi` | 0.168.1 | API REST |
| `uvicorn` | 0.57.0 | ASGI server |
| `pydantic` | 2.14.4 | Validação, settings, models |
| `pyyaml` | 6.0.5 | Config YAML, workflow definitions |
| `httpx` | 0.29.0 | **Já instalado** — HTTP client async/sync |

**Nota**: `httpx` já está nas dependências do projeto. Não é uma nova dependência para a fase 1.9.3.

---

## 2. Inventário de Componentes Implementados

### 2.1 Core Nodes (Implementados)

| Node | Tipo | Ações/Operadores | Limitações |
|------|------|------------------|------------|
| `core.start` | Entrada | Passa `input_data` | — |
| `core.end` | Saída | Define `outputs` finais | — |
| `core.task` | Ações seguras | `set_variable`, `increment`, `decrement`, `append`, `merge_dict`, `noop` | Sem execução arbitrária |
| `core.condition` | Branching | 14 operadores (`==`, `!=`, `>`, `<`, `>=`, `<=`, `in`, `not_in`, `contains`, `not_contains`, `is_true`, `is_false`, `is_none`, `is_not_none`) + expressões AST seguras | Sem `eval()`, sem acesso a builtins |
| `core.delay` | Pausa | `time.sleep` / `asyncio.sleep` | Máx 3600s |
| `core.transform` | Template | `{{ variable }}` com resolução `input.`, `variables.`, `outputs.`, `results.` | Substituição simples, sem lógica |

### 2.2 Schema-Only Nodes (Sem Implementação)

| Node | Tipo | Config Atual | Necessário para 1.9.3 |
|------|------|--------------|----------------------|
| `core.http` | HTTP Request | `{}` vazio | **Foco principal** — GET/POST/PUT/PATCH/DELETE, headers, auth, timeout, retry, idempotência |
| `core.parallel` | Paralelismo | `{}` vazio | Fork/join de branches |
| `core.merge` | Convergência | `{}` vazio | Merge de múltiplos inputs |
| `core.subworkflow` | Sub-workflow | `{}` vazio | Chamada de workflow externo |

### 2.3 Event System (Fase 1.9.2)

- **Endpoint**: `POST /api/v1/events` — recebe JSON, valida Content-Type, limite 1 MiB
- **Modelo**: `NormalizedEvent(event_id, source, event_type, received_at, payload, metadata, correlation_id)`
- **Persistência**: Tabelas `events` + `events_dedup` (chave composta `source + event_id`)
- **Dispatcher**: Handlers por tipo/origem, isolamento de falhas, recovery após restart
- **Segurança**: Bind 127.0.0.1, `[REDACTED]` em logs, sem execução automática (`execution.enabled: false`)

### 2.4 Worker & Persistência

- **WorkflowWorker**: Poll adaptativo, `claim_operation` atômico, leases, backoff exponencial
- **Retry**: `initial_delay`, `max_delay`, `backoff_multiplier` (configurável via `ExecutionSettings.retry`)
- **Idempotência**: `idempotency_key` em `create_execution_with_operation` + tabela `idempotency_keys` (status: `pending` | `processing` | `completed` | `failed` | `retry`, `result_reference` opcional)
- **Recovery**: `recover()` marca `running` → `interrupted`, leases expirados → `retry`, tentativas esgotadas → `failed`
- **Resumação**: `resume_execution()` permite `interrupted` → `running` controlado

### 2.5 Plugin System

- **Descoberta**: Diretórios autorizados, não recursiva, sem execução de código, anti-traversal
- **Validação**: Estrutural (manifestos) + Compatibilidade (versão engine, dependências)
- **Carregamento**: Ordem topológica, `_ScopedNodeRegistry` com rollback parcial
- **Ativação/Desativação**: Operacional (memória), proteção de workflows em andamento, `cascade=True` para dependentes
- **API REST**: 6 endpoints (`list`, `get`, `validate`, `validate_all`, `activate`, `deactivate`)

### 2.6 Tabela `idempotency_keys` (Já Existente)

```sql
CREATE TABLE idempotency_keys (
    id INTEGER PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    operation_type TEXT NOT NULL,
    execution_id TEXT REFERENCES executions(id),
    step_id TEXT REFERENCES execution_steps(id),
    status TEXT NOT NULL,              -- pending | processing | completed | failed | retry
    result_reference TEXT,             -- operation_id se completed
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

**Uso atual**: Workflow execution deduplication via `create_execution_with_operation()` e `enqueue()`.

---

## 3. Lacunas Identificadas

### 3.1 HTTP Request Node (`core.http`) — **Prioridade Máxima**

| Requisito | Estado Atual | Lacuna |
|-----------|--------------|--------|
| Métodos HTTP | Nenhum | GET, POST, PUT, PATCH, DELETE |
| Headers | Nenhum | Headers customizados, Content-Type, Accept |
| Parâmetros | Nenhum | Query params, path params, body |
| Autenticação | Nenhum | Bearer, Basic, API Key, OAuth 2.0 (via credenciais) |
| Timeout | Nenhum | Connection, read, total timeout |
| Resposta estruturada | Nenhum | Status, headers, body (JSON/text/bytes), parsing |
| Erros conexão/HTTP | Nenhum | DNS, timeout, 4xx, 5xx, network errors |
| Limites resposta | Nenhum | Max body size, streaming opcional |
| Retry integrado | Parcial (worker) | Retry no nível do node com política própria |
| Idempotência | Parcial (worker) | Idempotency-Key por request, deduplicação via `idempotency_keys` |

### 3.2 Sistema de Credenciais — **Ausente**

| Requisito | Estado Atual | Lacuna |
|-----------|--------------|--------|
| Armazenamento seguro | Nenhum | SQLite criptografado com AES-256-GCM, KDF Scrypt/Argon2id, Master Key externa |
| Referência em nodes | Nenhum | `credential_ref: "namespace/name"` no config do node |
| Não-exposição em logs | Parcial (`[REDACTED]`) | Redação automática de valores de credenciais + proteção em memória |
| Separação workflow/segredo | Nenhum | Workflows só referenciam IDs, não contêm segredos |
| Provedores futuros | Nenhum | Interface abstraída para HashiCorp Vault, AWS Secrets, Azure Key Vault, etc. |

### 3.3 Política de Retry — **Parcial (apenas Worker)**

| Aspecto | Worker Atual | Necessário no Node HTTP |
|---------|--------------|------------------------|
| Falhas temporárias | ✅ (exceções recuperáveis) | ✅ Mesma classificação |
| Timeout | ✅ (lease expiry) | ✅ Timeout de request/response |
| HTTP 429 | ❌ | ✅ Respeito a `Retry-After` header |
| HTTP 5xx | ❌ | ✅ Retry automático em 500, 502, 503, 504 |
| Backoff exponencial | ✅ | ✅ Configurável por node |
| Limite tentativas | ✅ `max_attempts` | ✅ Configurável por node |
| Retry-After | ❌ | ✅ Parse e espera (segundos ou HTTP-date) |
| Operações não-repetíveis | ✅ `non_retryable` | ❌ **Não classificar todos os métodos de escrita como não-repetíveis automaticamente** |

### 3.4 Idempotência e Deduplicação — **Parcial**

| Cenário | Cobertura Atual | Lacuna |
|---------|----------------|--------|
| Reinicialização (recovery) | ✅ `resume_execution` + steps concluídos | — |
| Timeout de request | ❌ | Idempotency-Key por operação HTTP na tabela `idempotency_keys` |
| Falha comunicação | ❌ | Deduplicação no nível da operação externa |
| Execuções concorrentes | ⚠️ `events_dedup` (apenas eventos) | Chave composta por operação |
| Repetição eventos/webhooks | ✅ `events_dedup` (source+event_id) | — |
| **Diferença crítica** | **Event deduplication** ≠ **Operation idempotency** | Documentar e implementar ambos; **não prometer Exactly-once genérico** |

### 3.5 Condition Node Aprimorado — **Parcial**

| Operador/Recurso | Atual | Lacuna |
|------------------|-------|--------|
| Comparação simples | ✅ 14 operadores | — |
| Expressões AST | ✅ Seguro, limitado | — |
| Valores ausentes (`null`) | ✅ `is_none`/`is_not_none` | Coalescência `??`, default em templates |
| Tipos diferentes | ⚠️ Comparação Python nativa | Coerção explícita (string↔number, etc.) |
| Condições compostas | ✅ `and`/`or`/`not` em expressões | — |
| Acesso profundo aninhado | ✅ Dot notation | Wildcards, array filtering |
| JSONPath / jq-like | ❌ | Para payloads complexos |

### 3.6 Google Sheets Integration — **Ausente**

| Requisito | Estado |
|-----------|--------|
| Autenticação | Service Account (JWT → OAuth2 token) via `credential_ref` |
| Leitura de intervalos | `spreadsheets.values.get` |
| Inserção (append) | `spreadsheets.values.append` |
| Atualização células | `spreadsheets.values.update` / `batchUpdate` |
| Rate limiting | Respeito a quotas (100 req/100s/user, 500 req/100s/project) |
| Erros auth/permissão | 401, 403, token refresh |
| Deduplicação registros | **Não prometer upsert transacional**; documentar condição de corrida READ→WRITE, resposta perdida, reconciliação por identificador único de operação |

---

## 4. Arquitetura Proposta

### 4.1 Princípios Orientadores

1. **Zero-breaking changes**: Manter compatibilidade total com fases 1.8.x–1.9.2
2. **Offline-first**: Funcionar sem internet em cenários críticos (cache, queue local)
3. **Segurança por padrão**: Bind 127.0.0.1, sem segredos em workflows, redação automática, Master Key externa
4. **ARMv7 compatível**: Sem dependências nativas não-validadas, wheels manylinux2014_armv7l onde disponíveis
5. **Extensibilidade**: Interfaces para provedores de credenciais, HTTP clients, planilhas
6. **Observabilidade**: Logs estruturados, métricas, rastreabilidade (correlation_id)
7. **Não assumir garantias do serviço externo**: Idempotência e retry dependem do comportamento do provedor

### 4.2 Diagrama de Camadas (Conceitual)

```
┌─────────────────────────────────────────────────────────────┐
│                      Workflow Definition (YAML)             │
├─────────────────────────────────────────────────────────────┤
│  core.start │ core.task │ core.condition │ core.delay      │
│  core.transform │ core.http │ core.parallel │ core.merge   │
│  core.subworkflow │ core.end │ [plugin nodes]               │
├─────────────────────────────────────────────────────────────┤
│                    ExecutionContext (isolado)               │
│  variables │ node_results │ outputs │ metadata              │
│  + credential_provider (acesso via context.metadata)        │
├─────────────────────────────────────────────────────────────┤
│                    WorkflowEngine (DAG exec)                │
│  topological_order → resolve_inputs → execute_node → persist│
├─────────────────────────────────────────────────────────────┤
│  NodeInterface.execute_sync/async                           │
│  ┌─────────────┬─────────────┬─────────────┬─────────────┐  │
│  │ HTTP Client │ Credential  │ Retry       │ Idempotency │  │
│  │  (httpx)    │  Provider   │  Executor   │   Key Gen   │  │
│  └─────────────┴─────────────┴─────────────┴─────────────┘  │
├─────────────────────────────────────────────────────────────┤
│  SQLite (WAL) → Repositories → Events + Operations + Steps  │
│  + credentials table (encrypted) + credential_keys table    │
└─────────────────────────────────────────────────────────────┘
```

---

## 5. Interfaces e Contratos Revisados

### 5.1 HTTP Client Abstraction

```python
# flowengine/integrations/http/client.py
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

@dataclass(frozen=True, slots=True)
class HTTPRequest:
    method: str  # GET, POST, PUT, PATCH, DELETE
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    json: Any = None
    data: Any = None
    timeout: "TimeoutConfig" = field(default_factory=lambda: TimeoutConfig())
    auth: Optional["AuthConfig"] = None
    idempotency_key: Optional[str] = None

@dataclass(frozen=True, slots=True)
class HTTPResponse:
    status_code: int
    headers: dict[str, str]
    body: Any  # parsed JSON, text, or bytes
    elapsed_ms: int
    request_id: str  # for tracing

@dataclass(frozen=True, slots=True)
class TimeoutConfig:
    connect: float = 10.0
    read: float = 30.0
    total: float = 60.0

@dataclass(frozen=True, slots=True)
class AuthConfig:
    type: str  # "bearer", "basic", "api_key", "custom"
    value: dict[str, Any]  # resolved credential value (never logged)

class HTTPClientInterface(ABC):
    @abstractmethod
    async def request(self, req: HTTPRequest) -> HTTPResponse: ...
    
    @abstractmethod
    def close(self) -> None: ...
```

### 5.2 Credential Provider Interface

```python
# flowengine/integrations/credentials/provider.py
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional

@dataclass(frozen=True, slots=True)
class CredentialRef:
    namespace: str
    name: str
    version: Optional[str] = None  # para rotação

@dataclass(frozen=True, slots=True)
class CredentialValue:
    type: str  # "bearer", "basic", "api_key", "oauth2", "custom"
    value: dict[str, Any]  # conteúdo real (não logado)
    expires_at: Optional[str] = None  # ISO8601
    metadata: dict[str, Any] = field(default_factory=dict)

class CredentialProvider(ABC):
    @abstractmethod
    def get(self, ref: CredentialRef) -> CredentialValue: ...
    
    @abstractmethod
    def list_available(self) -> list[CredentialRef]: ...
    
    @abstractmethod
    def validate_ref(self, ref: CredentialRef) -> bool: ...
```

**Implementações previstas:**
- `SQLiteCredentialProvider` — armazenamento local criptografado (AES-256-GCM + Scrypt/Argon2id)
- `EnvCredentialProvider` — variáveis de ambiente com prefixo `FLOWENGINE_CRED_`
- `VaultCredentialProvider` — HashiCorp Vault (futuro)
- `AWSSecretsProvider` / `AzureKeyVaultProvider` — cloud (futuro)

### 5.3 Retry Policy (Revisada)

```python
# flowengine/integrations/retry/policy.py
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable, Optional
from enum import Enum

class RetryCondition(Enum):
    NETWORK_ERROR = "network_error"
    TIMEOUT = "timeout"
    HTTP_429 = "http_429"
    HTTP_5XX = "http_5xx"
    CUSTOM = "custom"

@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = 3
    initial_delay_seconds: float = 1.0
    max_delay_seconds: float = 60.0
    backoff_multiplier: float = 2.0
    jitter: bool = True
    # Condições que disparo retry
    retry_on: tuple[RetryCondition, ...] = (
        RetryCondition.NETWORK_ERROR,
        RetryCondition.TIMEOUT,
        RetryCondition.HTTP_429,
        RetryCondition.HTTP_5XX,
    )
    # NÃO classificar métodos por padrão — decisão por operação
    # non_retryable_methods REMOVIDO — política é por operação
    respect_retry_after: bool = True
    custom_predicate: Optional[Callable[[Exception], bool]] = None
```

### 5.4 Idempotency Key Generator (Integrada à Tabela Existente)

```python
# flowengine/integrations/idempotency/key.py
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json

@dataclass(frozen=True, slots=True)
class IdempotencyKey:
    key: str
    scope: str  # "workflow", "node", "external"
    ttl_seconds: int = 86400  # 24h default

def generate_idempotency_key(
    workflow_id: str,
    node_id: str,
    execution_id: str,
    request_payload: dict[str, Any],
    *,
    salt: str = ""
) -> IdempotencyKey:
    """Gera chave determinística baseada em identidade da execução + payload."""
    content = json.dumps({
        "workflow": workflow_id,
        "node": node_id,
        "execution": execution_id,
        "payload": request_payload,
        "salt": salt,
    }, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(content.encode()).hexdigest()[:32]
    return IdempotencyKey(key=f"idemp:{digest}", scope="node")
```

---

## 6. Modelo Criptográfico Revisado (Segurança Obrigatória)

### 6.1 Princípios

- **Master Key NUNCA armazenada no SQLite** — fornecida via variável de ambiente `FLOWENGINE_CREDENTIALS_MASTER_KEY` (ou arquivo em `/run/secrets/...`)
- **KDF**: **Scrypt** (preferencial, disponível no stdlib `hashlib.scrypt` Python 3.6+) ou **Argon2id** (via `argon2-cffi` se aceito como dependência). Justificativa: Scrypt no stdlib, sem dependência extra; Argon2id mais resistente a GPU mas requer dependência.
- **KEK** (Key Encryption Key): Derivada da Master Key via KDF + salt armazenado
- **DEK** (Data Encryption Key): Chave aleatória por credencial, criptografada com KEK
- **AES-256-GCM**: Nonce único por operação (12 bytes aleatórios), tag de autenticação
- **Versionamento de chaves**: `key_id` em cada registro + tabela `credential_keys` para rotação
- **Rotação**: Re-encriptação preguiçosa (lazy) na leitura; suporte a múltiplas KEKs ativas
- **Tratamento de erros explícito**: Chave ausente → erro de configuração; chave incorreta → falha de autenticação; ciphertext corrompido → erro de integridade (não expor detalhes)

### 6.2 Schema SQLite (Migração v2)

```sql
-- Migração 002_credentials.sql
CREATE TABLE IF NOT EXISTS credentials (
    id TEXT PRIMARY KEY,                    -- namespace/name
    namespace TEXT NOT NULL,
    name TEXT NOT NULL,
    type TEXT NOT NULL,                     -- bearer, basic, api_key, oauth2, custom
    dek_encrypted TEXT NOT NULL,            -- DEK criptografada com KEK (base64)
    dek_nonce TEXT NOT NULL,                -- nonce usado para criptografar DEK (base64)
    value_encrypted TEXT NOT NULL,          -- valor criptografado com DEK (base64)
    value_nonce TEXT NOT NULL,              -- nonce usado para criptografar valor (base64)
    key_version INTEGER NOT NULL DEFAULT 1, -- versão da KEK usada
    expires_at TEXT,                        -- ISO8601, nullable
    metadata TEXT,                          -- JSON adicional (não sensível)
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(namespace, name)
);

CREATE INDEX idx_credentials_namespace ON credentials(namespace);
CREATE INDEX idx_credentials_expires ON credentials(expires_at);

-- Tabela de versão de chaves de criptografia (KEKs)
CREATE TABLE IF NOT EXISTS credential_keys (
    id INTEGER PRIMARY KEY,
    key_id INTEGER NOT NULL UNIQUE,         -- versão numérica (1, 2, 3...)
    kek_encrypted TEXT NOT NULL,            -- KEK criptografada com Master Key derivada (base64)
    kek_nonce TEXT NOT NULL,                -- nonce (base64)
    kdf_salt TEXT NOT NULL,                 -- salt do KDF (base64)
    kdf_params TEXT NOT NULL,               -- JSON: {"algorithm": "scrypt", "n": 32768, "r": 8, "p": 1}
    is_active INTEGER NOT NULL DEFAULT 0,   -- apenas uma ativa por vez
    created_at TEXT NOT NULL,
    rotated_at TEXT
);
```

### 6.3 Fluxo Criptográfico

```
Master Key (env) ──KDF(Scrypt/Argon2id, salt)──→ KEK
                                                      │
                    ┌───────────────────────────────┘
                    ▼
         credential_keys[key_version].kek_encrypted
                    │
                    ▼
              DEK (aleatória, 32 bytes)
                    │
         ┌──────────┴──────────┐
         ▼                     ▼
   value_encrypted         dek_encrypted
   (AES-256-GCM)           (AES-256-GCM)
   nonce: value_nonce      nonce: dek_nonce
```

### 6.4 Redação e Proteção em Memória

- `monitoring.redact()` já cobre padrões `password|token|api[_-]?key|secret`
- **Extender**: Valores descriptografados em `CredentialValue.value` nunca devem ser logados
- `CredentialValue` deve implementar `__repr__` e `__str__` que retornem `[REDACTED]`
- APIs de credenciais **nunca** retornam valores descriptografados (nem em erros)

---

## 7. Política de Retry Revisada

### 7.1 Classificação de Erros (Por Operação, Não por Método HTTP)

| Categoria | Exceções/HTTP | Retry? | Ação |
|-----------|---------------|--------|------|
| **Network** | DNS, connection refused, reset | ✅ | Backoff exponencial |
| **Timeout** | Connect timeout, read timeout | ✅ | Backoff exponencial |
| **HTTP 429** | Rate limited | ✅ | Respeitar `Retry-After`, senão backoff |
| **HTTP 5xx** | 500, 502, 503, 504 | ✅ | Backoff exponencial |
| **HTTP 4xx** | 400, 401, 403, 404, 422 | ❌ | `non_retryable` — erro imediato |
| **Idempotent POST** | POST **com** `Idempotency-Key` válida | ✅ | Retry seguro (provedor garante idempotência) |
| **Non-idempotent** | POST/PUT/PATCH/DELETE **sem** chave idempotente | ⚠️ **Por operação** | Configurável no node; default: não retry |

**Regra**: Não classificar todos os métodos de escrita como automaticamente não-repetíveis. A decisão depende de:
1. Semântica HTTP do endpoint (ex: PUT idempotente por definição)
2. Comportamento documentado do provedor
3. Presença de `Idempotency-Key` válida
4. Configuração explícita no node (`retry_policy.non_retryable: false`)

### 7.2 RetryExecutor Responsabilidades

- Backoff exponencial com jitter
- Classificação de exceções/respostas HTTP
- Parse e espera de `Retry-After` (segundos ou HTTP-date)
- Respeito a `max_attempts` e `max_delay_seconds`
- Integração com `idempotency_keys` para operações com chave

---

## 8. Fluxos de Idempotência e Retry Revisados

### 8.1 Estados de Idempotência (Tabela `idempotency_keys`)

| Status | Significado | Ação |
|--------|-------------|------|
| `pending` | Chave registrada, operação não iniciada | Prosseguir |
| `processing` | Operação em andamento (lease ativo) | Aguardar ou falhar (concorrência) |
| `completed` | **Resultado confirmado** — response armazenada em `result_reference` | Retornar response cacheada |
| `failed` | **Falha confirmada** — erro final, não haverá retry | Propagar erro |
| `retry` | Falha temporária, retry agendado | Aguardar retry ou falhar se esgotado |

**Não prometer Exactly-once genérico**. A garantia depende de:
- Serviço externo suportar idempotência (ex: Stripe, Google Sheets com `key_column`)
- `Idempotency-Key` ser respeitada pelo provedor
- Ausência de falhas não-recuperáveis entre confirmação local e confirmação remota

### 8.2 Fluxo de Idempotência (Node HTTP)

```
1. Node HTTP recebe config + inputs + ExecutionContext
2. Gera idempotency_key = hash(workflow_id, node_id, execution_id, request_payload)
3. Verifica SQLite idempotency_keys (transação BEGIN IMMEDIATE):
   - Se EXISTS e status=completed → retorna cached response (skip execution)
   - Se EXISTS e status=processing → aguarda lease expirar ou falha (concorrência)
   - Se EXISTS e status=failed → propaga erro confirmado
   - Se EXISTS e status=retry → opcional: aguardar retry ou sobrescrever
   - Se NOT EXISTS → insere status=processing, executa request
4. Em sucesso (2xx): atualiza status=completed, armazena result_reference=operation_id
5. Em falha retryable: atualiza status=retry, agenda re-tentativa via RetryExecutor
6. Em falha non-retryable: atualiza status=failed, propaga erro
```

### 8.3 Integração com Worker Existente

- Worker já usa `idempotency_keys` para `execute_workflow` operations
- Node HTTP usa **a mesma tabela** com `operation_type = "http_request"`
- `step_id` referencia o step do node HTTP na execução
- `result_reference` aponta para `pending_operations.id` ou armazena response serializada

---

## 9. Estratégia Google Sheets Revisada

### 9.1 Autenticação

| Método | Uso Recomendado | Implementação |
|--------|-----------------|---------------|
| **Service Account** | Server-to-server, automatizado | JWT → OAuth2 token, escopo `https://www.googleapis.com/auth/spreadsheets` via `credential_ref` (type=oauth2/service_account) |
| **OAuth 2.0 User** | Acesso em nome de usuário | Authorization Code + Refresh Token (armazenado em Credentials) — **plugin futuro** |

**Decisão**: Service Account como padrão. OAuth 2.0 User como opção avançada via plugin separado.

### 9.2 Node `google.sheets` (Plugin)

```yaml
nodes:
  - id: sheets_read
    type: google.sheets.read
    config:
      credential_ref: "google/sheets-service-account"
      spreadsheet_id: "1abc..."
      range: "A1:Z100"
      major_dimension: "ROWS"
  
  - id: sheets_append
    type: google.sheets.append
    config:
      credential_ref: "google/sheets-service-account"
      spreadsheet_id: "1abc..."
      range: "A1:E"
      value_input_option: "USER_ENTERED"
      insert_data_option: "INSERT_ROWS"
      key_column: "id"  # opcional, para deduplicação
  
  - id: sheets_update
    type: google.sheets.update
    config:
      credential_ref: "google/sheets-service-account"
      spreadsheet_id: "1abc..."
      range: "A2:E2"
      value_input_option: "USER_ENTERED"
```

### 9.3 Rate Limiting e Quotas

| Quota (Google) | Valor | Estratégia |
|----------------|-------|------------|
| Read requests | 100/100s/user | Cache local (TTL configurável, default 60s), batch reads |
| Write requests | 100/100s/user | Batch updates (`batchUpdate`), queue local com coalescência |
| Total requests | 500/100s/project | Respeito global, backoff em 429 via `RetryPolicy` |

### 9.4 Deduplicação — **Sem Promessa de Upsert Transacional**

**Condição de corrida inerente**: READ → verifica existência → WRITE/APPEND não é atômico na API Sheets.

**Cenários documentados**:
1. **Resposta perdida**: Request enviado, resposta não recebida (timeout/rede). Re-execução com mesma `idempotency_key` pode duplicar se provedor não for idempotente.
2. **Concorrência**: Duas execuções simultâneas leem mesmo estado, ambas decidem inserir.
3. **Reconciliação**: Usar `key_column` + hash de linha para detectar divergências em execuções periódicas.

**Estratégia prática**:
- `key_column` designada no config (ex: `id`, `phone`, `email`)
- Append com `key_column` → **primeiro READ** para verificar existência → UPDATE se existe, APPEND se não
- **Não prometer atomicidade** — documentar que falhas parciais exigem reconciliação manual ou job periódico
- `idempotency_key` no node HTTP evita re-execução do node, mas **não garante** efeito único no Sheets se API não for idempotente

---

## 10. API de Credenciais — Segurança Obrigatória

### 10.1 Autorização Administrativa

- **Bind loopback (127.0.0.1) NÃO é autenticação** — é controle de superfície de ataque
- Endpoints de credenciais **requerem autenticação administrativa** (futuro: API key admin, JWT, mTLS)
- Fase 1.9.3: Documentar requisito; implementar controle de acesso básico (ex: header `X-Admin-Token` validado contra env `FLOWENGINE_ADMIN_TOKEN`)

### 10.2 Endpoints

| Endpoint | Método | Descrição | Retorno |
|----------|--------|-----------|---------|
| `/api/v1/credentials` | GET | Listar refs (sem valores) | `[{namespace, name, type, expires_at, metadata}]` |
| `/api/v1/credentials` | POST | Criar/atualizar (valor criptografado no body) | `{namespace, name, type, version, created_at}` |
| `/api/v1/credentials/{namespace}/{name}` | GET | Obter metadados (sem valor) | `{namespace, name, type, version, expires_at, metadata}` |
| `/api/v1/credentials/{namespace}/{name}` | DELETE | Revogar | `204 No Content` |
| `/api/v1/credentials/rotate-key` | POST | Rotacionar KEK (admin) | `{new_key_version, rotated_at}` |

### 10.3 Comportamento Seguro

- **Nunca** retornar valores descriptografados (nem em erros, nem em logs)
- Erros genéricos: `"credential not found"`, `"decryption failed"`, `"unauthorized"`
- Logs: `monitoring.redact()` aplicado a todo payload de request/response
- `CredentialValue.__repr__ = lambda self: "[REDACTED]"`

---

## 11. Dependências Necessárias e Impacto ARMv7

### 11.1 Novas Dependências Propostas

| Dependência | Versão | Justificativa | ARMv7 Wheel? | Obrigatória no Core? |
|-------------|--------|---------------|--------------|---------------------|
| `cryptography` | ≥42.0 | AES-GCM, Scrypt KDF, key derivation | ✅ manylinux2014_armv7l (Rust, wheel disponível) | **Sim** (credenciais) |
| `argon2-cffi` | ≥23.1 | Argon2id KDF (alternativa a Scrypt) | ✅ manylinux2014_armv7l | **Não** (opcional, se preferir Argon2id) |
| `google-api-python-client` | ≥2.100 | Google Sheets API | ✅ pure Python | **Não** (apenas plugin) |
| `google-auth` | ≥2.28 | Service Account / OAuth2 | ✅ pure Python | **Não** (apenas plugin) |

**Nota**: `httpx==0.29.0` **já está instalado** — não é nova dependência.

### 11.2 Validação de Compatibilidade ARMv7 (Não Assumir)

| Verificação | Como Validar |
|-------------|--------------|
| `cryptography` wheel ARMv7 | `pip download cryptography==42.0 --platform manylinux2014_armv7l --python-version 3.13 --abi cp313 --only-binary :all:` e testar import em dispositivo J4 |
| `argon2-cffi` wheel ARMv7 | Mesmo procedimento; se indisponível, usar Scrypt (stdlib) |
| Python 3.13 compatibilidade | Testar suite completa no J4 (ARMv7, kernel 32/64-bit) |
| Memória/performance | Homologação J4 medindo RSS, tempo de startup, execução workflow típico |

**Decisão**: Scrypt (stdlib `hashlib.scrypt`) como KDF padrão — sem dependência extra, disponível Python 3.6+, resistente a memória. Argon2id como opção futura se validado no J4.

### 11.3 Alternativas Zero-Dependency (Se Necessário)

| Necessidade | Stdlib/Atual | Trade-off |
|-------------|--------------|-----------|
| HTTP Client | `httpx` (já instalado) | ✅ Nativo async/sync, HTTP/2, retries |
| Criptografia | `hashlib.scrypt` + `secrets` + `cryptography` (AES-GCM) | AES-GCM não está no stdlib; `cryptography` necessário |

---

## 12. Plano Oficial das Subfases 1.9.3.1 a 1.9.3.7 (Ordem Atualizada)

### 12.1 Subfase 1.9.3.1 — Credenciais e Fundação Criptográfica

**Objetivo**: Implementar armazenamento seguro de credenciais com criptografia robusta, Master Key externa, KDF Scrypt, AES-256-GCM, rotação de chaves.

**Entregáveis**:
1. `flowengine/integrations/credentials/provider.py` — `CredentialProvider` ABC + `CredentialRef`, `CredentialValue`
2. `flowengine/integrations/credentials/sqlite_provider.py` — `SQLiteCredentialProvider` com:
   - KDF Scrypt (`hashlib.scrypt`, n=32768, r=8, p=1) derivando KEK de `FLOWENGINE_CREDENTIALS_MASTER_KEY`
   - DEK aleatória por credencial (32 bytes, `secrets.token_bytes`)
   - AES-256-GCM para DEK e valor, nonce único (12 bytes) por operação
   - Versionamento de chaves via `credential_keys` table
   - Rotação lazy: re-encrypt na leitura se `key_version` desatualizado
   - Tratamento explícito: `MasterKeyNotConfigured`, `DecryptionError`, `KeyVersionMismatch`
3. `flowengine/integrations/credentials/env_provider.py` — `EnvCredentialProvider` (fallback, sem criptografia)
4. `flowengine/integrations/credentials/__init__.py` — factory `get_credential_provider(settings)`
4. Migração SQLite v2: `flowengine/storage/migrations/002_credentials.py` (tabelas `credentials` + `credential_keys`)
5. Integração no `Application.start()` — inicializa provider padrão, valida Master Key se provider SQLite
6. API endpoints admin: `GET/POST/DELETE /api/v1/credentials`, `POST /api/v1/credentials/rotate-key` (bind 127.0.0.1, auth admin)
7. Redação automática: `CredentialValue.__repr__ = "[REDACTED]"`, `monitoring.redact` estendido
8. Testes: `tests/test_credentials.py` (mínimo 25 testes — CRUD, criptografia, rotação, erros, concorrência, redação logs)

**Critérios de Aceitação**:
- ✅ Credenciais criadas via API, armazenadas criptografadas (AES-256-GCM + Scrypt)
- ✅ Master Key **nunca** no SQLite; apenas via env `FLOWENGINE_CREDENTIALS_MASTER_KEY`
- ✅ Workflows referenciam apenas `credential_ref: "namespace/name"`
- ✅ Valores nunca aparecem em logs, workflows YAML, execuções, respostas HTTP
- ✅ Rotação de KEK suportada (múltiplas versões em `credential_keys`, lazy re-encrypt)
- ✅ Provider plugável (interface para Vault/AWS/Azure futuro)
- ✅ Erros: chave ausente, incorreta, ciphertext corrompido → mensagens genéricas, sem vazamento
- ✅ `pip check` limpo, `compileall` limpo, 354+ testes passam

---

### 12.2 Subfase 1.9.3.2 — HTTP Client e Core HTTP Node

**Objetivo**: Implementar `core.http` node usando `httpx` (já instalado) com configuração completa, autenticação via credenciais, timeout, limites.

**Entregáveis**:
1. `flowengine/integrations/http/client.py` — `HTTPClientInterface` + implementação `HttpxClient` (wrapper `httpx.AsyncClient`/`Client`)
2. `flowengine/integrations/http/__init__.py` — exports
3. `flowengine/nodes/http_node.py` — `HTTPNode` implementando `NodeInterface`
4. Config model: `HTTPNodeConfig` (method, url, headers, params, body, auth_ref, timeout, max_body_size, follow_redirects)
5. Registro no `VALID_NODE_TYPES` (já existe `core.http`)
6. Integração com `CredentialProvider` via `ExecutionContext.metadata["credential_provider"]`
7. Testes: `tests/test_http_node.py` (mínimo 20 testes — métodos, headers, auth, timeout, erros, limites, streaming)

**Critérios de Aceitação**:
- ✅ GET/POST/PUT/PATCH/DELETE funcionais
- ✅ Headers, query params, JSON body, form data, multipart
- ✅ Timeout (connect/read/total) respeitado
- ✅ Autenticação via `credential_ref` (Bearer, Basic, API Key, Custom)
- ✅ Resposta estruturada (status, headers, body parsed, elapsed_ms, request_id)
- ✅ Erros de rede/HTTP mapeados para `NodeExecutionResult` failed
- ✅ Limite de resposta (max_body_size configurável, default 10 MiB)
- ✅ `pip check` limpo, `compileall` limpo, 374+ testes passam

---

### 12.3 Subfase 1.9.3.3 — Retry Policy

**Objetivo**: Implementar `RetryExecutor` com backoff, jitter, classificação de erros, `Retry-After`, política por operação.

**Entregáveis**:
1. `flowengine/integrations/retry/policy.py` — `RetryPolicy`, `RetryCondition` (revisados: sem `non_retryable_methods`)
2. `flowengine/integrations/retry/executor.py` — `RetryExecutor`:
   - `execute_with_retry(coro, policy, *, idempotency_key=None, operation_type=None)` 
   - Backoff exponencial com jitter (full jitter: `random.uniform(0, delay)`)
   - Classificação: network, timeout, HTTP 429, 5xx → retryable; 4xx → non-retryable
   - Parse `Retry-After`: segundos (int) ou HTTP-date (RFC 7231)
   - Respeito a `max_attempts`, `max_delay_seconds`
   - Integração com `idempotency_keys` para operações com chave
3. Configuração no `HTTPNodeConfig`: `retry_policy` (opcional, default sensato), `idempotency_key` (opcional, auto-gerada se não fornecida)
4. Testes: `tests/test_http_retry.py` (mínimo 20 testes — classificação, backoff, Retry-After, jitter, exaustão, não-retryable, idempotência)

**Critérios de Aceitação**:
- ✅ Retry em network error, timeout, HTTP 429, 5xx
- ✅ Backoff exponencial com jitter configurável
- ✅ Respeito a `Retry-After` header (segundos ou HTTP-date)
- ✅ **Não classificar métodos por padrão** — decisão por operação via config
- ✅ Idempotência: mesma execução + mesmo payload = uma request externa (se provedor suporta)
- ✅ Concorrência: segunda execução concorrente aguarda lease ou retorna cached
- ✅ `pip check` limpo, `compileall` limpo, 394+ testes passam

---

### 12.4 Subfase 1.9.3.4 — Idempotência Operacional

**Objetivo**: Integrar idempotência HTTP na tabela `idempotency_keys` existente, definindo estados claros (confirmado, falha confirmada, desconhecido).

**Entregáveis**:
1. `flowengine/integrations/idempotency/key.py` — `generate_idempotency_key` (revisada)
2. `flowengine/integrations/idempotency/manager.py` — `IdempotencyManager`:
   - `check_and_reserve(key, operation_type, execution_id, step_id)` → `IdempotencyStatus`
   - `mark_completed(key, result_reference)` 
   - `mark_failed(key, error)`
   - `mark_retry(key, next_retry_at)`
   - Estados: `COMPLETED` (resultado confirmado), `FAILED` (falha confirmada), `UNKNOWN` (processando/retry), `CONFLICT` (concorrência)
3. Integração no `HTTPNode.execute_sync/async`:
   - Gera `idempotency_key` se não fornecida
   - Verifica `IdempotencyManager` antes de request
   - Aplica `RetryExecutor` com política configurada
   - Atualiza estados conforme resultado
4. Documentação explícita: **Exactly-once não garantido genericamente**; depende de provedor externo
5. Testes: `tests/test_http_idempotency.py` (mínimo 15 testes — deduplicação, concorrência, falha confirmada, resultado confirmado, resposta perdida)

**Critérios de Aceitação**:
- ✅ Tabela `idempotency_keys` estendida/usada para `operation_type = "http_request"`
- ✅ Estados claros: `completed` (resultado confirmado), `failed` (falha confirmada), `processing`/`retry` (desconhecido)
- ✅ Concorrência: segunda execução detecta `processing` → aguarda ou falha
- ✅ Falha confirmada (`failed`) propaga erro, não re-tenta
- ✅ Documentação: ausência de suporte idempotente no serviço externo impede garantia genérica
- ✅ `pip check` limpo, `compileall` limpo, 409+ testes passam

---

### 12.5 Subfase 1.9.3.5 — Condition Node Aprimorado

**Objetivo**: Expandir operadores e capacidades do `core.condition` mantendo segurança (sem `eval()`).

**Entregáveis**:
1. Novos operadores em `ConditionNode.OPERATORS`:
   - `matches` / `not_matches` — regex (`re.fullmatch`)
   - `starts_with` / `ends_with` — string prefix/suffix
   - `between` / `not_between` — range numérico/data (inclusivo)
   - `size` — comprimento de list/string/dict
   - `empty` / `not_empty` — falsy/truthy explícito
2. Coalescência em expressões: `{{ var ?? "default" }}` (resolução no template engine)
3. Acesso a arrays: `{{ items[0].name }}`, `{{ items[*].name }}` (projeção — retorna lista)
4. Filtro em arrays: `{{ items[?(@.status=="active")] }}` (sintaxe simplificada, safe)
5. Type coercion explícito: `int({{ var }})`, `float({{ var }})`, `str({{ var }})`, `bool({{ var }})`
6. Testes: expandir `tests/test_core_nodes.py::TestConditionNode` (mínimo 25 novos testes — operadores, coalescência, arrays, coercion, segurança)

**Critérios de Aceitação**:
- ✅ 10+ novos operadores funcionais
- ✅ Coalescência `??` em templates
- ✅ Projeção e filtro de arrays (sintaxe segura, sem eval)
- ✅ Coerção de tipos explícita e segura
- ✅ Segurança mantida: sem `eval()`, AST restrito
- ✅ `pip check` limpo, `compileall` limpo, 434+ testes passam

---

### 12.6 Subfase 1.9.3.6 — Google Sheets Plugin

**Objetivo**: Plugin `google.sheets` com nodes read/append/update, Service Account auth, rate limiting, deduplicação documentada.

**Entregáveis**:
1. Estrutura de plugin: `plugins/google_sheets/`
   - `plugin.yaml` — metadata, deps (`google-auth`, `google-api-python-client`), **opcional** (não auto-load)
   - `plugin.py` — `GoogleSheetsPlugin` implementando `PluginInterface` (lazy imports)
   - `nodes.py` — `SheetsReadNode`, `SheetsAppendNode`, `SheetsUpdateNode`
2. Autenticação: Service Account (JWT) via `credential_ref` (type=oauth2/service_account)
3. Rate limiting: Respeito a quotas, batch automático (`batchUpdate`), cache de reads (TTL 60s default)
4. Deduplicação: `key_column` para READ→UPDATE/APPEND; **documentar condição de corrida, resposta perdida, reconciliação**
5. Erros: 401→refresh token, 403→erro permissão, 429→retry com Retry-After
6. Testes: `tests/test_google_sheets_plugin.py` (mínimo 20 testes, mocks HTTP obrigatórios — sem chamadas reais em CI)

**Critérios de Aceitação**:
- ✅ Plugin descoberto, validado, carregado via PluginManager (lazy load)
- ✅ 3 nodes registrados: `google.sheets.read`, `google.sheets.append`, `google.sheets.update`
- ✅ Leitura de intervalos (A1 notation), major_dimension ROWS/COLUMNS
- ✅ Append com `INSERT_ROWS`/`OVERWRITE`, value_input_option USER_ENTERED/RAW
- ✅ Update de range específico
- ✅ Rate limiting não estoura quotas (teste simulado com mocks)
- ✅ Deduplicação por `key_column` funciona; **documentação de limitações presente**
- ✅ Dependências Google **não** obrigatórias no core (plugin opcional)
- ✅ `pip check` limpo, `compileall` limpo, 454+ testes passam

---

### 12.7 Subfase 1.9.3.7 — Integração E2E, Homologação e Consolidação

**Objetivo**: Validar fluxo completo: Event → Workflow → HTTP/Sheets → Response. Homologação J4 ARMv7 real. Documentação final.

**Entregáveis**:
1. Workflow de exemplo: `examples/webhook_to_sheets.yaml`
   - `POST /api/v1/events` recebe evento WhatsApp
   - `core.condition` filtra mensagens de texto
   - `core.transform` extrai campos
   - `google.sheets.append` insere na planilha
   - `core.http` notifica webhook de confirmação
2. Script de homologação J4: `scripts/homologation_j4_1.9.3.py`
   - Categorias: Credentials, HTTP, Retry, Idempotency, Condition, Sheets, E2E, Recovery
   - 40+ sub-tests (falhas, concorrência, recuperação, segurança, memória)
3. Documentação: `docs/integrations.md`, `docs/credentials.md`, `docs/retry_idempotency.md`
4. Validação J4 ARMv7 real (dispositivo Samsung Galaxy J4 Plus)
5. Atualizações: `AUDIT_REPORT_1.9.3.md`, `CHANGELOG.md`, `ROADMAP.md`, `STATUS.md`, `PENDENCIAS.md`, `HANDOFF.md`
6. `git diff --check` limpo, `pip check` limpo, `compileall` limpo
7. Push branch `feature/flowengine-phase1.9.3` para origin

**Critérios de Aceitação**:
- ✅ Workflow E2E executa sem erros
- ✅ Homologação J4: 40+/40 testes passed
- ✅ Memória < 100 MiB no J4
- ✅ `execution.enabled: false` mantido por padrão
- ✅ API bind `127.0.0.1` preservado
- ✅ Zero segredos em logs/workflows/DB não criptografado
- ✅ ARMv7 validado em dispositivo real (não assumido por wheels)

---

## 13. Critérios de Qualidade e Testes por Subfase

| Subfase | Testes Específicos Obrigatórios | Cobertura de Falha/Concorrência/Segurança |
|---------|--------------------------------|-------------------------------------------|
| 1.9.3.1 | 25+ | Master Key ausente, incorreta, ciphertext corrompido, rotação concorrente, redação logs, provider plugável |
| 1.9.3.2 | 20+ | Timeout conect/read, DNS falha, 4xx/5xx mapping, body > max_size, auth falha, streaming |
| 1.9.3.3 | 20+ | Classificação 429/5xx/4xx, backoff jitter, Retry-After parse, exaustão tentativas, non-retryable config |
| 1.9.3.4 | 15+ | Deduplicação completed, falha confirmada, concorrência processing, resposta perdida, UNKNOWN state |
| 1.9.3.5 | 25+ | Novos operadores, coalescência, array projection/filter, coercion, injeção AST bloqueada |
| 1.9.3.6 | 20+ | Plugin lazy load, auth refresh, quota 429, dedup race condition, resposta perdida, mock-only CI |
| 1.9.3.7 | 40+ | E2E workflow, recovery interrupt, memory J4, bind 127.0.0.1, execução disabled, secrets redaction |

**Requisitos Transversais (Todas Subfases)**:
- ✅ `pip check`: "No broken requirements found"
- ✅ `python -m compileall flowengine/`: sem erros
- ✅ `git diff --check`: sem trailing whitespace, conflitos
- ✅ `execution.enabled: false` preservado
- ✅ API bind `127.0.0.1` preservado
- ✅ Zero segredos em logs/workflows/DB não criptografado
- ✅ ARMv7: validado em dispositivo real (não assumido)
- ✅ Sem merge em `main`
- ✅ Dependências Google **não** no core (apenas plugin opcional)

---

## 14. Riscos Remanescentes e Decisões

### 14.1 Riscos Técnicos

| Risco | Probabilidade | Impacto | Mitigação |
|-------|---------------|---------|-----------|
| `cryptography` wheel ARMv7 indisponível no Python 3.13 | Média | Alto | Fallback: `EnvCredentialProvider` only; documentar; testar download wheel antecipado |
| `argon2-cffi` wheel ARMv7 indisponível | Alta | Baixo | Usar Scrypt (stdlib) como padrão; Argon2id opcional |
| Google Sheets API quota excedida em testes reais | Média | Baixo | Mocks HTTP obrigatórios em CI; testes reais apenas homologação J4 |
| Idempotency key collision (SHA256 truncado 32 chars) | Muito baixa | Médio | 128 bits → probabilidade desprezível; documentar |
| Event deduplication ≠ Operation idempotency confusion | Média | Alto | Nomes de tabelas distintos, documentação explícita, estados claros |
| Plugin `google.sheets` carrega deps pesadas | Baixa | Médio | Lazy import; plugin opcional (não auto-load) |
| Credential rotation durante execução ativa | Baixa | Alto | KEK versioning; lazy re-encrypt on read; não invalida execuções |
| Resposta perdida HTTP → duplicação no serviço externo | Média | Alto | Documentar: idempotência depende do provedor; `Idempotency-Key` não garante se provedor ignora |

### 14.2 Decisões Consolidadas (Não Requerem Aprovação Adicional)

| Decisão | Escolha | Justificativa |
|---------|---------|---------------|
| **KDF** | Scrypt (`hashlib.scrypt`) | Stdlib Python 3.6+, sem deps, resistente a memória, validado ARMv7 |
| **Cifra** | AES-256-GCM via `cryptography` | Autenticado, nonce único, padrão da indústria |
| **Master Key** | Externa (env `FLOWENGINE_CREDENTIALS_MASTER_KEY`) | Nunca no SQLite; rotação via nova env + re-encrypt |
| **HTTP Client** | `httpx` (já instalado 0.29.0) | Sync+async, HTTP/2, retries nativos, wheels ARMv7 |
| **Retry classificação** | Por operação, não por método HTTP | PUT idempotente por semântica; POST com chave idempotente; config explícita |
| **Idempotência** | Estados: confirmed/failed/unknown | Não prometer Exactly-once genérico |
| **Google Sheets** | Plugin opcional, Service Account | Deps não no core; deduplicação best-effort documentada |
| **API Credenciais** | Admin auth obrigatório (header token) | Bind loopback ≠ autenticação |
| **Migração v2** | Automática no startup (`apply_migrations`) | Consistente com v1 |
| **Credential Provider** | Singleton global no `Application` | Acessível via `ExecutionContext.metadata["credential_provider"]` |

### 14.3 Decisões que Requerem Confirmação Explícita

| Decisão | Opções | Recomendação |
|---------|--------|--------------|
| **Argon2id como KDF opcional** | Adicionar `argon2-cffi` vs apenas Scrypt | Apenas Scrypt (stdlib); Argon2id futuro se validado J4 |
| **Admin auth mechanism** | `X-Admin-Token` header vs mTLS vs JWT | `X-Admin-Token` validado contra `FLOWENGINE_ADMIN_TOKEN` env (simples, suficiente) |
| **Idle TTL idempotency_keys** | 24h default vs configurável | 24h default, configurável via `ExecutionSettings.idempotency_ttl_hours` |

---

## 15. Arquivos e Módulos Relevantes

### 15.1 Existentes (Base para 1.9.3)

```
/workspace/Projetos/Aplicativos/FlowEngine/
├── flowengine/
│   ├── api/__init__.py                 # Endpoints REST (workflows, plugins, events, worker)
│   ├── config/__init__.py              # Settings tipados (YAML + env)
│   ├── core/__init__.py                # Application lifecycle, plugin_manager, worker
│   ├── events/
│   │   ├── models.py                   # NormalizedEvent
│   │   ├── repositories.py             # EventRepositories (events + events_dedup)
│   │   ├── dispatcher.py               # EventDispatcher
│   │   └── __init__.py
│   ├── integrations/                   # NOVO DIRETÓRIO (1.9.3)
│   │   ├── http/
│   │   ├── credentials/
│   │   ├── retry/
│   │   └── idempotency/
│   ├── monitoring/__init__.py          # configure_logging, redact
│   ├── nodes/
│   │   ├── interface.py                # NodeInterface ABC
│   │   ├── registry.py                 # NodeRegistry
│   │   ├── core_nodes.py               # 6 core nodes
│   │   └── __init__.py
│   ├── plugins/
│   │   ├── manager.py                  # PluginManager completo
│   │   ├── interface.py                # PluginInterface
│   │   ├── models.py                   # PluginMetadata, etc.
│   │   └── __init__.py
│   ├── runtime/
│   │   ├── engine.py                   # WorkflowEngine
│   │   ├── graph.py                    # WorkflowGraph
│   │   ├── execution_context.py        # ExecutionContext
│   │   └── __init__.py
│   ├── storage/
│   │   ├── __init__.py                 # DatabaseManager
│   │   ├── migrations/__init__.py      # v1 schema
│   │   └── repositories/__init__.py    # Repositories (workflows, executions, steps, operations, idempotency_keys)
│   ├── workflow/
│   │   ├── models.py                   # WorkflowDefinition, VALID_NODE_TYPES
│   │   ├── loader.py
│   │   ├── validator.py
│   │   └── __init__.py
│   └── worker/consumer.py              # WorkflowWorker
├── tests/                              # 19 arquivos, 354 testes
├── scripts/
│   └── homologation_j4_1.9.2.1.py      # Homologação J4 fase anterior
├── plugins/                            # Diretório para plugins locais
├── config/
│   ├── settings.yaml
│   └── logging.yaml
├── STATUS.md
├── ROADMAP.md
├── PENDENCIAS.md
├── HANDOFF.md
├── CHANGELOG.md
├── AUDIT_REPORT.md
└── ARCHITECTURAL_AUDIT_1.9.3.md
```

### 15.2 Novos Arquivos a Criar (1.9.3)

| Subfase | Arquivos Novos |
|---------|----------------|
| 1.9.3.1 | `flowengine/integrations/credentials/provider.py`, `flowengine/integrations/credentials/sqlite_provider.py`, `flowengine/integrations/credentials/env_provider.py`, `flowengine/integrations/credentials/__init__.py`, `flowengine/storage/migrations/002_credentials.py`, `tests/test_credentials.py` |
| 1.9.3.2 | `flowengine/integrations/http/client.py`, `flowengine/integrations/http/__init__.py`, `flowengine/nodes/http_node.py`, `tests/test_http_node.py` |
| 1.9.3.3 | `flowengine/integrations/retry/policy.py`, `flowengine/integrations/retry/executor.py`, `tests/test_http_retry.py` |
| 1.9.3.4 | `flowengine/integrations/idempotency/key.py`, `flowengine/integrations/idempotency/manager.py`, `tests/test_http_idempotency.py` |
| 1.9.3.5 | Modificar `flowengine/nodes/core_nodes.py` (ConditionNode), `tests/test_core_nodes.py` (expandir) |
| 1.9.3.6 | `plugins/google_sheets/plugin.yaml`, `plugins/google_sheets/plugin.py`, `plugins/google_sheets/nodes.py`, `tests/test_google_sheets_plugin.py` |
| 1.9.3.7 | `examples/webhook_to_sheets.yaml`, `scripts/homologation_j4_1.9.3.py`, `docs/integrations.md`, `docs/credentials.md`, `docs/retry_idempotency.md`, atualizações: `STATUS.md`, `ROADMAP.md`, `PENDENCIAS.md`, `HANDOFF.md`, `CHANGELOG.md`, `AUDIT_REPORT_1.9.3.md` |

---

## 16. Próximos Passos Imediatos

1. **Confirmação das decisões pendentes** (Seção 14.3)
2. **Criar branch `feature/flowengine-phase1.9.3.1`** a partir de `feature/flowengine-phase1.9.3`
3. **Implementar Subfase 1.9.3.1** — Credenciais e Fundação Criptográfica
4. **Executar suite completa** — Verificar 354+ testes passam
5. **Iterar subfases sequencialmente** — 1.9.3.2 → 1.9.3.3 → 1.9.3.4 → 1.9.3.5 → 1.9.3.6 → 1.9.3.7
6. **Homologação J4 ARMv7 real** — Quando dispositivo disponível (critério de aprovação da fase)
7. **Push branch consolidada** — `feature/flowengine-phase1.9.3` para origin

---

## 17. Observações Finais

- **Este documento é apenas planejamento** — Nenhuma implementação foi realizada nesta etapa
- **Todas as subfases são sequenciais** — Não iniciar próxima sem validação da anterior
- **ARMv7 é critério de aprovação** — Fase não é "concluída" sem homologação no Samsung Galaxy J4 Plus
- **Segurança não-negociável** — Bind 127.0.0.1, `execution.enabled: false`, redação, criptografia de segredos, Master Key externa
- **Documentação como fonte de verdade** — STATUS, ROADMAP, PENDENCIAS, HANDOFF, CHANGELOG, AUDIT_REPORT devem ser atualizados em cada subfase
- **`httpx` já instalado** — Não adicionar como nova dependência
- **Dependências Google opcionais** — Apenas no plugin, não no core

---

**Fim do Relatório de Auditoria Arquitetural — Fase 1.9.3 (Revisado)**

*Preparado para revisão e aprovação antes de iniciar implementação.*