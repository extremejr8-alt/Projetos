# Changelog — Project Aether Knowledge Base

Todas as entradas descrevem alterações documentais, salvo indicação explícita de implementação/teste.

## 2026-12-11 — Etapa 3: Fase 3.7 Integração End-to-End concluída e verificada

- Implementada e validada Fase 3.7 (Integração End-to-End) cobrindo ciclo completo cliente→IPC→catálogo→processo→ConPTY→I/O→encerramento:
  - `test_integration_e2e.py`: **18 testes de integração** validando LAUNCH/ATTACH/DETACH/RESIZE/TERMINATE, INPUT/OUTPUT streaming, LIST_CATALOG/GET_CATALOG_ITEM, METRICS, PING/PONG, múltiplas sessões concorrentes, itens inexistentes, sessões inexistentes, shutdown do Host limpando sessões, protocol version mismatch, tipos de mensagem inválidos, health checks, readiness transitions, start/stop múltiplos do Host.
  - Fixes aplicados durante validação:
    - `ipc_server.py:725`: `_handle_launch` agora usa `catalog_manager._get_item_internal()` (retorna `CatalogItem` completo com `executable`, `allowed_args`, `working_dir`) em vez de `get_item()` (retorna `CatalogItemPublic` sem configs de execução).
    - `ipc_server.py:994-1010`: `_handle_list_catalog` itera diretamente sobre `catalog_manager.list_items()` que já retorna tupla de `CatalogItemPublic`, eliminando chamada redundante a `get_item()` por ID.
    - `ipc_server.py:797-805`: `_handle_attach` codifica `data` (bytes) em base64 string para serialização JSON — fixa erro "Object type bytes is not JSON serializable".
    - `test_integration_e2e.py`: testes usam `load_config(None)` + `dataclasses.replace(config, pipe_name=...)` para configuração dinâmica sem arquivo `config.json`; teste INPUT/OUTPUT decodifica base64 de resposta ATTACH.
  - **282/282 testes host passando** + **15/15 PoC = 297/297 testes totais** (`python -m pytest tests/ -x` em ~16s).
  - Aether Host Fase 3 **COMPLETO** — pronto para integração com Aether Core (Etapa 4).

## 2026-12-11 — Etapa 3: Fase 3.6 IPC Server concluída e verificada

