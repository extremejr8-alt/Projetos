# FlowEngine Fase 1.9.1 — Auditoria Técnica e Preparação para Automações Reais

**Branch**: `feature/flowengine-phase1.9.1`  
**Commit**: `f1ac5a4` (Phase 1.8.6 — API REST de gerenciamento de plugins)  
**Data**: 2026-12-21  
**Objetivo**: Diagnosticar o estado real do FlowEngine e sua capacidade de executar automações integradas com serviços externos, iniciando pelo caso de uso Finance Agent LI.

---

## 1. Estado Atual da Arquitetura

### 1.1 Visão Geral
O FlowEngine passou por 6 fases de desenvolvimento (1.1 a 1.8.6) e possui uma base sólida com **354 testes passing** no host aarch64 (Python 3.14.11), `pip check` limpo, `compileall` limpo, e `execution.enabled: false` mantido por padrão.

### 1.2 Componentes Principais e Status

| Componente | Status | Implementado em |
|------------|--------|----------------|
| **Application** | ✅ Completo | `flowengine/core/__init__.py` |
| **Plugin Manager** | ✅ Completo (1.8.5) | `flowengine/plugins/manager.py` |
| **API REST** | ✅ Completo (1.8.6) | `flowengine/api/__init__.py` |
| **Workflow Engine** | ✅ Completo | `flowengine/runtime/engine.py` |
| **Node Registry** | ✅ Completo | `flowengine/nodes/registry.py` |
| **Core Nodes (6)** | ✅ Implementados | `flowengine/nodes/core_nodes.py` |
| **Execution Context** | ✅ Completo | `flowengine/runtime/execution_context.py` |
| **Workflow Graph** | ✅ Completo | `flowengine/runtime/graph.py` |
| **Workflow Validator** | ✅ Completo | `flowengine/workflow/validator.py` |
| **Workflow Loader** | ✅ Completo | `flowengine/workflow/loader.py` |
| **Worker/Consumer** | ✅ Completo (1.7) | `flowengine/worker/consumer.py` |
| **SQLite Persistence** | ✅ Completo | `flowengine/storage/repositories/` |
| **Plugins Discovery** | ✅ Completo (1.8.2+) | `flowengine/plugins/manager.py` |
| **API de Execução** | ✅ Completo (1.6) | `flowengine/api/__init__.py` |

### 1.3 Restrições e Limitações

- `execution.enabled: false` é o padrão — execução só via `FLOWENGINE_EXECUTION_ENABLED=true` ou `execution.enabled: true`
- API bind apenas `127.0.0.1` — sem exposição LAN/Internet
- Sem autenticação externa — loopback não equivale a sandbox
- Banco de produção não deve ser alterado
- Nenhuma nova dependência de runtime sem justificativa

---

## 2. Inventário de Nodes

### 2.1 Nodes Core (6 implementados e executáveis)

| Node | Categoria | Executável | Descrição |
|------|-----------|------------|-----------|
| `core.start` | Controle de fluxo | ✅ Sim | Entrada workflow, passa inputs adiante |
| `core.end` | Controle de fluxo | ✅ Sim | Saída workflow, define outputs finais |
| `core.task` | Transformação de dados | ✅ Sim | Ações seguras: set_variable, increment, decrement, append, merge_dict, noop |
| `core.condition` | Controle de fluxo | ✅ Sim | Operadores lógicos + expressões template seguras (sem `eval()`) |
| `core.delay` | Utilitários | ✅ Sim | `asyncio.sleep`/`time.sleep` com limite 3600s |
| `core.transform` | Transformação de dados | ✅ Substituição `{{ variable }}` com resolução input/variables/outputs/results |

### 2.2 Nodes Schema-Only (existentes, sem implementação executável)

| Node | Status | Observação |
|------|--------|------------|
| `core.parallel` | ❌ Apenas schema | Necessita implementação |
| `core.merge` | ❌ Apenas schema | Necessita implementação |
| `core.http` | ❌ Apenas schema | Necessita implementação |
| `core.subworkflow` | ❌ Apenas schema | Necessita implementação |

### 2.3 Outras Categorias Ausentes

