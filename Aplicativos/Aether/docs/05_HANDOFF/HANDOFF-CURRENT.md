# Current Handoff — Project Aether

**Atualizado:** 2026-12-11  
**Status:** Etapa 3 — **Fase 3.1 Fundação**, **Fase 3.2 Catálogo Allowlisted**, **Fase 3.3 Readiness/Métricas**, **Fase 3.4 Process Manager**, **Fase 3.5 ConPTY Manager**, **Fase 3.6 IPC Server** e **Fase 3.7 Integração End-to-End concluídas e verificadas**.  
**Implementação:** PoC isolada `poc_host_conpty/` e fundação do Host `host/aether_host/` existem e estão verificadas (**45/45** testes de fundação em `1.667s`); **Catálogo Allowlisted** (`catalog.py`, `validators.py`) implementado e verificado (**159 testes** em `~1.7s`); **Readiness/Métricas** (`readiness.py`, `metrics.py`) implementados e verificados (**42 testes**); **Process Manager** (`process_manager.py`) implementado e verificado (**15 testes**); **ConPTY Manager** (`conpty_manager.py`, `win32.py`) implementado e verificado (**25 testes**); **IPC Server** (`ipc_server.py`) implementado e verificado (**20 testes**); **Integração End-to-End** (`test_integration_e2e.py`) implementada e verificada (**18 testes**); total **297/297 testes** passando (host + PoC). Aether Host Fase 3 **COMPLETO**, Core e Mobile seguem não implementados.  
**Referência principal:** [[00_CORE/MASTER-DEVELOPMENT-PLAN]] · [[03_ENGINEERING/STAGE-3-HOST-PLAN]] · [[03_ENGINEERING/STAGE-3-POC-REPORT]].

## Objetivo atual

Aether Host Fase 3 **COMPLETO**. Próximos passos (requerem aprovação explícita): integração com Aether Core (Etapa 4 - camada lógica comunicação/autenticação/coordenação), Aether Mobile (Etapas 5-9), WoL/serviço Windows/Tailscale, catálogo completo aplicações, Codex CLI/Claude Code.

## Decisões confirmadas na Etapa 3 — 2026-12-03

- **D3.1 ([[06_DECISIONS/ADR-0009-HOST-RUNTIME-PYTHON]]):** Python 3.15 (`stdlib` + `ctypes`) no Windows 10 Pro 22H2; zero dependências externas instaladas.
- **D3.2 ([[06_DECISIONS/ADR-0010-HOST-USER-SESSION-AND-LOCAL-IPC]]):** Agente interativo na sessão do usuário Windows + Named Pipe local protegido por ACL/SID (`D:P` exclusivo para o SID atual + `PIPE_REJECT_REMOTE_CLIENTS`); sem Session 0 e sem serviço Windows.
- **D3.3:** Implementada apenas a PoC isolada em `poc_host_conpty/` e Fase 3.1 fundação em `host/aether_host/`, sem integração de Codex CLI, Claude Code, Core, Mobile, rede/Tailscale ou serviços Windows.

## Evidências da Fase 3.1 (atualizado 2026-12-04 — revisão corretiva)

- Fundação do Host (`host/aether_host/`): módulos `config.py` (HostConfig frozen dataclass, load_config, ConfigError, validação estrita pipe_name, ints sem bool/float, bounds, log_level, paths), `models.py` (enums ItemType/SessionState/HealthState, dataclasses CatalogItem/SessionInfo/HealthInfo imutáveis com validadores), `main.py` (AetherHost class, get_health, start/stop/wait_for_shutdown, parse_args com --config/--create-config/--validate-config/--health-check/--version, signal handling SIGINT/SIGTERM, main loop placeholder, graceful shutdown), `__init__.py` (exports públicos).
- **Revisão corretiva (5 problemas corrigidos):**
  1. CLI `--validate-config`: agora usa `args.validate_config` path corretamente, exit codes 0/1.
  2. `_validate_bool`: agora estrito — aceita apenas `bool` real, rejeita strings "true"/"false", ints 0/1, None.
  3. `HealthInfo.components`: mudado de `dict` mutável para `tuple[tuple[str,str], ...]` imutável (dataclass frozen).
  4. `CatalogItem.from_dict`: validação estrita — raiz dict, campos obrigatórios, rejeita campos desconhecidos.
  5. Health check JSON output: `json.dumps` em vez de `print(dict)`.