- Implementado IPC Server em `host/aether_host/ipc_server.py` (Fase 3.6) usando Python 3.15 stdlib + `ctypes`:
  - Named Pipe local com ACL/SID owner-only: `get_current_user_sid_str()` obtém SID do usuário atual via `OpenProcessToken` + `GetTokenInformation` + `ConvertSidToStringSidW`; `build_owner_only_security_descriptor()` cria SDDL `O:{SID}D:P(A;;GA;;;{SID})` (DACL protegida D:P exclusiva ao SID do usuário) + `PIPE_REJECT_REMOTE_CLIENTS` garante acesso apenas local.
  - Protocolo binário length-prefixed: frame `MAGIC(4)=0x41455448 "AETH" | VERSION(1) | TYPE(1) | REQUEST_ID(4) | PAYLOAD_LEN(4) | FLAGS(2) = 16 bytes header + JSON payload`; `MAX_FRAME_BYTES=1MiB`; `encode_frame()`/`decode_frame()` com validação magic/version/length; `FrameHeader` dataclass com `pack()`/`unpack()`.
  - Handshake Core: `HELLO(0x01)` → `HELLO_ACK(0x02)`/`HELLO_NACK(0x03)` com `protocol_version` e `host_version="0.1.0-fase3.6"`, capabilities list.
  - Ciclo de vida sessão: `LAUNCH/LAUNCH_RESP` (item_id, cols, rows, buffer_bytes → session_id, pid, type), `ATTACH/ATTACH_RESP` (session_id, cursor → data, next_cursor, type), `DETACH`, `RESIZE/RESIZE_RESP`, `TERMINATE/TERMINATE_RESP`.
  - I/O: `INPUT` (base64) → `OUTPUT` streaming; `LIST_CATALOG/GET_CATALOG_ITEM`, `HEALTH_CHECK`, `METRICS`, `LIST_SESSIONS/GET_SESSION`, `PING/PONG`, `ERROR`.
  - `PipeConnection`: full-duplex overlapped I/O thread-safe com `_read_lock`/`_write_lock`/`_state_lock`, rastreamento `_active_ops` + `_ops_cond` para cancelamento coordenado em `close()`, `_cancel_and_drain()` usa `CancelIoEx` + `GetOverlappedResult(..., True)`.
  - `SecureNamedPipeServer`: `_accept_loop` cria instância escutante (`FILE_FLAG_FIRST_PIPE_INSTANCE` primeira, depois sem), `ConnectNamedPipe` overlapped + `WaitForMultipleObjects` (evento conexão + evento stop), pré-cria próxima instância antes de despachar cliente (evita gap de escuta), trata `ERROR_PIPE_CONNECTED` (conexão síncrona) como sucesso.
  - `connect_named_pipe()`: client connection com retry `WaitNamedPipeW` em `ERROR_PIPE_BUSY 231`.
  - `IpcHandler`: integra ConPTY Manager (`get_conpty_manager`) e Process Manager (`get_process_manager`) para dispatch de LAUNCH/ATTACH/DETACH/RESIZE/TERMINATE/INPUT/LIST/GET/HEALTH/METRICS/LIST_SESSIONS/GET_SESSION/PING.
  - `IpcServer`: classe principal integra `SecureNamedPipeServer` + `IpcHandler`, `start()`/`stop()`/`is_running`.
  - `__init__.py` atualizado: exports Fase 3.6 (`IpcServer`, `IpcHandler`, `IpcError`, `PipeConnection`, `SecureNamedPipeServer`, `connect_named_pipe`, `MessageType`, `FrameHeader`, `encode_frame`, `decode_frame`, `ProtocolError`, `MAX_FRAME_BYTES`, `MAGIC`, `VERSION`).
  - `main.py` atualizado: `AetherHost` instancia `IpcServer(config)`, registra componente `ipc` como HEALTHY, version bump `0.1.0-fase3.6`.
- Módulo compartilhado `win32.py` unifica definições ctypes (elimina conflito classes duplicadas).
- Testes novos: `test_ipc_server.py` (**20 testes abrangentes**) cobrindo FrameEncoding (7), MessageTypeEnum (2), IpcHandler (4), SecureNamedPipeServer (3), ProtocolConstants (3), IntegrationWithConptyManager (1).
- **Total 264/264 testes host passando** (`python -m unittest discover host/tests -v` em `~15s`) + **15/15 PoC = 279/279 testes** totais.
- Python 3.15.2 compatível, zero dependências externas.

## 2026-12-07 — Etapa 3: Fase 3.5 ConPTY Manager concluída e verificada

