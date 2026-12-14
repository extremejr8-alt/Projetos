# Etapa 3 — Plano Técnico de Planejamento do Aether Host

Links: [[HOME]] · [[00_CORE/MASTER-DEVELOPMENT-PLAN]] · [[00_CORE/AI-OPERATING-MANUAL]] · [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]] · [[04_OPERATIONS/ENVIRONMENT-INVENTORY]] · [[03_ENGINEERING/TEST-STRATEGY]]

> **Status:** `PLANNED` (planejamento detalhado para aprovação).  
> **Restrição ativa:** a direção e o escopo do planejamento foram aprovados em 2026-12-02/03, **sem autorização para implementar**. Nenhum código, projeto, repositório, SDK, serviço Windows ou alteração de sistema foi criado ou autorizado por este documento.

---

## 1. Objetivo

Especificar a arquitetura técnica, os contratos de fronteira, as decisões pendentes, o plano de execução e os critérios de verificação do **Aether Host** (agente local Windows) antes de qualquer escrita de código ou instalação, garantindo compatibilidade comprovada com o host atual (**Windows 10 Pro 22H2 build 19045 x64**), segurança por padrão e isolamento estrito frente às etapas seguintes.

## 2. Estado atual encontrado com evidências

Fontes: [[04_OPERATIONS/ENVIRONMENT-INVENTORY]] e consultas oficiais registradas em 2026-12-02/2026-12-03.

- **Sistema operacional:** Windows 10 Pro, versão 22H2, build 19045, x64 (revalidado em 2026-12-02 via `Win32_OperatingSystem`).
- **Hardware principal:** Intel Core i3-10100F, placa-mãe DUEX H510 Ver:1.00, NVIDIA GeForce RTX 3050, Wi-Fi Realtek 8811CU USB ativo, volumes C: (71,9 GiB livres), D: (205,7 GiB), E: (68,5 GiB).
- **Código Aether Host existente:** nenhum arquivo, solução, projeto ou repositório Git do Aether encontrado no diretório de trabalho (`Is a git repository: false`).
- **Runtimes no host:**
  - `Python 3.15.2` presente no `PATH` (revalidado via `python --version`). Documentação oficial do CPython 3.15 informa suporte para **Windows 10 e posterior** (`docs.python.org/3.15/using/windows.html`).
  - `Node.js 26.13.0` presente no `PATH`.
  - `.NET SDK` (`dotnet`) **não encontrado** no `PATH` e não instalado.
- **Compatibilidade oficial .NET verificada em 2026-12-03:**
  - `.NET 8` e `.NET 9` encerraram suporte em **10 de novembro de 2026** (`dotnet.microsoft.com/platform/support/policy/dotnet-core`).
  - `.NET 10` (LTS até 2028-11-14) e `.NET 11` (STS até 2028-11-14) restringem suporte Windows 10 na matriz oficial às edições **LTSC e Enterprise** (`learn.microsoft.com/en-us/dotnet/core/install/windows`, atualizado em 2026-11-30). **Windows 10 Pro não consta como suportado.**
- **Capacidade ConPTY nativa:** `CreatePseudoConsole` (`Kernel32.dll`) exige no mínimo **Windows 10 1809 (build 17763)** (`learn.microsoft.com/en-us/windows/console/createpseudoconsole`). O build 19045 do host atende nativamente ao requisito de API.

## 3. Escopo incluído e fora de escopo

### Incluído no planejamento (e na futura execução, somente se aprovada)

- Escolha fundamentada de runtime/linguagem compatível com Windows 10 Pro 22H2.
- Definição do modelo de execução no Windows (sessão interativa do usuário vs serviço Windows vs híbrido) e canal IPC local.
- Máquina de estados de **readiness** e diagnóstico local (sem confundir timeout/inacessibilidade com PC desligado).
- Esquema de catálogo **allowlisted** local e contrato de inicialização por IDs opacos.
- Gerenciamento de ciclo de vida de processos e sessões persistentes (sobrevivência à desconexão, cancelamento, encerramento controlado, limpeza de órfãos).
- Especificação e plano de validação de terminal interativo via **Windows ConPTY** (I/O em threads separadas, UTF-8/VT, resize, ring buffer limitado, reconexão).
- Coleta mínima de métricas locais e logs estruturados sem segredos.
- Delimitação explícita de requisitos e interface de entrada que o Host exporá ao **Aether Core** (Etapa 4).
- Estratégia de testes unitários, integração local e testes negativos de segurança.

