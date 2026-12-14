# Aether Host — Windows Architecture

Links: [[HOME]] · [[00_CORE/MASTER-DEVELOPMENT-PLAN]] · [[03_ENGINEERING/STAGE-3-HOST-PLAN]] · [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[01_PRODUCT/PRODUCT_REQUIREMENTS]] · [[03_ENGINEERING/TEST-STRATEGY]] · [[04_OPERATIONS/ENVIRONMENT-INVENTORY]]

> Aether Host não implementado. A direção e o escopo do planejamento da Etapa 3 foram aprovados em 2026-12-02/03, **sem autorização de implementação**. Consulte [[03_ENGINEERING/STAGE-3-HOST-PLAN]] para o plano técnico detalhado e pontos de aprovação. WoL/inicialização remota pertence à Etapa 12.

## Objetivo

Gerenciar com segurança o computador Windows, executar aplicativos autorizados, manter sessões remotas e fornecer estado ao Aether Mobile/Core.

## Responsabilidades no limite do Host

- Publicar readiness e estado do Windows, sem classificar ausência de resposta como PC desligado.
- Coletar somente métricas necessárias e disponíveis.
- Expor catálogo configurado/allowlisted de jogos e aplicativos.
- Iniciar aplicativos por identificadores autorizados, sem shell/caminhos arbitrários do cliente.
- Gerenciar processos e sessões locais; preservar sessão em desconexão conforme política.
- Fornecer logs locais sem segredos e erros/status operacionais.
- Delimitar API/IPC necessária à futura integração com Core; identidade, pareamento e autorização ponta ponta dependem dos contratos da Etapa 4.
- Integrar futuramente com mecanismos de streaming por contrato documentado; não presumir API Sunshine não validada.

## Tipos de aplicação futuros

Cada entrada de catálogo deverá declarar um tipo:

- `terminal`: comando aprovado em configuração local, diretório de trabalho e perfil de sessão.
- `web`: URL/serviço local e política de acesso.
- `desktop`: executável configurado e mecanismo de captura/streaming.
- `game`: identificador de jogo/launcher e integração de streaming.

Campos candidatos: ID interno estável, nome, tipo, metadados, origem, caminho validado, argumentos permitidos, diretório de trabalho, método de visualização e estado. Esquema final só após requisitos e fronteira de confiança aprovados.

## Segurança

- Não aceitar shell command, executável, caminho ou argumentos arbitrários enviados pelo cliente.
- Usar catálogo allowlisted, IDs opacos e validação no Host.
- Executar com privilégios mínimos; separar funções administrativas.
- Autenticar/autorização por dispositivo conforme contrato futuro do Core; negar por padrão.
- Limitar IPC, portas e interfaces à superfície estritamente necessária.
- Proteger segredos; evitar logs de credenciais, tokens, conteúdo de terminal ou caminhos privados desnecessários.
- Exigir confirmação para desligar/reiniciar e outras ações destrutivas.
- Validar mensagens e estados mesmo em conexão autenticada; adicionar limites, timeout e cancelamento.

## Modelo de execução Windows — decisão pendente

Avaliar processo de usuário, agente/tray interativo, serviço Windows ou combinação mínima.

- Serviço oferece ciclo de vida em background, mas Session 0 não deve presumir acesso a janelas ou input da sessão gráfica.
- Agente na sessão do usuário facilita interação gráfica e terminais, mas disponibilidade depende de login/sessão e não equivale a serviço sempre ativo.
- Se houver dois processos, definir canal IPC autenticado localmente, ACLs/identidade, protocolo, reconexão e mitigação de spoofing/replay.
- Não criar serviço nem configurar inicialização automática durante o planejamento.

## Sessões e processos

- Identificador de sessão único, estado explícito, PID associado quando aplicável e política de propriedade.
- Desconexão Mobile/Core não mata automaticamente sessão autorizada; política de expiração/limites requer aprovação.
- Reconexão à sessão ativa com saída recuperável dentro de limites de memória/disco.
- Encerramento explícito/controlado, cancelamento, timeout e recuperação de processo órfão.
- Impedir duplicação acidental e validar transições de estado.