- Implementado ConPTY Manager em `host/aether_host/` (Fase 3.5) usando Python 3.15 stdlib + `ctypes`:
  - `win32.py`: módulo ctypes compartilhado unificando definições (SECURITY_ATTRIBUTES, COORD, STARTUPINFOEXW, JOBOBJECT_*, HPCON, function prototypes) — elimina conflito de classes duplicadas entre conpty_manager e process_manager.
  - `conpty_manager.py`:
    - `BoundedOutputBuffer`: ring buffer com cursor monótono, `append()`, `read_since()`, `clear()`, `stats()` — suporta reconexão sem perda de dados, evicção LRU respeitando `max_bytes`.
    - `AnsiProcessor`: CSI (cursor movement CUP/CHA/VPA, erase EL/ED, SGR cores/atributos, modos DECTCEM/DECCOLM), single-char escapes (ESC 7/8 save/restore), alternate screen (`?1049h` enter, `?1049l` exit), cursor visibility (`?25h` show, `?25l` hide), virtual screen buffers (main + alternate), snapshot para reconexão.
    - `ConPtySession`: start() cria pipes + pseudo-console + processo filho (CREATE_SUSPENDED + EXTENDED_STARTUPINFO_PRESENT + PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE), reader/writer threads deadlock-free, resize() via `ResizePseudoConsole`, write_input(), read_output(), close(force_kill), snapshot() para reconexão.
    - `ConPtyManager`: launch_session(item, cols, rows), get_session(), list_sessions(), remove_session(), shutdown_all(), max_sessions limit, singleton global (`get_conpty_manager`, `reset_conpty_manager`).
    - Integração Process Manager: cada sessão ConPTY cria Job Object próprio com flags `KILL_ON_JOB_CLOSE | BREAKAWAY_OK | SILENT_BREAKAWAY_OK` garantindo controle de árvore de processos.
  - `__init__.py` atualizado: exports Fase 3.5 (`ConPtyManager`, `ConPtySession`, `BoundedOutputBuffer`, `AnsiProcessor`, `get_conpty_manager`, `reset_conpty_manager`, `ConPtyManagerError`, `ConPtyCreationError`, `ConPtyResizeError`, `SessionNotFoundError`, `SessionClosedError`).
  - `main.py` atualizado: `AetherHost` instancia `ConPtyManager` via singleton com `max_sessions=config.max_sessions`, registra componente `conpty` como HEALTHY, version bump `0.1.0-fase3.5`.
- Testes novos: `test_conpty_manager.py` (**25 testes abrangentes**) cobrindo BoundedOutputBuffer (4), AnsiProcessor (7), ConPtyManager (11), Singleton (3).
- **Total 244/244 testes host passando** (`python -m unittest discover host/tests -v` em `~10s`) + **15/15 PoC = 259/259 testes** totais.
- Python 3.15.2 compatível, zero dependências externas.

## 2026-12-07 — Etapa 3: Fase 3.2 Catálogo Allowlisted concluída e verificada

- Implementado Catálogo Allowlisted em `host/aether_host/` (Fase 3.2) usando Python 3.15 stdlib + `ctypes`:
  - `validators.py`: validadores puros sem dependências circulares — `validate_item_id` ([a-z0-9-], 1-64), `expand_percent_vars_only` (apenas %VAR%, rejeita $VAR/${VAR}), `validate_windows_path` (caminho absoluto local Windows, expande %VAR%, normaliza antes de validar, rejeita device namespace/UNC/extended-length/ADS/reserved names/control chars/trailing space/dot), `validate_allowed_args` (máx 32 args, 1024 chars/arg, 8192 total, sem duplicatas, sem controle), `validate_bool` (bool estrito).
  - `catalog.py`: `CatalogManager` carrega arquivo com limite 1 MiB, valida schema raiz (version=1, items lista, sem campos desconhecidos), DTO público `CatalogItemPublic` (item_id, item_type, display_name, requires_confirmation, persistence_policy — **sem configs execução**), API interna `_ExecutionConfig` (executable, args tuple, working_dir — para Process Manager/ConPTY Manager), `load_allowlist()` standalone.
  - `models.py` atualizado: usa validadores centralizados de `validators.py` (resolve import circular via módulo separado).
  - `__init__.py` atualizado: exports Fase 3.2 (`CatalogManager`, `CatalogItemPublic`, `CatalogError`, `_ExecutionConfig`, `load_allowlist`, `ValidationError`).
- Testes expandidos: `test_catalog.py` (**159 testes abrangentes**) cobrindo item_id validation, path validation, allowed_args validation, CatalogItemPublic DTO, CatalogManager API, load_allowlist, error handling, edge cases.
- **Total 204/204 testes passando** (`python -m unittest discover host/tests -v` em `~1.7s`): 45 fundação + 159 catálogo.
- Python 3.15.2 compatível, zero dependências externas.

## 2026-12-04 — Etapa 3: Fase 3.1 Fundação do Aether Host concluída e verificada (com revisão corretiva)