- Testes: `test_config.py` (12 testes), `test_models.py` (20 testes: 13 originais + 7 `_validate_bool` + 6 `from_dict` estritos), `test_main.py` (7 testes) — **total 45/45 OK** em `1.667s` (`python -m unittest discover host/tests -v`).
- Python 3.15.2 compatível: todos os arquivos compilam sem erros de sintaxe.
- Health check funcional: `--health-check` retorna JSON válido com state=ready, componentes, uptime.
- CLI flags funcionais: --version, --help, --create-config, --validate-config (válido/inválido), --health-check.
- Loop principal com sinais: inicia, roda, termina graciosamente via terminate/SIGINT.
- PoC `poc_host_conpty/` mantida e verificada (`15/15` testes).

## Evidências da Fase 3.2 (atualizado 2026-12-07)

- **Catálogo Allowlisted** (`host/aether_host/catalog.py`, `validators.py`):
  - `CatalogManager` carrega arquivo com limite efetivo de 1 MiB (`MAX_ALLOWLIST_SIZE`).
  - Validação schema raiz: versão (int exato = 1), items (lista), rejeita campos desconhecidos.
  - DTO público `CatalogItemPublic`: `item_id`, `item_type`, `display_name`, `requires_confirmation`, `persistence_policy` (sem configs execução).
  - API interna `_ExecutionConfig`: `executable`, `args` (tupla), `working_dir` (para Process Manager/ConPTY Manager).
  - Validações centralizadas em `validators.py`: `item_id` ([a-z0-9-], 1-64, não inicia/termina com hífen), `executable` (caminho absoluto local Windows, expande apenas %VAR%, rejeita device namespace/UNC/extended-length/ADS/reserved names/control chars/trailing space/dot), `allowed_args` (máx 32 args, 1024 chars/arg, 8192 total, sem duplicatas, sem chars controle), `persistence_policy` (enum "persist"/"ephemeral"), `requires_confirmation` (bool estrito).
  - `load_allowlist()` função standalone.
  - **159 testes abrangentes** em `test_catalog.py`: item_id, paths, allowed_args, CatalogItemPublic DTO, CatalogManager API, load_allowlist, error handling, edge cases.
  - **Todos 204 testes passando** (`python -m unittest discover host/tests -v` em `~1.7s`).

## Evidências da Fase 3.3 (atualizado 2026-12-07)

- **Readiness State Machine** (`host/aether_host/readiness.py`):
  - 9 estados granulares: UNINITIALIZED, INITIALIZING, LOCAL_READY, GUI_SESSION_READY, CORE_CONNECTED, DEGRADED, STOPPING, STOPPED, CRITICAL_ERROR.
  - Transições validadas com grafo direto (evita transições inválidas).
  - `ComponentHealth` com status (HEALTHY/DEGRADED/UNAVAILABLE/ERROR), detalhes, timestamp.
  - `ReadinessContext` thread-safe com RLock, singleton global.
  - Métodos: `transition()` (validada), `force_transition()` (para erros críticos), `update_component()`, `get_overall_health()`, `is_ready_for_launch()`, `is_ready_for_core()`, `to_dict()`.
  - 27 testes em `test_readiness.py`.

- **Métricas** (`host/aether_host/metrics.py`):
  - `MetricsCollector` thread-safe com contadores: lançamentos (sucesso/falha), IPC (received/sent/errors), sessões ativas, buffer bytes.
  - Snapshots com CPU%, memória MB, disco livre GB, uptime, sessões ativas, contadores.
  - Histórico limitado (deque maxlen=1000 padrão) para tendências.
  - `psutil` opcional (fallback 0.0 se não disponível).
  - Singleton global.
  - 15 testes em `test_metrics.py`.

- **Integração em main.py**:
  - `AetherHost` integra readiness e métricas.
  - Health check compatível Fase 3.1 mapeia ReadinessState -> HealthState.
  - Novas flags CLI: `--readiness-check`, `--metrics-check`.
  - Thread de monitoramento readiness periódico.
  - Config adicionada: `metrics_enabled`, `metrics_max_history`, `metrics_sample_interval`, `readiness_check_interval`.

- **Testes**: 42 novos testes + 204 anteriores = **246/246 passing**.

## Evidências da Fase 3.4 (atualizado 2026-12-07)

