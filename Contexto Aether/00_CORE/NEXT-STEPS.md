# Next Steps — Project Aether

Links: [[HOME]] · [[00_CORE/CURRENT-STATE]] · [[00_CORE/MASTER-DEVELOPMENT-PLAN]] · [[03_ENGINEERING/STAGE-3-POC-REPORT]] · [[05_HANDOFF/HANDOFF-CURRENT]]

## Estado imediato da Etapa 3

- Planejamento completo publicado em [[03_ENGINEERING/STAGE-3-HOST-PLAN]].
- Decisões arquiteturais registradas em [[06_DECISIONS/ADR-0009-HOST-RUNTIME-PYTHON]] (Python 3.15 stdlib + `ctypes`) e [[06_DECISIONS/ADR-0010-HOST-USER-SESSION-AND-LOCAL-IPC]] (agente na sessão do usuário + IPC local ACL/SID).
- **PoC isolada ConPTY + IPC local** (`poc_host_conpty/`) implementada, testada e verificada (`15/15` testes aprovados em `4.888s`, incluindo 7 testes corretivos). Relatório completo em [[03_ENGINEERING/STAGE-3-POC-REPORT]].
- Revisão corretiva executada (2026-12-04): 5 findings obrigatórios fixados, zero vazamentos de handles/threads IPC e zero processos órfãos confirmados em cenários normais e de falha.
- **Fase 3.1 Fundação do Aether Host** (`host/aether_host/`) implementada, revisão corretiva aplicada e verificada: configuração estrita, modelos imutáveis, ponto de entrada com health check/sinais/encerramento gracioso, **45/45** testes aprovados em `1.667s` no Python 3.15.2 Windows 10 Pro 19045. 5 problemas corrigidos.
- **Fase 3.2 Catálogo Allowlisted** (`host/aether_host/catalog.py`, `validators.py`) implementada e verificada: carregamento com limite 1 MiB, validação schema raiz, DTO público `CatalogItemPublic` (sem configs execução), API interna `_ExecutionConfig` (para Process Manager/ConPTY Manager), validação centralizada `item_id`/`executable`/`allowed_args`/`persistence_policy`, `load_allowlist()`. **159 testes de catálogo** + 45 testes fundação = **204/204 testes aprovados** em `~1.7s`.
- **Fase 3.3 Readiness/Métricas** (`host/aether_host/readiness.py`, `metrics.py`) implementada e verificada: máquina de estados granular (9 estados: UNINITIALIZED, INITIALIZING, LOCAL_READY, GUI_SESSION_READY, CORE_CONNECTED, DEGRADED, STOPPING, STOPPED, CRITICAL_ERROR), validação de transições, components health, coletor de métricas thread-safe (histórico limitado 1000 snapshots, contadores lançamentos/IPC/erros, CPU/memória/disco via psutil opcional). **42 testes novos** + 204 anteriores = **246/246 testes** passando.
- **Fase 3.4 Process Manager** (`host/aether_host/process_manager.py`) implementada e verificada: lançamento controlado por CatalogItem ID, rastreamento PID/estado (STARTING/RUNNING/EXITED/ERROR), Job Objects com `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | BREAKAWAY_OK | SILENT_BREAKAWAY_OK` (garante cleanup de árvore de processos), terminação controlada (graciosa com timeout) e forçada (fecha job), monitor de órfãos periódico, cleanup de handles, thread-safe com RLock, singleton global. **15 testes novos** + 204 anteriores = **219/219 testes host** + **15/15 PoC = 234/234** testes passando.
- **Fase 3.5 ConPTY Manager** (`host/aether_host/conpty_manager.py`, `win32.py`) implementada e verificada: sessões persistentes ConPTY, ring buffer saída (`BoundedOutputBuffer`), redimensionamento terminal (`ResizePseudoConsole`), reconexão via cursor monótono, tratamento ANSI/CSI/SGR/OSC (`AnsiProcessor`), integração Process Manager, cleanup handles/threads/sessões. Módulo compartilhado `win32.py` unifica definições ctypes. **25 testes novos** + 219 anteriores = **244/244 testes host** + **15/15 PoC = 259/259** testes passando.
- **Fase 3.6 IPC Server** (`host/aether_host/ipc_server.py`) implementada e verificada: Named Pipe local com ACL/SID owner-only (`D:P` exclusivo SID atual + `PIPE_REJECT_REMOTE_CLIENTS`), protocolo binário length-prefixed (`MAGIC=0xAETH`, VERSION=1), handshake HELLO/HELLO_ACK/HELLO_NACK, ciclo de vida sessão (LAUNCH/ATTACH/DETACH/RESIZE/TERMINATE), I/O full-duplex overlapped I/O thread-safe, integração ConPTY Manager e Process Manager. Módulo compartilhado `win32.py` unifica definições ctypes. **20 testes novos** + 244 anteriores = **264/264 testes host** + **15/15 PoC = 279/279** testes passando.
- **Fase 3.7 Integração End-to-End** implementada e verificada: 18 testes de integração cobrindo ciclo completo cliente→IPC→catálogo→processo→ConPTY→I/O→encerramento, reconexão, tratamento de erros, limpeza de recursos, concorrência múltiplas sessões, protocol mismatch, health checks e lifecycle do Host. Fixes aplicados: LAUNCH handler usa `_get_item_internal()`, ATTACH handler codifica output em base64, LIST_CATALOG itera diretamente sobre `list_items()`, configuração de testes usa `load_config(None)` + `dataclasses.replace()`. **282/282 testes host** + **15/15 PoC = 297/297** testes passando.

## Próxima ação

- Aether Host Fase 3 **COMPLETO**. Próximos passos (requerem aprovação explícita): integração com Aether Core (Etapa 4 - camada lógica comunicação/autenticação/coordenação), Aether Mobile (Etapas 5-9), WoL/serviço Windows/Tailscale, catálogo completo aplicações, Codex CLI/Claude Code.

## Não fazer sem aprovação específica

- Não implementar Fase 3.7 sem nova aprovação explícita (esta fase inclui integração end-to-end, logging, readiness).
- Não integrar Codex CLI, Claude Code ou catálogo completo de aplicativos ainda.
- Não implementar Aether Core (Etapa 4) nem Aether Mobile (Etapas 5–9).
- Não instalar/configurar serviços Windows, Tailscale, firewall, rede, SSH, J4, Sunshine/Moonlight ou WoL.
- Não aceitar execução arbitrária de comandos remotos.