- Implementada fundação estrutural do Aether Host em `host/aether_host/` (Fase 3.1) usando Python 3.15 stdlib + `ctypes`:
  - `config.py`: `HostConfig` frozen dataclass, `load_config()`, `create_default_config_file()`, `ConfigError`, validação estrita (pipe_name `\\.\pipe\...`, ints sem bool/float, bounds, log_level whitelist, paths absolutos).
  - `models.py`: enums `ItemType`/`SessionState`/`HealthState`, dataclasses imutáveis `CatalogItem`/`SessionInfo`/`HealthInfo` com validadores (`item_id` [a-z0-9-], executable absoluto, `allowed_args` lista fixa, `persistence_policy` enum).
  - `main.py`: `AetherHost` class (`state`, `get_health()`, `start()`, `stop()`, `wait_for_shutdown()`), `parse_args()` com flags `--config`, `--create-config`, `--validate-config`, `--health-check`, `--version`, health check único, signal handling SIGINT/SIGTERM, loop principal placeholder, encerramento gracioso.
  - `__init__.py`: exports públicos `load_config`, `HostConfig`, `CatalogItem`, `SessionState`, `HealthState`, `ConfigError`, `ModelError`.
- **Revisão corretiva (5 problemas corrigidos):**
  1. CLI `--validate-config`: agora usa `args.validate_config` path corretamente, exit codes 0/1.
  2. `_validate_bool`: agora estrito — aceita apenas `bool` real, rejeita strings "true"/"false", ints 0/1, None.
  3. `HealthInfo.components`: mudado de `dict` mutável para `tuple[tuple[str,str], ...]` imutável (dataclass frozen).
  4. `CatalogItem.from_dict`: validação estrita — raiz dict, campos obrigatórios, rejeita campos desconhecidos.
  5. Health check JSON output: `json.dumps` em vez de `print(dict)`.
- Testes expandidos: `test_config.py` (12 testes), `test_models.py` (20 testes: 13 originais + 7 `_validate_bool` + 6 `from_dict` estritos), `test_main.py` (7 testes) — **total 45/45 OK** em `1.667s`.
- Python 3.15.2 compatível: todos os arquivos compilam sem erros de sintaxe.
- Health check funcional: `--health-check` retorna JSON válido com state=ready, componentes, uptime.
- CLI flags funcionais: --version, --help, --create-config, --validate-config (válido/inválido), --health-check.
- Loop principal com sinais: inicia, roda, termina graciosamente via terminate/SIGINT.
- PoC `poc_host_conpty/` mantida e verificada (`15/15` testes em `4.888s`).
- Atualizados [[00_CORE/CURRENT-STATE]], [[00_CORE/NEXT-STEPS]], [[05_HANDOFF/HANDOFF-CURRENT]], [[HOME]].

## 2026-12-04 — Etapa 3: Revisão corretiva da PoC ConPTY/IPC concluída e verificada

- Executada revisão corretiva obrigatória da PoC isolada `poc_host_conpty/` fixando 5 findings de engenharia:
  1. Job Object fail-closed (`CREATE_SUSPENDED`, `TerminateJobObject`, `JobAssignmentError`, limpeza imediata).
  2. Concorrência Named Pipe (`_active_ops`, `_cancel_and_drain` com `CancelIoEx` + `GetOverlappedResult(..., True)`, `WaitNamedPipeW` retry em `ERROR_PIPE_BUSY 231`, pre-criação de instância escutante).
  3. Ordenação attach/replay (`stream_lock` + `_ClientChannel` queue + single writer thread, resposta attach antes de subscrever).
  4. Ciclo de vida de sessões (poda `max_active_sessions=16`, histórico `max_retained_closed=16`, snapshots leves, `get_session`/`list_sessions`).
  5. Validação estrita de protocolo (dict raiz, id sem bool/float/len>128, chaves proibidas recursivas, schema por op, `_strict_int`/`_strict_str`, `MAX_INPUT_BYTES 65536`, base64 validate, frame 1 MiB, `recv_message` distinguindo EOF de JSON null).
