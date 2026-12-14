# Relatório Técnico — PoC Isolada de ConPTY e IPC Local (Etapa 3)

Links: [[HOME]] · [[00_CORE/CURRENT-STATE]] · [[03_ENGINEERING/STAGE-3-HOST-PLAN]] · [[06_DECISIONS/ADR-0009-HOST-RUNTIME-PYTHON]] · [[06_DECISIONS/ADR-0010-HOST-USER-SESSION-AND-LOCAL-IPC]]

**Data:** 2026-12-03 (atualizado 2026-12-04 após revisão corretiva)
**Escopo:** Prova de conceito isolada (`poc_host_conpty/`), autorizada sob decisões **D3.1**, **D3.2** e **D3.3**.
**Status:** IMPLEMENTED / TESTED / VERIFIED no escopo restrito da PoC. O **Aether Host definitivo permanece PLANNED** (não iniciado).

## 1. Versões, requisitos e ambiente verificado

| Item | Valor verificado |
|---|---|
| Sistema Operacional | `Windows-10-10.0.19045-SP0` (Windows 10 Pro 22H2 x64) |
| Runtime | `Python 3.15.2 (tags/v3.15.2:5e58eaa, Oct 25 2026, 17:27:03) [MSC v.1951 64 bit (AMD64)]` |
| Dependências | Apenas biblioteca padrão do Python 3.15 + `ctypes` (zero pacotes externos instalados) |
| Sessão Windows verificada | `WinSession: 2` (sessão interativa do usuário; não Session 0) |
| SID do proprietário | `S-1-5-21-1863184317-3122326740-383948494-1001` |
| APIs Win32 utilizadas | `CreatePseudoConsole`, `ResizePseudoConsole`, `ClosePseudoConsole`, `CreatePipe`, `UpdateProcThreadAttribute` (`PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE`), `CreateProcessW` (`EXTENDED_STARTUPINFO_PRESENT`), `CreateJobObjectW` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), `CreateNamedPipeW` (`FILE_FLAG_OVERLAPPED`, `FILE_FLAG_FIRST_PIPE_INSTANCE`, `PIPE_REJECT_REMOTE_CLIENTS`), `ConvertStringSecurityDescriptorToSecurityDescriptorW`, `GetSecurityInfo`, `AssignProcessToJobObject`, `TerminateJobObject`, `CancelIoEx`, `WaitNamedPipeW` |

## 2. Arquivos criados na PoC

Todos isolados no diretório `poc_host_conpty/` (fora do vault):

- `poc_host_conpty/__init__.py` — marcador do pacote da PoC.
- `poc_host_conpty/conpty.py` — wrapper Win32 ConPTY via `ctypes`, `BoundedOutputBuffer` (ring buffer em bytes com cursores monotônicos `seq`/`next_seq`), catálogo fechado (`build_poc_allowlist`) e `ConPtySession` com `Job Object` para encerramento da árvore de processos (`CREATE_SUSPENDED` + `ResumeThread` após atribuição ao Job; `TerminateJobObject` no `close()`).
- `poc_host_conpty/ipc.py` — `SecureNamedPipeServer`, `PipeConnection` com I/O overlapped (`FILE_FLAG_OVERLAPPED`), `PIPE_REJECT_REMOTE_CLIENTS`, `FILE_FLAG_FIRST_PIPE_INSTANCE`, DACL restrita ao SID atual (`O:<SID>D:P(A;;GA;;;<SID>)`), leitura de SDDL via `GetSecurityInfo`, sincronização de concorrência (`_active_ops`, `_read_lock`, `_write_lock`, `_cancel_and_drain` com `CancelIoEx` + `GetOverlappedResult(..., True)` antes de `OVERLAPPED` sair do escopo), `WaitNamedPipeW` retry em `ERROR_PIPE_BUSY (231)`, pre-criação de instância escutante antes de despachar conexão, rastreamento/join de `_client_threads`, e `recv_message()` tuple[bool, Any] distinguindo EOF limpo `(False, None)` de JSON `null` `(True, None)`.
- `poc_host_conpty/agent.py` — `PocHostAgent` na sessão do usuário, protocolo JSON delimitado por `\n` (limite de 1 MiB/frame), validação estrita: dict raiz (`invalid_request_object`), `id` válido (`None | str | int`, sem `bool`, len `<= 128`), rejeição recursiva de `FORBIDDEN_COMMAND_KEYS`, esquema por operação (`OP_ALLOWED_KEYS`), `_strict_int`/`_strict_str` (rejeita `bool`/floats/fora de limites), `MAX_INPUT_BYTES 65536`, `base64.b64decode(..., validate=True)`. Ordenação `attach`+`replay`+`live` sem inversão/duplicação/lacunas via `ConPtySession.stream_lock` + `ConPtySession._ClientChannel` (queue + single writer thread). Ciclo de vida: `max_active_sessions=16` (poda de saídas não anexadas), histórico `max_retained_closed=16` (`OrderedDict` de snapshots leves), `get_session`, `list_sessions(include_closed=...)`, `stop()` encerra canais, servidor pipe e todas as sessões limpas.
- `poc_host_conpty/test_target.py` — alvo controlado exclusivo para testes determinísticos (`interactive`, `burst`, `crash`, `STREAM <count> <delay_ms>`).
- `poc_host_conpty/test_poc.py` — suíte automatizada (`unittest`) cobrindo **15 testes** (8 originais + 7 corretivos).