### Fora de escopo da Etapa 3

- **Não criar código, projetos, soluções ou repositórios** durante esta fase documental.
- **Não instalar SDKs, runtimes ou dependências** nem alterar serviços Windows, registro ou tarefas agendadas.
- **Não alterar rede, firewall, Tailscale, SSH, J4, BIOS/UEFI, energia ou drivers.**
- **Não instalar ou configurar Sunshine/Moonlight** (Etapa 8).
- **Não implementar Aether Core** (Etapa 4), **Aether Mobile** (Etapas 5–6), integrações completas Claude Code / Codex CLI / 9Router (Etapa 7), painel amplo (Etapa 9), distribuição final (Etapa 11) ou **Wake-on-LAN** (Etapa 12). O PC continua sendo ligado manualmente até a Etapa 12.

## 4. Pré-requisitos e dependências

1. **Aprovação explícita do responsável** para as decisões técnicas abaixo (registradas em ADR antes de codificar).
2. **Aprovação específica de execução** caso o responsável decida avançar para PoC técnico isolado ou implementação da Etapa 3.
3. **Dependências futuras (apenas documentadas na Etapa 3):**
   - **Etapa 4 (Core):** definirá identidade de dispositivos, pareamento, tokens/chaves e transporte externo (incluindo Tailscale); o Host apenas define a interface local esperada.
   - **Etapa 7 (Integrações):** consumirá o ConPTY/sessões do Host para Claude Code / Codex CLI e validará acesso web local ao 9Router.
   - **Etapa 8 (Streaming):** integrará Sunshine/Moonlight por contrato separado e validado (incluindo licença GPL-3.0).
   - **Etapa 12 (WoL):** ligará o PC remotamente; até lá o Host opera assumindo inicialização manual do Windows.

## 5. Decisões técnicas necessárias, opções e consequências

### D3.1 — Linguagem e runtime do Aether Host

| Critério | Opção A: Python 3.15 (já presente) | Opção B: C# / .NET 10 | Opção C: Go (alternativa estática) |
|---|---|---|---|
| **Suporte oficial no Win 10 Pro 22H2** | **Sim** (CPython 3.15 suporta Win 10+) | **Não** (.NET 10/11 exigem Win 10 LTSC/Enterprise ou Win 11; .NET 8/9 em EOS 2026-11-10) | **Sim** (binário nativo Win32; suporte Win 10+) |
| **Estado no ambiente** | `3.15.2` instalado no PATH | Não instalado; bloqueado por matriz oficial | Não instalado; exigiria toolchain |
| **Acesso Win32 / ConPTY** | `ctypes` sobre `Kernel32.dll` ou `pywinpty` (avaliar dependência nativa) | P/Invoke nativo + ecossistema Windows maduro | `golang.org/x/sys/windows` + ConPTY nativo sem runtime externo |
| **Empacotamento / runtime** | `3.15-embed` ZIP + `._pth` isolado ou venv gerenciado | Self-contained / framework-dependent | Executável único estático, baixa sobrecarga |
| **Consequências** | Zero mudança de SO; exige controle rígido de threads/I/O síncrono no ConPTY e isolamento de dependências | Exige atualizar SO/edição (ex.: Windows 11) ou aceitar execução fora da matriz oficial | Exige instalar SDK Go e manter segunda stack além de Python/Kotlin |

- **Recomendação técnica para aprovação:** **Opção A — Python 3.15** como base do Aether Host no Windows 10 Pro 22H2, utilizando exclusivamente `stdlib` + `ctypes` Win32 no núcleo inicial (evitando dependências nativas extras até comprovação de necessidade). Manter C#/.NET bloqueado enquanto o host permanecer em Windows 10 Pro, e recorrer a Go apenas se uma PoC comprovar limitação crítica de empacotamento, serviço ou concorrência em Python.

### D3.2 — Modelo de execução no Windows e IPC local

