# Current State — Project Aether

**Atualizado:** 2026-12-11  
**Fase:** Etapa 3 — **Fase 3.1 (Fundação)**, **Fase 3.2 (Catálogo Allowlisted)**, **Fase 3.3 (Readiness/Métricas)**, **Fase 3.4 (Process Manager)**, **Fase 3.5 (ConPTY Manager)**, **Fase 3.6 (IPC Server)** e **Fase 3.7 (Integração End-to-End) concluídas e verificadas**.  
**Estado de implementação:** PoC isolada `poc_host_conpty/` implementada e testada (`15/15` testes). Fundação do Host (`host/aether_host/`) implementada: configuração validada, modelos imutáveis, ponto de entrada com health check, sinais e encerramento gracioso. **Catálogo Allowlisted** (`catalog.py`, `validators.py`) implementado: carregamento com limite 1 MiB, validação schema raiz, DTO público `CatalogItemPublic`, API interna `_ExecutionConfig`, validação `item_id`/`executable`/`allowed_args`/`persistence_policy`, `load_allowlist()`. **Readiness/Métricas** (`readiness.py`, `metrics.py`) implementados: máquina de estados granular (9 estados), health components, coletor de métricas thread-safe com histórico limitado, snapshots, contadores IPC/launches. **Process Manager** (`process_manager.py`) implementado: lançamento controlado por CatalogItem ID, rastreamento PID/estado, Job Objects com `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | BREAKAWAY_OK | SILENT_BREAKAWAY_OK`, terminação controlada/forçada, monitor de órfãos, cleanup de handles. **ConPTY Manager** (`conpty_manager.py`, `win32.py`) implementado: sessões persistentes ConPTY, ring buffer saída (`BoundedOutputBuffer`), redimensionamento terminal (`ResizePseudoConsole`), reconexão via cursor monótono, tratamento ANSI/CSI/SGR/OSC (`AnsiProcessor`), integração Process Manager, cleanup handles/threads/sessões. **IPC Server** (`ipc_server.py`) implementado: Named Pipe local com ACL/SID owner-only (`D:P` exclusivo SID atual + `PIPE_REJECT_REMOTE_CLIENTS`), protocolo binário length-prefixed (`MAGIC=0xAETH`, VERSION=1), handshake HELLO/HELLO_ACK/HELLO_ACK, ciclo de vida sessão (LAUNCH/ATTACH/DETACH/RESIZE/TERMINATE), I/O full-duplex overlapped I/O thread-safe, integração ConPTY Manager e Process Manager. **Integração End-to-End (Fase 3.7)** validada: 18 testes de integração cobrindo ciclo completo cliente→IPC→catálogo→processo→ConPTY→I/O→encerramento, reconexão, tratamento de erros, limpeza de recursos, concorrência múltiplas sessões, protocol mismatch, health checks e lifecycle do Host. Módulo compartilhado `win32.py` unifica definições ctypes. **282/282** testes host + **15/15** PoC = **297/297** testes passando. Aether Host Fase 3 completo, Aether Core e Aether Mobile seguem `PLANNED`.  
**Fonte de continuidade:** [[00_CORE/MASTER-DEVELOPMENT-PLAN]] · [[03_ENGINEERING/STAGE-3-HOST-PLAN]] · [[03_ENGINEERING/STAGE-3-POC-REPORT]] · [[05_HANDOFF/HANDOFF-CURRENT]]

## Resumo

Direção do produto: console remoto Android para jogos e aplicativos executados no PC Windows. Em 2026-12-02 o Plano Mestre foi reorganizado: Aether Host é Etapa 3 e Wake-on-LAN ficou na Etapa 12. Em 2026-12-03 foram aprovadas as decisões **D3.1** ([[06_DECISIONS/ADR-0009-HOST-RUNTIME-PYTHON]]), **D3.2** ([[06_DECISIONS/ADR-0010-HOST-USER-SESSION-AND-LOCAL-IPC]]) e **D3.3** (escopo restrito à PoC isolada de ConPTY + IPC local). A PoC foi implementada em `poc_host_conpty/` usando apenas Python 3.15.2 stdlib + `ctypes` e validada com 15 testes automatizados reais (8 originais + 7 corretivos da revisão de engenharia). A revisão corretiva da PoC (2026-12-04) fixou 5 findings obrigatórios (Job Object fail-closed, concorrência Named Pipe, ordenação attach/replay, ciclo de vida de sessões, validação de protocolo) e verificou zero vazamentos de handles/threads IPC e zero processos órfãos em cenários normais e de falha. **Fase 3.1 (2026-12-04):** Fundação estrutural do Aether Host implementada em `host/aether_host/` — configuração estrita (`HostConfig` frozen dataclass, `load_config`, `ConfigError`), modelos imutáveis (`CatalogItem`, `SessionInfo`, `HealthInfo`, enums `ItemType`/`SessionState`/`HealthState`), ponto de entrada (`AetherHost`, `main()`, CLI flags `--config`, `--create-config`, `--validate-config`, `--health-check`, `--version`, health check único, sinais SIGINT/SIGTERM, loop principal placeholder, encerramento gracioso). **Revisão corretiva da Fase 3.1 aplicada:** 5 problemas corrigidos (1. CLI `--validate-config` path handling, 2. `_validate_bool` estrito, 3. `HealthInfo.components` imutável, 4. `CatalogItem.from_dict` validação estrita, 5. health check JSON output com `json.dumps`). Todos os 45 testes de fundação passam em Python 3.15.2 no Windows 10 Pro build 19045.