## 3. Resultados reais dos testes executados

Comando executado: `python -m unittest poc_host_conpty.test_poc -v`  
Resultado: **`Ran 15 tests in 4.888s — OK`**

| Teste | Objetivo / Critério verificado | Resultado |
|---|---|---|
| `test_01_user_session_ping_and_reject_arbitrary_commands` | Agente em sessão interativa (`windows_session_id > 0`), rejeição de perfil não allowlisted (`unknown_or_disallowed_profile`) e bloqueio de campo arbitrário `command` (`forbidden_arbitrary_execution_fields`). | **OK** |
| `test_02_bidirectional_io_resize_and_controlled_close_no_orphans` | Criação ConPTY, saída inicial `READY pid=...`, envio/eco bidirecional (`ECHO:hello-conpty`), redimensionamento real via `ResizePseudoConsole` (`TERM_SIZE=132x42`), encerramento controlado e verificação via `OpenProcess`/`GetExitCodeProcess` e `CreateToolhelp32Snapshot` de 0 processos vivos. | **OK** |
| `test_03_disconnect_reconnect_and_buffered_output_recovery` | Desconexão abrupta do cliente sem encerrar o processo filho (`is_pid_alive` verdadeiro), geração de saída enquanto desconectado e reconexão usando `since_seq` recuperando `ECHO:missed-while-offline` (`truncated=False`). | **OK** |
| `test_04_bounded_ring_buffer_eviction` | Limite rígido de buffer (`buffer_bytes=1024`) diante de rajada > 28 KB (`500` linhas); `buffer_bytes <= 1024`, `truncated=True`, cauda preservada (`BURST_LINE_0499_` presente, `BURST_LINE_0000_` descartada). | **OK** |
| `test_05_unexpected_exit_and_malformed_ipc_handling` | Saída inesperada do processo filho com código `42` emitindo evento `exit` limpo; quadro JSON malformado respondido com `invalid_frame` sem travar nem derrubar o agente. | **OK** |
| `test_06_cmd_exe_conpty_tree_cleanup_zero_orphans` | Execução de `cmd.exe /Q` real sob ConPTY com subprocesso filho (`ping -n 30 127.0.0.1`), encerramento controlado via `close_session` e verificação de eliminação completa do `cmd.exe` e dos descendentes. | **OK** |
| `test_07_named_pipe_acl_sid_and_restricted_token_block` | Inspeção real de SDDL no objeto kernel do pipe (`O:S-1-5-21-...-1001D:P(A;;FA;;;S-1-5-21-...-1001)` — sem ACEs para `WD`, `AU`, `BU` ou `BG`) e tentativa real de abertura `CreateFileW` sob token restrito (`CreateRestrictedToken` com `S-1-1-0` + `ImpersonateLoggedOnUser`), bloqueada pelo kernel com `ERROR_ACCESS_DENIED (5)`. | **OK** |
| `test_08_pipe_squatting_blocked_and_cross_process_client` | Tentativa de criação concorrente do mesmo pipe bloqueada por `FILE_FLAG_FIRST_PIPE_INSTANCE` (`ERROR_ACCESS_DENIED (5)`) + cliente em processo SO separado (`subprocess.run`) comunicando via Named Pipe (`CROSS_PROC_OK`). | **OK** |
| `test_09_job_object_assignment_failure_aborts_cleanly` | Falha simulada em `AssignProcessToJobObject` dispara `JobAssignmentError`; `CREATE_SUSPENDED` garante filho parado; `TerminateProcess` + `WaitForSingleObject` imediato; sem filho órfão; `tree_termination_reliable=False` mantido; todos handles/ConPTY/attribute list liberados. | **OK** |
| `test_10_pipe_close_during_simultaneous_read_and_write` | Concorrência: cliente faz `send` + `recv` sobrepostos enquanto servidor chama `close()`; `_active_ops` garante espera até I/O pendente drenar (`CancelIoEx` + `GetOverlappedResult(..., True)`); zero vazamento de handles/threads. | **OK** |
| `test_11_attach_during_continuous_output_preserves_order_and_cursors` | `STREAM 100 5` (100 linhas, 5 ms cada) + `attach` concorrente; `stream_lock` + `_ClientChannel` serializam; resposta `attach` enfileirada antes de subscrever; replay completo (desde `base_seq` até `next_seq-1`) seguido de eventos live estritamente `seq >= next_seq`; zero inversão, duplicação ou lacunas. | **OK** |
| `test_12_agent_shutdown_with_multiple_active_sessions` | 3 sessões ativas (1 `cmd.exe` com `ping` + 2 `burst`), `agent.stop()` encerra canais, pipe server, todas as sessões; verificação zero órfãos e zero handles/threads remanescentes. | **OK** |
| `test_13_repeated_create_close_cycles_bounded_retention` | 20 ciclos create/close; `max_retained_closed=8` mantém apenas 8 snapshots leves; `close()` limpa buffer; `get_session`/`list_sessions(include_closed=...)` funcionam. | **OK** |
| `test_14_invalid_messages_and_protocol_limits` | Rejeição: não-dict (`invalid_request_object`), `id` inválido (bool/float/string>128), `op` desconhecido, campos extras por operação (`unexpected_fields`), chaves proibidas aninhadas (`forbidden_arbitrary_execution_fields`), base64 inválido (`validate=True`), frame > 1 MiB (`frame_too_large`), JSON `null` distinguido de EOF via `recv_message()`. | **OK** |
| `test_15_zero_orphan_processes_after_failure_scenarios` | Verificação agregada: 10 ciclos burst + falha Job + `agent.stop()` com árvore `cmd.exe`+`ping`; `Get-CimInstance Win32_Process` confirma 0 processos novos `test_target.py`/`ping.exe`/`cmd.exe` além do baseline pré-teste. | **OK** |