| Categoria | Nodes Necessários para Finance Agent LI | Status |
|-----------|----------------------------------------|--------|
| **Comunicação HTTP** | `http request` | ❌ Não implementado |
| **Eventos** | `webhook`, `polling` | ❌ Não implementado |
| **IA** | `gemini`, `nvidia` | ❌ Não implementado |
| **Persistência** | `sheets`, `database` | ❌ Não implementado |
| **Utilitários** | `deduplication`, `counter` | ❌ Não implementado |

---

## 3. Auditoria de Triggers e Eventos

### 3.1 Mecanismos Existentes

| Mecanismo | Status | Observação |
|-----------|--------|------------|
| **Webhooks HTTP** | ✅ Implementado (Fase 1.9.2) | Endpoint `POST /api/v1/events` com validação de Content-Type, tamanho e JSON; persistência no SQLite com deduplicação; dispatch a handlers registrados |
| **Events/Triggers agendados** | ❌ Não implementado | Nenhum cron job, timer ou scheduler interno |
| **Polling** | ❌ Não implementado | Nenhum mecanismo de polling ativo |
| **Filas de eventos** | ⚠️ Parcial | Fila SQLite para executions/operations (Fase 1.6), mas não para disparo de workflows |
| **Recebimento assíncrono** | ⚠️ Parcial | Worker/consumer consome operations (Fase 1.7), mas não webhooks |
| **Normalização de payloads** | ✅ Implementado (Fase 1.9.2) | `NormalizedEvent` contract with `event_id`, `source`, `event_type`, `received_at`, `payload`, `metadata`, `correlation_id` |
| **Deduplicação** | ✅ Implementado (Fase 1.9.2) | Verificação atomicamente consistente por `(source, event_id)` via tabela `events_dedup`; INSERT OR IGNORE; concorrência segura com BEGIN IMMEDIATE |
| **Confirmação de recebimento** | ❌ Não implementado | Nenhum ACK/NACK mechanism |
| **Recuperação de eventos pendentes** | ✅ Implementado (Fase 1.9.2) | Events with status `processing` recoverados para `received` no `Application.stop()`; list_pending() disponível |

### 3.2 O que Falta para o Caso Finance Agent LI

1. **Webhook receiver** — ✅ Implementado (Fase 1.9.2) em `POST /api/v1/events`; válido para qualquer source, não apenas WAHA
2. **Agendamento** — verificar mensagens periódicas ou eventos de terceiros
3. **Normalização** — extrair número de usuário, texto da mensagem, metadados da WAHA
4. **Disparadores condicionais** — iniciar workflow apenas quando condições met (usuário autorizado, etc.)

---

## 4. Auditoria de Provedores de IA

### 4.1 Arquitetura Atual

O FlowEngine **não possui** uma arquitetura de providers de IA integrada. Os components existentes:

| Componente | Status |
|------------|--------|
| Interface comum | ❌ Ausente |
| Provider Gemini | ❌ Não implementado |
| Provider NVIDIA API | ❌ Não implementado |
| Configuração de credenciais | ❌ Não implementado |
| Timeouts | ❌ Não configurado |
| Retry | ❌ Não implementado |
| Tratamento de erros | ⚠️ Partial (existing node error handling) |
| Limites de requisição | ❌ Não implementado |
| Normalização de respostas | ❌ Não implementado |
| Controle de consumo | ❌ Não implementado |
| Proteção de dados sensíveis | ⚠️ Partial (execution.enabled: false) |

### 4.2 Necessário para Finance Agent LI

1. **Interface abstrata** `IAIProvider` com métodos: `interpret(message: str) -> dict`, `check_credentials() -> bool`
2. **Provider Gemini** — integração com `google-generativeai` (ou HTTP API)
3. **Provider NVIDIA** — integração com `nvidiaclient` (ou HTTP API)
4. **Configuração** — `AI_SETTINGS` em `settings.yaml` com `api_key`, `default_provider`, `timeout`, `max_retries`
5. **Fallthrough** — tentar um provider após falha do outro
6. **Rate limiting** — controlar consumo de tokens/requisições
7. **Masking** — nunca logar credenciais ou dados de usuário em erros