- **Opção 1 — Agente interativo na sessão do usuário (recomendada para Etapa 3):**
  - Executa sob o usuário logado (menor privilégio, sem `LocalSystem`).
  - Acessa diretamente sessão de desktop interativa, janelas gráficas e `CreatePseudoConsole` (`[desktop apps only]`) sem transpor isolamento de Session 0.
  - Alinhado ao regime atual (PC ligado e logado manualmente até a Etapa 12).
  - *Limitação:* não responde antes do logon do usuário (aceitável até Etapa 12).
- **Opção 2 — Serviço Windows (Session 0) puro:**
  - Inicia no boot antes do logon, mas Session 0 é isolada da sessão gráfica (`CreateProcessAsUser` exigiria token de usuário + privilégio `SE_TCB_NAME`/`LocalSystem`, aumentando risco).
- **Opção 3 — Híbrido (Serviço Session 0 + Agente na sessão do usuário):**
  - Serviço mínimo mantém readiness pré-logon; agente de usuário gerencia GUI/ConPTY via Named Pipe local autenticado por SID/ACL.
- **Recomendação:** adotar **Opção 1 (Agente interativo na sessão do usuário)** na Etapa 3, estruturado com interface interna desacoplada para permitir acoplar um supervisor Session 0 (Opção 3) na Etapa 12 caso seja necessário responder antes do logon.

### D3.3 — Contrato local Host ↔ Core (IPC / API local)

- O Host não deve abrir porta pública nem expor interface administrativa na rede externa antes da Etapa 4.
- **Transporte local recomendado:** Windows Named Pipe (`\\.\pipe\aether-host-<perfil>`) com DACL restrita ao SID do usuário atual (ou `127.0.0.1` loopback com token efêmero de sessão por arquivo ACL-protegido se o Core rodar como processo separado no mesmo host).
- **Operações mínimas na fronteira do Host:**
  1. `get_health_readiness()` — retorna estado granular (ver [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]]).
  2. `list_catalog()` — retorna catálogo allowlisted sanitizado (sem expor caminhos internos sensíveis ao cliente final sem necessidade).
  3. `launch_item(item_id, request_meta)` — inicia item autorizado por ID opaco; rejeita qualquer comando/caminho/argumento livre.
  4. `list_sessions()`, `get_session(session_id)`, `attach_session(session_id, cursor)`, `send_input(session_id, bytes)`, `resize_session(session_id, cols, rows)`, `terminate_session(session_id, mode)` — controle de sessões persistentes.
  5. `get_metrics_snapshot()` — métricas locais básicas permitidas (CPU, RAM, disco, GPU se disponível sem privilégio elevado).
  6. `query_logs(cursor, limit)` — consulta local a eventos operacionais já sanitizados.

### D3.4 — Terminal interativo (ConPTY) e persistência de sessão

- **Decisão:** usar `CreatePseudoConsole` / `ResizePseudoConsole` / `ClosePseudoConsole` (`Kernel32.dll`) + `CreateProcessW` com `STARTUPINFOEX` (`PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE` e `EXTENDED_STARTUPINFO_PRESENT`).
- **Regras obrigatórias de arquitetura ConPTY (baseadas na documentação oficial Microsoft):**
  - `hInput` e `hOutput` usam handles síncronos (`CreatePipe`), atendidos em **duas threads dedicadas separadas** (leitura contínua de saída e escrita de entrada) para impedir deadlock.
  - Durante o encerramento (`ClosePseudoConsole`), a thread de leitura deve continuar drenando `hOutput` até EOF antes de liberar handles.
  - Desconexão de cliente (Core/Mobile) **não fecha** `HPCON` nem encerra o processo filho; apenas desanexa o consumidor do stream.
  - Cada sessão mantém **ring buffer limitado em memória** (ex.: teto configurável em bytes/linhas, sem gravação automática do conteúdo de terminal em disco por padrão) para permitir reconexão com recuperação do contexto recente.
  - Políticas de limite: máximo de sessões simultâneas, timeout opcional de ociosidade apenas quando explícito na entrada do catálogo, e encerramento em árvore (`Job Object` Windows ou árvore de processo) no shutdown controlado.

### D3.5 — Catálogo allowlisted e proteção de dados/logs