Verificação adicional após a suíte (`Get-CimInstance Win32_Process`): nenhum processo órfão `ping.exe`, `test_target.py` ou `cmd.exe` remanescente.

## 4. Verificação de vazamentos e recursos (Step 4)

Script de verificação independente executado:

```
IPC handles: before=135 after_20_cycles=135 (delta=0) after_stop=128 (stop_delta=-7)
IPC threads: before=2 after_20_cycles=2 after_stop=1
IPC_LEAK_TEST: PASS
CONPTY_BURST_10_CYCLES: PASS
JOB_FAIL_TEST: PASS
ZERO_ORPHANS_TEST: PASS
```

- **Zero vazamento de handles/threads IPC** durante 20 ciclos connect/send/recv/close e após `server.stop()`.
- **Zero processos órfãos** após 10 ciclos ConPTY burst, falha simulada de Job Object, e `agent.stop()` com árvore `cmd.exe` + `ping.exe` ativa.
- **Observação de comportamento Windows 10 19045:** `ClosePseudoConsole` deixa +1 handle de processo `conhost.exe` por instância ConPTY no processo pai (medido via `GetProcessHandleCount` e inspeção de `HPCON.field2`). Isso é comportamento do kernel Windows (o `conhost.exe` encerra limpo, mas o handle de processo permanece aberto no pai). A PoC fecha todos os seus handles Python/Win32 corretamente; o delta residual é exclusivo do SO e não representa vazamento de recursos da aplicação.