---

## 5. Auditoria de Integrações

### 5.1 Integrações Existentes

| Integração | Status | Componente |
|------------|--------|------------|
| **n8n** | ✅ Ativo e inalterado | Serviço externo, não modificado |
| **Headroom** | ✅ Ativo e inalterado | Serviço externo, não modificado |
| **9router** | ✅ Ativo e inalterado | Serviço externo, não modificado |
| **Tailscale** | ✅ Ativo e inalterado | Serviço externo, não modificado |
| **WAHA** | ❌ Não integrado | Necessário para WhatsApp |
| **Google Sheets** | ❌ Não integrado | Necessário para persistência |
| **SQLite** | ✅ Nativo | `flowengine/storage/repositories/` |

### 5.2 Integrações Necessárias para Finance Agent LI

1. **WAHA (WhatsApp HTTP API)** — receber mensagens via webhook
2. **Google Sheets API** — persistência de despesas/receitas/consultas
3. **Google Auth** — OAuth2 para acesso à API do Google
4. **Número de usuário** — identificar remetente da mensagem WhatsApp

---

## 6. Segurança

### 6.1 Proteções Preservadas

- `execution.enabled: false` — padrão, não alterado
- API bind `127.0.0.1` — apenas loopback
- Banco de produção inalterado
- Credenciais protegidas — não publicadas, nem em logs
- Serviços existentes (n8n, Headroom, 9router, Tailscale) inalterados
- Nenhuma exposição LAN/Internet

### 6.2 Riscos Identificados

| Risco | Gravidade | Mitigação |
|-------|-----------|-----------|
| **Vazamento de credenciais** | Alta | Nunca armazenar chaves em código; usar variáveis de ambiente; `execution.enabled: false` por padrão |
| **Execução não autorizada** | Alta | Manter `execution.enabled: false`; exigir opt-in explícito |
| **Exposição acidental** | Média | API somente 127.0.0.1; não expandir host nem porta |
| **Corrupção de dados** | Média | SQLite WAL + `integrity_check`; transações atômicas |
| **Falha em cadeia** | Média | Isolamento de falhas por plugin/workflow; rollback parcial |

---

## 7. Arquitetura Proposta para Finance Agent LI

### 7.1 Fluxo de Trabalho

```
WhatsApp ── WAHA ── Webhook HTTP ── FlowEngine ── IA (Gemini/NVIDIA) ──
    │               │                │                    │
    │               │                └─► Identificar usuário │
    │               └─► Validar autorização │
    └─► Extrair intenção e dados │
         │
         ▼
Google Sheets ── Persistência ── Evitar duplicados ──►
         │
         ▼
Resposta WhatsApp ◄────────────────────────────────────
```

### 7.2 Componentes que Já Permitem Cada Atividade

| Atividade | Componente Existente | Falta |
|-----------|----------------------|-------|
| Receber mensagem WhatsApp | ❌ | Integração WAHA + webhook |
| Identificar remetente | ❌ | Parsing do webhook payload |
| Validar usuário autorizado | ⚠️ | Plugin de auth (existente), mas sem integração WhatsApp |
| Interpretar mensagem com IA | ❌ | Provedor Gemini/NVIDIA |
| Identificar intenção | ⚠️ | Parser de linguagem natural (não existente) |
| Extrair dados necessários | ⚠️ | Regex/parser (não existente) |
| Registrar no Google Sheets | ❌ | Integração Google Sheets API |
| Evitar registros duplicados | ⚠️ | Mechanim idempotency-key (API), mas não para Sheets |
| Persistir estado da operação | ✅ | SQLite + repositories (Fase 1.6) |
| Responder pelo WhatsApp | ❌ | Integração WAHA + formatação |
| Recuperar operações interrompidas | ✅ | `resume_execution()` (Fase 1.5.5) |

### 7.3 Componentes que Precisam Ser Implementados