**Fase 3.5 (2026-12-07):** ConPTY Manager implementado completo com:
- `BoundedOutputBuffer`: ring buffer com cursor monótono, `append()`, `read_since()`, `clear()`, `stats()` — suporta reconexão sem perda de dados.
- `AnsiProcessor`: CSI (cursor, erase, SGR, modos), single-char escapes, alternate screen (`?1049h/l`), cursor visibility (`?25h/l`), virtual screen buffers (main + alternate), snapshot para reconexão.
- `ConPtySession`: start/stop, pipes in/out, reader/writer threads deadlock-free, resize, write_input, read_output, close(force_kill), snapshot.
- `ConPtyManager`: launch_session, get_session, list_sessions, remove_session, shutdown_all, max_sessions limit, singleton global.
- Integração Process Manager: ConPTY session cria Job Object próprio com flags `KILL_ON_JOB_CLOSE | BREAKAWAY_OK | SILENT_BREAKAWAY_OK` garantindo árvore de processos.
- `win32.py`: módulo ctypes compartilhado (SECURITY_ATTRIBUTES, COORD, STARTUPINFOEXW, JOBOBJECT_*, HPCON, function prototypes) — elimina conflito de classes duplicadas.

Todos 25 novos testes ConPTY passam + 219 anteriores = 244 testes host OK.

## Direção e decisões aprovadas

- Android como plataforma prioritária para celular e tablet.
- **D3.1 (ADR-0009):** Runtime do Aether Host em Python 3.15 no Windows 10 Pro 22H2 (stdlib + `ctypes` inicialmente, sem dependências extras desnecessárias).
- **D3.2 (ADR-0010):** Agente interativo na sessão do usuário Windows com IPC local protegido por ACL/SID (sem Session 0 e sem serviço Windows nesta fase).
- **D3.3:** Escopo executado limitado à PoC isolada em `poc_host_conpty/`; Aether Host definitivo não iniciado sem nova autorização.
- WoL não bloqueia desenvolvimento inicial; o PC será ligado manualmente até a Etapa 12.

## Implementação e evidências

- `poc_host_conpty/` (PoC isolada ConPTY + Named Pipe ACL/SID): **IMPLEMENTED / TESTED / VERIFIED** em Python 3.15.2 (64-bit) no Windows 10 Pro build 19045 (`python -m unittest poc_host_conpty.test_poc -v` -> `15/15 OK` em `4.888s`). Ver detalhes completos em [[03_ENGINEERING/STAGE-3-POC-REPORT]].
- `host/aether_host/` (Fase 3.1 Fundação + revisão corretiva + Fase 3.2 Catálogo + Fase 3.3 Readiness/Métricas + Fase 3.4 Process Manager + Fase 3.5 ConPTY Manager): **IMPLEMENTED / TESTED / VERIFIED** em Python 3.15.2 (64-bit) no Windows 10 Pro build 19045 (`python -m unittest discover host/tests -v` -> `244/244 OK` em `~10s`). Módulos: `config.py`, `models.py`, `main.py`, `__init__.py`, `catalog.py`, `validators.py`, `readiness.py`, `metrics.py`, `process_manager.py`, `conpty_manager.py`, `win32.py`. Testes: 244 testes totais.
- Aether Host definitivo completo (Fase 3.6+), Aether Core e Aether Mobile: **PLANNED**, não implementados.
- Nenhuma dependência externa instalada; nenhum serviço Windows criado; sem alterações de rede, Tailscale, firewall, BIOS/UEFI ou drivers; sem integração de Codex CLI, Claude Code, 9Router ou streaming gráfico.

## Ambiente revalidado

Consultar [[04_OPERATIONS/ENVIRONMENT-INVENTORY]]. Host Windows 10 Pro 22H2 build 19045 x64 (`WinSession: 2`, Python 3.15.2 64-bit, Git 2.56.0, Android Studio/SDK presentes).

## Próxima tarefa

Iniciar Fase 3.6 — IPC Server: Named Pipe com ACL/SID, protocolo binário, contrato Core, integração com ConPTY Manager para sessões terminais remotas.

## Pendências e bloqueadores

- Fase 3.6 (IPC Server) aguarda implementação: Named Pipe ACL/SID (`D:P` exclusivo SID atual + `PIPE_REJECT_REMOTE_CLIENTS`), protocolo de mensagens, handshake Core, ciclo de vida sessão.
- Validação em conta Windows separada física permanece pendente (na PoC o bloqueio ACL/SID foi comprovado via inspeção SDDL do kernel + `CreateRestrictedToken`).
- Core (Etapa 4), Mobile (Etapas 5–9), Tailscale/J4 e WoL (Etapa 12) permanecem bloqueados até suas etapas aprovadas.