- Catálogo local armazenado em arquivo de configuração com validação estrita de esquema (ID opaco `[a-z0-9-]+`, `type` em `{terminal, web, desktop, game}`, `display_name`, `executable` absoluto resolvido e validado em startup, `allowed_args` fixos, `working_dir` validado, política de persistência e flag `requires_confirmation`).
- Nenhuma entrada de cliente (`Mobile`/`Core`) pode alterar executável, `working_dir` ou injetar flags não declaradas.
- Logs estruturados locais com rotação por tamanho/quantidade e filtro automático de redação: nunca gravar tokens, segredos, cabeçalhos de autenticação, IPs/MACs/SSIDs ou payload de entrada/saída de terminal.

## 6. Tarefas numeradas em ordem (para execução somente após aprovação)

1. **Formalizar ADRs da Etapa 3** — registrar decisões D3.1 (runtime) e D3.2 (modelo de execução) em `06_DECISIONS/` e atualizar `ADR-INDEX.md`.
2. **Criar estrutura mínima do módulo Host** — inicializar diretório do projeto Host, configuração de manifesto/testes e esquema inicial sem dependências supérfluas.
3. **Implementar modelo de configuração e catálogo allowlisted** — parser/validador de schema, validação de IDs opacos e rejeição de caminhos/argumentos não autorizados + testes unitários.
4. **Implementar máquina de estados de readiness e coleta mínima de métricas/logs** — estados granulares, separação de saúde local vs sessão gráfica vs Core, logger com redação e rotação + testes unitários.
5. **Implementar gerenciador de processos e Job Objects** — lançamento controlado por ID, rastreamento de PID/estado, cancelamento, encerramento limpo e detecção de órfãos.
6. **Implementar PoC e módulo de sessão ConPTY persistente** — wrapper `CreatePseudoConsole` multi-thread, ring buffer limitado, resize, reconexão e encerramento sem deadlock + testes de integração local.
7. **Implementar adaptador de IPC local autenticado (Named Pipe / loopback ACL)** — expor contratos documentados para o futuro Core sem implementar pareamento/transporte externo da Etapa 4.
8. **Executar bateria completa de testes (unitários, integração local e segurança negativa)** — registrar comandos, saídas e limitações em relatório da Etapa 3.
9. **Atualizar continuidade documental** — atualizar `CURRENT-STATE.md`, `NEXT-STEPS.md`, `HANDOFF-CURRENT.md` e `CHANGELOG.md` com evidências reais.

## 7. Arquivos/módulos provavelmente afetados (após aprovação)

- **Documentação/ADRs (somente quando decisões forem aprovadas):** `Contexto Aether/06_DECISIONS/ADR-0009-*.md`, `06_DECISIONS/ADR-0010-*.md`, `06_DECISIONS/ADR-INDEX.md`, `02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE.md`.
- **Código futuro (PLANEJADO — inexistente hoje; criar apenas após aprovação explícita):**
  - `host/aether_host/` (`config.py`, `catalog.py`, `readiness.py`, `process_manager.py`, `conpty_session.py`, `metrics.py`, `audit_log.py`, `ipc_server.py`)
  - `host/tests/` (testes unitários, integração ConPTY/processo e segurança negativa)

## 8. Riscos e mitigação