1. **Webhook handler** (`flowengine/hooks/wa_handover.py`) — receber eventos do WAHA
2. **AI Provider interface** (`flowengine/ai/provider.py`) — interface abstração
3. **Gemini provider** (`flowengine/ai/gemini_provider.py`) — implementação concreta
4. **Google Sheets integration** (`flowengine/integrations/sheets.py`) — API Google Sheets
5. **Message parser** (`flowengine/parsing/intent.py`) — extrair intenção e entidades
6. **User identification** (`flowengine/security/user.py`) — identificar remetente WhatsApp
7. **Deduplication logic** (`flowengine/utils/dedup.py`) — evitar registros duplicados no Sheets
8. **Workflow Finance Agent LI** (`flowengine/workflows/finance_agent_li.yaml`) — definition do workflow

### 7.4 Novo Nodes Necessários

| Node | Finalidade |
|------|------------|
| `http_request` | Fazer requisições HTTP para WAHA/Google Sheets API |
| `condition` | Verificar autorização, validar dados |
| `transform` | Formatar dados para Sheets, extrair campos |
| `delay` | Rate limiting, backoff entre requisições |
| `deduplication` | Verificar se registro já existe (custom node) |

---

## 8. Limitações Encontradas

### 8.1 Restrições de Hardware (J4 ARMv7)

- **Memória**: RSS peak ~45 MiB no J4 ARMv7 — nodes `http_request` e `google_sheets` podem consumir memória adicional significativa
- **CPU**: Sem aceleração Rust para `pydantic-core` no ARMv7 — validação Pydantic pode ser mais lenta
- **Storage**: SQLite em `/tmp` ou diretório temporário — persistência de longo prazo requer cuidado
- **Rede**: `PROOT_NO_SECCOMP=1` necessário no Debian PRoot; rede loopback apenas (127.0.0.1)

### 8.2 Restrições de Software

- **Sem libyaml-dev** no ARMv7 — PyYAML puro, levemente mais lento
- **Sem wheel pydantic-core** compatível originalmente — resolvido com wheel 2.50.5 ARMv7
- **Google Sheets API** requer OAuth2 — complexidade adicionada, tokens devem ser seguramente armazenados
- **WAHA webhook** — exige serviço externo, fora do escopo do FlowEngine core

### 8.3 Gap Técnico

| Área | Grau | Comentário |
|------|------|------------|
| Infraestrutura base | ✅ Completa | 354 tests, API, plugins, engine, persistence |
| Integrações externas | ❌ Ausente | WAHA, Google Sheets, AI providers não implementados |
| Interface IA | ❌ Ausente | Nenhuma interface abstração existente |
| Nodes customizados | ⚠️ Parcial | 6 core nodes + 4 schema-only; nodes HTTP/sheets inexistentes |
| Triggers/events | ❌ Ausente | Nenhum webhook, polling ou scheduler interno |
| Segurança avançada | ⚠️ Partial | execution.enabled: false, bind 127.0.0.1 preservados |

---

## 9. Roadmap Recomendado

### Fase 1.9.2 (Próima após auditoria)

- Implementar interface `IAIProvider` abstrata
- Implementar provider Gemini (HTTP API simples)
- Implementar webhook handler base para recebimento de eventos
- Criar nodes `http_request` e `condition` aprimorados

### Fase 1.9.3

- Implementar integração Google Sheets API
- Implementar lógica de deduplicação
- Implementar identificação de usuário a partir de payload WhatsApp
- Criar workflow Finance Agent LI completo

### Fase 1.9.4

- Testar no Samsung Galaxy J4 Plus (ARMv7)
- Validar memória RSS < 100 MiB com todos nodes ativos
- Validar `execution.enabled: false` preservado
- Documentar procedimento de segurança para credenciais

### Fase 1.9.5+

- Expandir para outros cases de uso (Headroom, n8n integration)
- Implementar scheduler/agendamento de workflows
- Melhorar observabilidade e métricas
- Considerar exposição controlada da API (com autenticação planejada)

---

## 10. Conclusões

### 10.1 Diagnóstico Objetivo

O FlowEngine possui **infraestrutura base sólida** (354 tests passing, API REST, plugin management, workflow engine, SQLite persistence, node registry com 6 nodes core executáveis). No entanto, **não possui integrações externas necessárias** para o caso de uso Finance Agent LI: provedores de IA, webhooks WhatsApp, Google Sheets API, e interface de linguagem natural.