### Terminal interativo

Avaliar Windows ConPTY ou alternativa suportada para entrada/saída interativa, encoding, resize, controle de processo, saída em buffer limitado, reconexão e lifecycle. Terminais persistentes e integração de Claude Code/Codex CLI ficam para Etapa 7; esta etapa define apenas interface e prova técnica se aprovada. Não registrar conteúdo de terminal por padrão. Não aceitar argumento de shell originado livremente no cliente.

## Estado/readiness

Separar no mínimo: processo Host iniciado; Host pronto para operação local; Core conectado/desconectado (quando existir); sessão do usuário presente/ausente; aplicativo/streaming disponível ou indisponível. Timeout e falha de transporte não provam que o PC está desligado. Estado WoL, despertar e inicialização remota ficam na Etapa 12.

## Contratos com outros componentes

- **Core (Etapa 4):** identidade, pareamento, autenticação/autorização remota, contratos, heartbeat, descoberta e coordenação. Host documenta requisitos e não implementa protocolo substituto.
- **Mobile (Etapas 5–6):** apresenta estado e solicita ações por contratos aprovados; não define comandos arbitrários.
- **Integrações (Etapa 7):** catálogo, terminal persistente e 9Router.
- **Streaming (Etapa 8):** Sunshine/Moonlight/alternativa, pairing e sessão gráfica.
- **Painel (Etapa 9):** métricas e administração ampliada.
- **WoL (Etapa 12):** inicialização remota, relay e diagnóstico.

## Decisões pendentes para o plano da Etapa 3

1. Linguagem/runtime compatível com Windows 10 Pro 22H2, ciclo de suporte e política de atualização.
2. Serviço, agente interativo ou combinação mínima.
3. Protocolo Host-Core e autenticação: requisitos a especificar; decisão/implementação do Core na Etapa 4.
4. ConPTY/terminal e limites de sessões.
5. Catálogo mínimo e operações autorizadas para o Host inicial.
6. Limites de métricas, logs, dados persistidos e retenção.
7. Estratégia futura de instalação, atualização e recuperação, sem executá-la nesta etapa.

## Evidência inicial da plataforma e opções

Ambiente documentado: Windows 10 Pro 22H2, build 19045, x64; Python 3.15.2 encontrado; `dotnet`/SDK .NET não encontrado via PATH; nenhum projeto Host existente. Ver [[04_OPERATIONS/ENVIRONMENT-INVENTORY]] e análise comparativa detalhada em [[03_ENGINEERING/STAGE-3-HOST-PLAN]].

- **C#/.NET:** boa integração com APIs Windows e modelos tipados; contudo, políticas oficiais Microsoft consultadas em 2026-12-02/2026-12-03 indicam que `.NET 8` e `.NET 9` encerraram suporte em 2026-11-10 e que `.NET 10`/`.NET 11` limitam Windows 10 às edições LTSC/Enterprise. Windows 10 Pro não consta na matriz suportada. Não selecionar .NET sem alteração aprovada de SO/edição.
- **Python:** CPython 3.15 documenta suporte a Windows 10+; runtime `3.15.2` já presente no ambiente. Permite acesso nativo a `CreatePseudoConsole` (`Kernel32.dll`, suportado a partir do Windows 10 build 17763) via `ctypes`, mas exige isolamento de dependências (`3.15-embed` / venv), controle multi-thread dos pipes síncronos do ConPTY e disciplina de ciclo de vida.
- **Go (alternativa):** executável único estático e suporte Win32/ConPTY nativo, mas exige instalar toolchain Go não presente hoje.

**Recomendação para aprovação:** adotar **Python 3.15** com agente interativo na sessão do usuário para a Etapa 3 no Windows 10 Pro 22H2 (ou atualizar SO/edição antes de reconsiderar C#/.NET), conforme seção 12 de [[03_ENGINEERING/STAGE-3-HOST-PLAN]]. Nenhuma escolha foi aprovada para implementação ainda.