- Expandida suíte de testes de 8 para **15 testes** (`python -m unittest poc_host_conpty.test_poc -v`): `15/15 OK` em `4.888s`.
- Verificação independente de zero vazamentos: handles/threads IPC delta 0 em 20 ciclos connect/send/recv/close + `server.stop()`; zero processos órfãos novos após 10 ciclos burst + falha Job simulada + `agent.stop()` com árvore `cmd.exe`+`ping` ativa.
- Documentada limitação SO Windows 10 19045: `ClosePseudoConsole` retém +1 handle de processo `conhost.exe` por instância (comportamento do kernel, não vazamento da aplicação).
- Atualizados [[03_ENGINEERING/STAGE-3-POC-REPORT]], [[HOME]], [[00_CORE/CURRENT-STATE]], [[00_CORE/NEXT-STEPS]], [[05_HANDOFF/HANDOFF-CURRENT]].
- Aether Host definitivo continua PLANNED, aguardando nova aprovação explícita.

## 2026-12-03 — Etapa 3: ADRs aprovados (D3.1/D3.2) e PoC isolada ConPTY + IPC local

- Registradas decisões aprovadas em [[06_DECISIONS/ADR-0009-HOST-RUNTIME-PYTHON]] (Python 3.15 stdlib + `ctypes`) e [[06_DECISIONS/ADR-0010-HOST-USER-SESSION-AND-LOCAL-IPC]] (agente na sessão do usuário + IPC local protegido por ACL/SID); atualizado [[06_DECISIONS/ADR-INDEX]].
- Implementada a PoC isolada `poc_host_conpty/` (`conpty.py`, `ipc.py`, `agent.py`, `test_target.py`, `test_poc.py`) usando apenas stdlib do Python 3.15.2 + `ctypes` (sem dependências externas, sem serviço Windows, sem rede/Tailscale).
- Executada suíte `python -m unittest poc_host_conpty.test_poc -v`: `8/8` testes aprovados em `1.946s`, incluindo ConPTY (`cmd.exe` e alvo controlado), I/O bidirecional, resize, desconexão/reconexão com ring buffer limitado, eliminação de árvore via Job Object (zero órfãos), inspeção SDDL e bloqueio kernel (`ERROR_ACCESS_DENIED`) via token restrito.
- Publicado [[03_ENGINEERING/STAGE-3-POC-REPORT]] e atualizados [[HOME]], [[00_CORE/CURRENT-STATE]], [[00_CORE/NEXT-STEPS]] e [[05_HANDOFF/HANDOFF-CURRENT]]. Implementação completa do Aether Host segue aguardando aprovação explícita.

## 2026-12-03 — Etapa 3: especificação e plano técnico completo do Aether Host

- Consolidado plano completo de 12 itens em [[03_ENGINEERING/STAGE-3-HOST-PLAN]] conforme [[00_CORE/AI-OPERATING-MANUAL]], após aprovação da direção e escopo do planejamento (sem autorização de implementação).
- Verificadas políticas oficiais atualizadas: `.NET 8` e `.NET 9` encerraram suporte em 2026-11-10; `.NET 10`/`.NET 11` não cobrem Windows 10 Pro; `CreatePseudoConsole` (ConPTY) requer Windows 10 1809+ (atendido pelo build 19045) com threads dedicadas para I/O síncrono.
- Documentadas comparação de runtime (Python 3.15 vs C#/.NET vs Go), recomendação de agente interativo na sessão do usuário + IPC local com ACL, esquema do catálogo allowlisted, ciclo de vida ConPTY, matriz de testes e pontos de aprovação.
- Atualizados [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]], [[04_OPERATIONS/ENVIRONMENT-INVENTORY]], [[HOME]], [[00_CORE/CURRENT-STATE]], [[00_CORE/NEXT-STEPS]] e [[05_HANDOFF/HANDOFF-CURRENT]]. Nenhum código, projeto ou instalação foi criado.

## 2026-12-02 — Reordenação do roadmap e planejamento da Etapa 3