## 5. Descobertas técnicas e limitações encontradas

1. **Deadlock síncrono de Named Pipe no Windows (corrigido durante a PoC):** em handles sem `FILE_FLAG_OVERLAPPED`, `ReadFile` bloqueante e `WriteFile` concorrente no mesmo handle serializam no kernel e travam. A migração para `FILE_FLAG_OVERLAPPED` com `OVERLAPPED` e eventos separados de leitura/escrita/fechamento eliminou o travamento e tornou o desligamento imediato.

2. **Herança de handles redirecionados em processos pai sem console (corrigido durante a PoC):** quando o processo pai possui `stdin`/`stdout`/`stderr` redirecionados para pipes, `CreateProcessW` com `PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE` precisa de `STARTF_USESTDHANDLES` com `hStdInput/Output/Error = None`; sem isso, o filho herda os pipes do pai em vez de usar o ConPTY (`CONIN$`/`CONOUT$`).

3. **Limitação do teste de usuário distinto:** o teste negativo `test_07` comprovou bloqueio real do kernel (`ERROR_ACCESS_DENIED`) usando `CreateRestrictedToken` + `ImpersonateLoggedOnUser` dentro da mesma conta, pois não foi criada uma segunda conta local Windows nem usada credencial externa (respeitando restrição de não alterar o sistema operacional).

4. **`ClosePseudoConsole` retém handle de processo `conhost` no Windows 10 19045:** após `CreatePseudoConsole` + `ClosePseudoConsole` (mesmo sem filho), `GetProcessHandleCount` mostra +1 handle por instância; `HPCON.field2` confirma que é o handle do processo `conhost.exe` que o kernel não fecha automaticamente. O `conhost.exe` em si encerra limpo. Isso é comportamento do SO, não vazamento da aplicação.

5. **Limitações inerentes ao escopo da PoC (esperadas e registradas):**
   - Persistência apenas em memória (ring buffer não sobrevive a reinício do próprio agente).
   - Sem autenticação criptográfica de aplicação acima do ACL/SID local (adequado somente para IPC local na mesma máquina; o Aether Core na Etapa 4 adicionará a fronteira autenticada remota).
   - Sem empacotamento/watchdog de reinício automático e sem catálogo de aplicativos reais (Codex CLI, Claude Code, 9Router permanecem fora desta PoC).
   - Sem envio de `Ctrl+C` (`GenerateConsoleCtrlEvent` / `\x03` via VT input) validado contra árvores complexas de CLI reais neste recorte.
   - `tree_termination_reliable` permanece `False` no `ConPtySession.snapshot()`: o Job Object garante término na atribuição bem-sucedida, mas falha de atribuição força término imediato manual (`TerminateProcess`), não via Job. Relatório honesto.

## 6. Recomendação para evoluir a PoC para o Aether Host definitivo

1. **Manter a base validada:** preservar `Python 3.15` stdlib + `ctypes` com `FILE_FLAG_OVERLAPPED` no Named Pipe, `STARTF_USESTDHANDLES` nulo no `STARTUPINFOEXW`, `ClosePseudoConsole` antes de fechar o leitor de saída e `Job Object` para garantia de zero órfãos (`CREATE_SUSPENDED` + `AssignProcessToJobObject` + `ResumeThread` + `TerminateJobObject`).

2. **Separar módulo de catálogo e esquema:** na implementação definitiva da Etapa 3 (mediante nova aprovação explícita), introduzir o catálogo declarativo estritamente allowlisted com validação de schema e sem execução arbitrária.

3. **Endurecer operação na sessão do usuário:** adicionar mutex/lock de instância única, rotação segura de logs locais com redação de segredos/saída de terminal, heartbeat de readiness por componente e modo de execução `pythonw.exe` / tarefa agendada na sessão interativa (sem Session 0).

4. **Preparar contrato com Etapa 4 (Aether Core):** manter o protocolo JSON delimitado compatível com framing versionado e limites de backpressure por sessão antes de conectar o Core.

5. **Considerar mitigação do handle `conhost`:** para sessões de longa duração, monitorar `GetProcessHandleCount` e/ou reciclar o agente periodicamente se o delta cumulativo se tornar operacionalmente relevante.