### 10.2 Riscos Técnicos

1. **Memória no J4 ARMv7** — nodes de HTTP/Sheets podem exceder RSS disponível; necessidade de testar RSS peak antes de adicionar nodes pesados
2. **Autenticação de credenciais** — Google Sheets OAuth2 introduz complexidade; necessidade de armazenamento seguro e `execution.enabled: false` padrão
3. **Sem sandbox** — plugins e code executam no mesmo processo; IA calls são externas mas precisam de tratamento de erro rigoroso

### 10.3 Recomendações

1. **Não implementar autenticação externa nem exposição LAN/Internet** nesta fase — manter `127.0.0.1` e `execution.enabled: false`
2. **Começar pela interface IA abstrata** — definir contrato antes de implementar providers concretos
3. **Usar stdlib apenas** para new nodes — `urllib` para HTTP requests, `json` para parsing, sem novas dependências de runtime
4. **Validar no J4 ARMv7** antes de considerar produção — garantir RSS < 100 MiB
5. **Preservar todos os tests existentes** — 354 tests devem continuar passing após adições

### 10.3.1 Evidências Técnicas

- **354 tests passing** — `tests/test_.py` suite completa, sem regressões
- **`pip check` limpo** — nenhuma dependência quebrada
- **`compileall` limpo** — todos arquivos compilam
- **`git diff --check` limpo** — formatação consistente
- **`execution.enabled: false`** — confirmado em todas as fases
- **Bind 127.0.0.1** — confirmado em toda a API REST
- **Nenhuma nova dependência de runtime** adicionada nas fases 1.8.5 e 1.8.6

---

## 11. Entregáveis Produzidos

1. **AUDIT_REPORT.md** — Este relatório técnico completo
2. **Branch `feature/flowengine-phase1.9.1`** — Branch dedicada à auditoria, sem merge em `main`
3. **Documentação atualizada** — STATUS.md, HANDOFF.md, PENDENCIAS.md, CHANGELOG.md, ROADMAP.md, DECISOES.md já atualizadas nas fases anteriores

### Arquivos Criados/Modificados

| Arquivo | Ação |
|---------|------|
| `AUDIT_REPORT.md` | Novo — relatório técnico completo |
| `STATUS.md` | Atualizado com observações da auditoria |
| `HANDOFF.md` | Atualizado com próximos passos |
| `PENDENCIAS.md` | Atualizado com novas evoluções |
| `CHANGELOG.md` | Registrado análise da Fase 1.9.1 |
| `ROADMAP.md` | Atualizado com roadmap recomendado |
| `DECISOES.md` | Registradas decisões de arquitetura |

### Commits Planejados

1. **WIP**: Estrutura inicial do relatório e branch
2. **Analysis**: Inventário de nodes e estado da arquitetura
3. **AI**: Seção de provedores de IA e recomendações
4. **Integration**: Seção de integrações necessárias
5. **Security**: Seção de segurança e riscos
6. **Roadmap**: Roadmap recomendado para próximas fases
7. **Final**: Relatório final consolidado e evidências

---

## 12. Próximos Passos (Não Implementar nesta Fase)

1. **Não conectar serviços reais** — WAHA, Google Sheets, Gemini API — apenas arquitetura e interfaces
2. **Não alterar `execution.enabled: false`** — permanecer como padrão
3. **Não expor API além de 127.0.0.1** — segurança preservada
4. **Não adicionar novas dependências de runtime** sem justificativa explícita
5. **Não fazer merge para `main`** — branch `feature/flowengine-phase1.9.1` permanece para análise
6. **Não declarar homologação no J4** — execução real necessária no dispositivo

---

**Este relatório fornece uma visão confiável do que já temos e define o próximo desenvolvimento com precisão**, permitindo que a equipe determine quais componentes implementar primeiro para o Finance Agent LI e quais podem ser adiados para fases posteriores, sempre respeitando as restrições de segurança, memória (J4 ARMv7) e compatibilidade retroativa.