| Risco | Impacto | Mitigação |
|---|---|---|
| Deadlock em `ClosePseudoConsole` ou buffer cheio | Travamento de sessão/thread do Host | Threads dedicadas e independentes para leitura e escrita de pipes; drenagem até EOF no fechamento; testes automatizados de encerramento repetido |
| Processos filhos órfãos após falha ou encerramento | Consumo indevido de CPU/RAM | Associar processos filhos a Windows `Job Object` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` apenas para sessões não-destacadas ou política explícita de cleanup controlado) |
| Escalação ou execução arbitrária via parâmetros | Comprometimento do PC Windows | Rejeição estrita por allowlist + IDs opacos; proibição de `shell=True`/interpolação de comando; validação de schema na borda |
| Vazamento de segredos ou terminal em logs | Exposição de credenciais/dados privados | Redação obrigatória no logger; saída de terminal mantida apenas em ring buffer volátil em memória |
| Divergência com contratos futuros do Core (Etapa 4) | Retrabalho de interface | Isolar adaptação IPC em camada fina com contratos versionados e DTOs explícitos |
| Esgotamento de memória por saída massiva no terminal | Queda do Host | Ring buffer com teto fixo por sessão + limite máximo de sessões ativas + descarte controlado de bytes antigos |

## 9. Plano de testes e resultados esperados (quando autorizado)

| Categoria | Cenário de teste | Resultado esperado |
|---|---|---|
| **Unitário — Catálogo** | Carregar catálogo válido e tentar ID inexistente, `../`, argumento extra ou comando shell | ID válido resolve entrada allowlisted; entradas inválidas são rejeitadas com erro estruturado antes de criar processo |
| **Unitário — Readiness** | Simular estados (Host iniciado, pronto local, Core ausente, sessão ausente, streaming indisponível) | Estados distintos reportados corretamente; falha de transporte nunca retorna "PC desligado" |
| **Unitário — Logs** | Registrar eventos contendo padrões simulados de token/IP/MAC/conteúdo | Campos sensíveis redigidos; tamanho respeita rotação |
| **Integração — Processo** | Iniciar item `desktop` permitido, consultar estado, encerrar de forma controlada | Processo criado, PID rastreado, encerramento limpo sem órfãos |
| **Integração — ConPTY** | Iniciar sessão interativa (`cmd.exe` ou script de teste), enviar entrada, redimensionar (`ResizePseudoConsole`), simular desconexão de cliente, reconectar e ler ring buffer, encerrar | Sessão sobrevive à desconexão do cliente; saída recente recuperada; `ClosePseudoConsole` finaliza sem deadlock |
| **Integração — Limite de buffer** | Gerar volume de saída superior ao limite do ring buffer | Memória permanece limitada; leitura retorna trecho mais recente válido sem travar leitura do pipe |
| **Segurança negativa — IPC** | Enviar payload malformado, método não permitido ou caminho arbitrário pela interface local | Conexão/requisição negada com código explícito e registro sanitizado |

## 10. Entregáveis

- **Planejamento (atual):** este documento (`03_ENGINEERING/STAGE-3-HOST-PLAN.md`) e atualização estrutural de [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]].
- **Execução futura (somente após aprovação):** ADRs aprovados do Host, código modular do Aether Host, suíte automatizada de testes com evidências reais de execução, esquema de catálogo de exemplo (sem segredos) e relatório de conclusão da Etapa 3.

## 11. Critérios objetivos de conclusão da Etapa 3 (após execução futura)

1. Runtime e modelo de execução Windows formalmente aprovados em ADR e compatíveis com o Windows 10 Pro 22H2 (ou mudança de SO registrada).
2. Host inicializa localmente, reporta readiness granular e nunca depende de serviço externo ou internet.
3. Somente IDs configurados no catálogo allowlisted podem ser iniciados; testes negativos comprovam rejeição de shell e caminhos arbitrários.
4. Sessões ConPTY persistem durante desconexão simulada de cliente, aceitam entrada/resize, recuperam saída limitada e encerram sem deadlock ou órfãos.
5. Logs locais não contêm segredos, credenciais, dados de rede sensíveis ou histórico integral de terminal.
6. Todos os testes unitários e de integração planejados executados com comandos e resultados reais documentados.
7. Nenhuma funcionalidade das Etapas 4–12 implementada prematuramente.

## 12. Pontos que exigem aprovação explícita do responsável

Antes de iniciar qualquer implementação, criação de repositório/projeto, instalação ou PoC em código, o responsável precisa aprovar:

1. **Aprovação de runtime (D3.1):** adotar **Python 3.15** (já instalado e suportado no Windows 10 Pro 22H2) como linguagem do Aether Host, ou optar por alterar o sistema operacional/edição antes de reconsiderar C#/.NET.
2. **Aprovação do modelo de execução (D3.2):** iniciar com **Agente Interativo na sessão do usuário** + IPC local restrito por ACL (adiando eventual supervisor Session 0 para a Etapa 12).
3. **Aprovação de escopo inicial de execução:** autorizar (a) apenas uma **PoC isolada de ConPTY + IPC local**, ou (b) a **implementação completa da Etapa 3** descrita na Seção 6.