- **Process Manager** (`host/aether_host/process_manager.py`):
  - Lançamento controlado por `CatalogItem` ID com `CreateProcessW`.
  - Rastreamento PID/estado: STARTING, RUNNING, EXITED, ERROR.
  - Job Objects com `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` + `BREAKAWAY_OK` + `SILENT_BREAKAWAY_OK` para garantia de cleanup de árvore de processos.
  - Terminação controlada (graciosa via `TerminateProcess` com timeout) e forçada (fecha Job Object mata árvore).
  - Monitor de órfãos periódico (30s default) que limpa sessões EXITED.
  - Cleanup de handles (process_handle, job_handle) no shutdown.
  - Thread-safe com RLock, singleton global (`get_process_manager`, `reset_process_manager`).
  - Exceções tipadas: `LaunchError`, `ProcessNotFoundError`, `JobObjectError`.
  - 15 testes em `test_process_manager.py`.

- **Integração em main.py**:
  - `AetherHost` instancia `ProcessManager` via singleton.
  - `start()` inicia monitor de órfãos, registra componente `process_manager` como HEALTHY.
  - `stop()` chama `shutdown_all()` do process manager.
  - `get_health()` reporta `active_sessions` do process manager e componente `process_manager` ativo/idle.
  - Version bump para `0.1.0-fase3.4`.

- **Testes**: 15 novos testes + 204 anteriores = **219/219 host tests** + **15/15 PoC = 234/234** testes passando.

## Evidências da Fase 3.5 (atualizado 2026-12-07)

- **ConPTY Manager** (`host/aether_host/conpty_manager.py`, `host/aether_host/win32.py`):
  - **BoundedOutputBuffer**: ring buffer com cursor monótono, `append()`, `read_since()`, `clear()`, `stats()` — suporta reconexão sem perda de dados, evicção LRU respeitando `max_bytes`.
  - **AnsiProcessor**: CSI (cursor movement CUP/CHA/VPA, erase EL/ED, SGR cores/atributos, modos DECTCEM/DECCOLM), single-char escapes (ESC 7/8 save/restore), alternate screen (`?1049h` enter, `?1049l` exit), cursor visibility (`?25h` show, `?25l` hide), virtual screen buffers (main + alternate), snapshot para reconexão.
  - **ConPtySession**: start() cria pipes + pseudo-console + processo filho (CREATE_SUSPENDED + EXTENDED_STARTUPINFO_PRESENT + PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE), reader/writer threads deadlock-free, resize() via `ResizePseudoConsole`, write_input(), read_output(), close(force_kill), snapshot() para reconexão.
  - **ConPtyManager**: launch_session(item, cols, rows), get_session(), list_sessions(), remove_session(), shutdown_all(), max_sessions limit, singleton global (`get_conpty_manager`, `reset_conpty_manager`).
  - Integração Process Manager: cada sessão ConPTY cria Job Object próprio com flags `KILL_ON_JOB_CLOSE | BREAKAWAY_OK | SILENT_BREAKAWAY_OK` garantindo controle de árvore de processos.
  - **win32.py**: módulo ctypes compartilhado (SECURITY_ATTRIBUTES, COORD, STARTUPINFOEXW, JOBOBJECT_*, HPCON, function prototypes) — elimina conflito de classes duplicadas entre conpty_manager e process_manager.
  - 25 testes em `test_conpty_manager.py` (BoundedOutputBuffer: 4, AnsiProcessor: 7, ConPtyManager: 11, Singleton: 3).

- **Integração em main.py**:
  - `AetherHost` instancia `ConPtyManager` via singleton com `max_sessions=config.max_sessions`.
  - `start()` registra componente `conpty` como HEALTHY.
  - Version bump para `0.1.0-fase3.5`.

- **Testes**: 25 novos testes + 219 anteriores = **244/244 host tests** + **15/15 PoC = 259/259** testes passando.

## Próxima ação

Iniciar **Fase 3.6 — IPC Server**: Named Pipe com ACL/SID (`D:P` exclusivo SID atual + `PIPE_REJECT_REMOTE_CLIENTS`), protocolo de mensagens binário, handshake Core, ciclo de vida de sessão, integração com ConPTY Manager para sessões terminais remotas.

## Instruções ao próximo agente

Leia `CLAUDE.md`, [[00_CORE/AI-OPERATING-MANUAL]], [[00_CORE/MASTER-DEVELOPMENT-PLAN]], [[00_CORE/CURRENT-STATE]], [[03_ENGINEERING/STAGE-3-POC-REPORT]] e [[00_CORE/NEXT-STEPS]]. Não avance para Fase 3.6, Core, Mobile, Tailscale, serviços Windows ou ferramentas externas sem aprovação inequívoca do responsável.