- Conforme decisão explícita do responsável, movida a Etapa 3 original (Wake-on-LAN/inicialização remota) para a posição final como Etapa 12; Aether Host passa a ser Etapa 3 e Core, Mobile e etapas seguintes avançam uma posição.
- Preservados requisitos, dependências, limitações conhecidas, testes futuros e fluxo de WoL; não foram removidos nem executados. PC será ligado manualmente até a Etapa 12.
- Atualizados Plano Mestre, CURRENT-STATE, NEXT-STEPS, HANDOFF-CURRENT e ENVIRONMENT-INVENTORY; backups `.bak-20261202-reorder` criados antes das edições.
- Documentadas fontes oficiais consultadas sobre suporte .NET no Windows 10 e suporte de Windows no CPython. .NET 10 não é suportado na matriz publicada para Windows 10 Pro; runtime do Host permanece indeciso.
- Plano da Etapa 3 preparado para revisão; não houve implementação, projeto, instalação ou alteração operacional.

## 2026-12-02 — Etapa 3: planejamento documental do Aether Host

- Analisadas fronteiras Host/Core/Mobile, processo Windows interativo vs serviço, IPC, processos, sessões persistentes, ConPTY, readiness, catálogo allowlisted, logs, segurança e integração futura.
- Comparadas opções de runtime sem escolha final: compatibilidade oficial do .NET 10 não inclui Windows 10 Pro; CPython 3.15 documenta Windows 10+.
- Recomendação de estudo: explorar Python como opção no SO atual; manter C#/.NET condicionado a resolver compatibilidade (por exemplo, mudança aprovada de SO/edição). Nenhum runtime instalado; planejamento aguarda aprovação.

## 2026-12-02 — Etapa 2B: inspeção read-only da infraestrutura

- Revalidados Windows 10 Pro build 19045 x64, CPU i3-10100F, DUEX H510 Ver:1.00, GPU RTX 3050 e Wi-Fi Realtek 8811CU USB.
- Confirmados Android Studio/build `AI-262.10968.63.2622.16730706`, JBR 25.0.4, plataformas Android 36.1/37.0, Build Tools 36.0.0/36.1.0, NDK 36.0.0/36.1.0, ADB 37.0.1-15733141 e Git 2.56.0.windows.4.
- Espaço livre observado em volumes lógicos: C: 71,9 GiB, D: 205,7 GiB e E: 68,5 GiB; valores arredondados.
- Android Studio/SDK presentes não comprovam build: não existe projeto nem combinação Gradle/AGP validada.
- C#/.NET permaneceu pendente; nenhum SDK instalado no Windows 10 Pro.
- Nenhuma instalação, atualização, configuração, conexão ou alteração de sistema foi realizada. Sem ações em J4, Tailscale, rede, firewall, BIOS, energia ou drivers.
- Atualizados inventário, estado, próximos passos e handoff; backups `.bak-20261202` criados antes das edições.

## 2026-12-01 — Consolidação da direção Aether 2.0

- Ampliada a visão de streaming de jogos para console remoto unificado de jogos e aplicativos.
- Definidas como direção de produto as experiências de terminal persistente (Codex CLI/Claude Code), web (9Router), streaming gráfico/jogos e desktop remoto.
- Registrado fluxo de splash condicional: PC pronto entra direto; PC desligado confirmado oferece WoL; inacessível apresenta diagnóstico.
- Registrado J4 como relay auxiliar opcional, não dependência obrigatória.
- Incorporado plano mestre de 12 etapas e protocolo de aprovação explícita antes de implementação.
- Atualizados identidade, requisitos, arquitetura, instruções de IA, estado, próximos passos, handoff e navegação.
- Criado ADR-0008 para a direção de console remoto unificado.
- Nenhum código de produto foi criado ou executado nesta atualização documental.
- Nenhum teste de hardware, WoL, streaming ou rede foi executado nesta atualização.

## 2026-11-10/11 — Auditoria e onboarding anteriores

Ver [[AUDIT-REPORT]], [[ONBOARDING-TECHNICAL-REPORT]] e [[05_HANDOFF/STREAMING-DISCONNECTION-INVESTIGATION]] para histórico da preparação documental e pesquisa técnica original.