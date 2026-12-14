# Project Aether 2.0 --- Documento de visão e referência

**Status:** planejamento e definição de produto\
**Data de consolidação:** 1º de dezembro de 2026\
**Nome:** Project Aether\
**Objetivo:** transformar celular e tablet Android em um console remoto
para acessar jogos, aplicativos e ferramentas executados no computador
Windows de casa.

> Este documento registra as decisões aprovadas e separa claramente o
> que é requisito definido do que ainda é proposta técnica. As telas
> anexadas são referências visuais, não interfaces funcionais nem
> especificações pixel-perfect.

## 1. Visão do produto

O Aether deve oferecer uma experiência semelhante à navegação de um
PlayStation 5/SteamOS, mas conectada ao computador pessoal do usuário. A
pessoa abre o Aether, navega por uma biblioteca visual de jogos e
aplicativos e inicia no computador de casa o item escolhido. A interface
remota correspondente aparece no celular e recebe os comandos do
usuário.

O objetivo não é apenas espelhar o desktop inteiro. O Aether deve
oferecer uma experiência unificada com mecanismos de execução diferentes
conforme o tipo de conteúdo.

## 2. Identidade visual aprovada

Manter a linha de design das referências:

-   Interface escura, com fundo preto/azul-marinho.
-   Azul elétrico e roxo como cores de destaque, com brilhos discretos.
-   Cards arredondados, ícones claros e navegação inspirada em consoles.
-   Aparência moderna, limpa e consistente entre telas.
-   A navegação deve funcionar bem em celulares e tablets Android.

### Referência visual --- telas principais

![Conceito das telas Início, Aplicativos, Painel de Controle e
Configurações](referencias_visuais/aether_telas_principais.png)

### Referência visual --- inicialização e decisão de entrada

![Conceito da splash, tela para ligar o PC e fluxo de
inicialização](referencias_visuais/aether_fluxo_inicializacao.png)

As imagens são composições conceituais. Textos pequenos e detalhes
visuais nelas podem conter imprecisões; usar como direção estética e de
organização, não como fonte de dados técnicos.

## 3. Telas do Aether Mobile

### 3.1 Início

-   Biblioteca e destaques de jogos.
-   Jogos recentes e opção para iniciar remotamente.
-   Navegação superior para Início, Jogos, Aplicativos, Controle e
    Configurações.

### 3.2 Jogos

-   Exibir jogos instalados/configurados no PC.
-   Mostrar capa, nome e estado quando disponível.
-   Ao selecionar, iniciar o jogo no computador e abrir a experiência de
    streaming/controle remoto.

### 3.3 Aplicativos

-   Biblioteca de aplicativos configurados pelo usuário.
-   Cada card pode ter ícone, nome, descrição e parâmetros de
    inicialização.
-   Exemplos de aplicativos desejados: Claude/Claude Code, Codex CLI,
    9Router, n8n, navegador, GitHub, VS Code, Docker, Google Sheets e
    Terminal.
-   A lista é configurável; não presumir que todos estejam instalados.

### 3.4 Painel de Controle

-   Estado do computador e última comunicação.
-   Ações: ligar, visualizar tela, reiniciar e desligar (com confirmação
    para ações destrutivas).
-   Monitoramento de CPU, RAM, GPU, armazenamento e temperatura quando o
    hardware/driver disponibilizar esses dados.
-   Estado dos serviços, conexões e sessões remotas.
-   Atalhos para processos, arquivos e sessões.

### 3.5 Configurações do Sistema

-   Conexão e estado do Tailscale.
-   Configuração/estado de Wake-on-LAN.
-   Acesso remoto/streaming (Sunshine/Moonlight ou alternativa).
-   Qualidade de streaming, resolução, taxa de quadros e controles.
-   Gerenciamento de dispositivos, sincronização da biblioteca,
    atualizações, aparência e opções avançadas.

## 4. Inicialização --- requisito aprovado

A abertura deve seguir este fluxo:

1.  O usuário abre o Aether.
2.  Exibir uma splash breve com a marca Project Aether enquanto o
    aplicativo verifica a disponibilidade do Aether Host.
3.  **Se o computador estiver ligado e acessível:** entrar diretamente
    na tela inicial, sem mostrar a tela/botão de ligar.
4.  **Se o computador estiver desligado:** mostrar uma tela dedicada com
    o botão **Ligar Computador**.
5.  Ao tocar no botão, enviar o comando Wake-on-LAN pelo mecanismo
    configurado (possivelmente J4/Termux como intermediário).
6.  Mostrar o progresso de inicialização e aguardar o Aether Host ficar
    disponível.
7.  Quando o Host estiver pronto, entrar automaticamente na tela
    inicial.
8.  **Se o computador estiver inacessível:** não assumir que está
    desligado. Mostrar diagnóstico, estado da conexão e ações de tentar
    novamente/abrir configurações. A aplicação não pode ficar presa
    indefinidamente na splash; implementar timeout e recuperação.

O estado "desligado" precisa ser distinguido de falhas como J4 offline,
Tailscale desconectado, falha de internet ou Host indisponível.

## 5. Experiência de execução dos aplicativos

O Aether apresenta uma biblioteca unificada, mas não deve forçar todos
os programas pelo mesmo método.

  -----------------------------------------------------------------------
  Tipo                    Experiência pretendida  Abordagem técnica a
                                                  investigar
  ----------------------- ----------------------- -----------------------
  Codex CLI               Terminal interativo     Processo no Windows
                          dentro do Aether        associado a uma sessão
                                                  PTY/terminal remoto
                                                  persistente

  Claude Code             Terminal interativo     Processo no Windows
                          dentro do Aether        associado a uma sessão
                                                  PTY/terminal remoto
                                                  persistente

  9Router                 Interface web integrada WebView/navegador
                                                  remoto ou proxy seguro
                                                  para a interface local

  Aplicativos gráficos    Janela do aplicativo    Streaming interativo de
  Windows                 controlada no celular   janela ou desktop

  Jogos                   Experiência de jogo     Streaming de vídeo e
                          remota                  entrada via
                                                  Sunshine/Moonlight ou
                                                  solução equivalente

  Desktop completo        Controle de todo o      Sessão de desktop
                          Windows                 remoto
  -----------------------------------------------------------------------

### Sessões persistentes

Desconectar ou fechar o Aether Mobile não deve encerrar automaticamente
os processos de desenvolvimento no PC. O Aether Host deve gerenciar
sessões identificáveis, permitir reconexão e recuperar a saída/estado
disponível, desde que o processo continue ativo.

Para terminais, investigar PTY/ConPTY no Windows e um protocolo de
transporte bidirecional seguro. Não tratar uma simples chamada HTTP de
execução de comando como substituto de um terminal interativo.

## 6. Arquitetura conceitual

Componentes planejados:

-   **Aether Mobile:** aplicativo Android e launcher/console.
-   **Aether Host:** agente/serviço no Windows para estado,
    inicialização de aplicativos e gestão de sessões.
-   **Aether Core:** camada de comunicação, autenticação, coordenação e
    descoberta de serviços.
-   **Aether TV:** experiência para televisão.
-   **Aether Portable:** experiência para dispositivos portáteis.

Tecnologias candidatas, ainda sujeitas a validação:

-   Kotlin para Android.
-   C# ou Python para componentes do Windows (decidir após protótipo).
-   Tailscale para conectividade privada entre dispositivos.
-   Wake-on-LAN para ligar o PC, condicionado ao suporte de BIOS/UEFI,
    placa-mãe, placa de rede e rede local.
-   Sunshine/Moonlight para streaming de desktop/jogos, sujeito a testes
    de compatibilidade.
-   J4 com Termux como possível intermediário sempre ligado para enviar
    o pacote WoL dentro da rede doméstica.

O J4 não deve ser considerado requisito definitivo até validar
estabilidade, disponibilidade de rede, bateria/energia, suspensão do
Android e confiabilidade do envio de WoL.

## 7. Contexto conhecido do computador

Última configuração informada durante o planejamento:

-   Windows 10 Pro 22H2, 64 bits.
-   Intel Core i3-10100F.
-   GPU NVIDIA GeForce RTX 3050 6 GB.
-   16 GB RAM (2 × 8 GB).
-   Placa-mãe DUEX H510.
-   Monitor 720p.
-   Wi-Fi foi a conexão mencionada anteriormente; conexão Ethernet ainda
    precisa ser confirmada.

Essas informações podem mudar. O Aether Host deverá detectar
dinamicamente hardware, sistema operacional, serviços e capacidades, em
vez de depender de valores fixos.

## 8. Segurança e confiabilidade --- requisitos

-   Não expor portas administrativas diretamente à internet sem
    proteção.
-   Autenticar dispositivos e autorizar cada ação remota.
-   Usar canal criptografado (por exemplo, Tailscale mais autenticação
    própria).
-   Proteger tokens, credenciais e segredos; não gravá-los em logs.
-   Exigir confirmação para desligar/reiniciar e outras ações que possam
    interromper trabalho.
-   Validar e restringir comandos recebidos pelo Host; evitar execução
    arbitrária sem controles.
-   Implementar timeout, reconexão, estado de saúde e logs úteis.
-   Separar claramente "PC desligado", "PC iniciando", "Host
    indisponível" e "rede indisponível".

## 9. Escopo de desenvolvimento sugerido

1.  **Prova de infraestrutura:** validar acesso remoto seguro, estado do
    PC, Wake-on-LAN e inicialização do Host.
2.  **Aether Host mínimo:** heartbeat/status, inventário de aplicativos,
    iniciar aplicações autorizadas e gerir uma sessão terminal.
3.  **Aether Mobile --- estrutura:** navegação, identidade visual, telas
    Início/Apps/Controle/Configurações e fluxo de splash.
4.  **Primeiras integrações:** Codex CLI e Claude Code por terminal
    persistente; 9Router por interface web.
5.  **Streaming:** integrar desktop e jogos; testar Sunshine/Moonlight e
    controles.
6.  **Biblioteca e acabamento:** capas, metadados, favoritos, recentes,
    sincronização e configurações.
7.  **Expansão:** Aether TV e Aether Portable.

## 10. Critérios de aceite do fluxo inicial

-   PC ligado e Host acessível: splash breve e entrada direta no
    console.
-   PC desligado, com caminho WoL funcional: tela de ligar; após
    acionamento, progresso; entrada automática quando Host estiver
    pronto.
-   PC inacessível por falha de rede: diagnóstico claro, sem declarar
    falsamente que está desligado.
-   Timeout: oferecer tentativa novamente e acesso às configurações.
-   Fechar/reabrir o app: sessões remotas existentes continuam no PC e
    podem ser reconectadas.
-   Toda ação sensível exige autenticação e, quando apropriado,
    confirmação.

## 11. Decisões ainda em aberto

-   Se o computador poderá usar Ethernet ou precisará continuar em
    Wi-Fi.
-   Viabilidade real do Wake-on-LAN na placa-mãe/rede atual.
-   Se o J4 será o relay permanente ou se outra solução será usada.
-   Tecnologia final do Aether Host (C# ou Python).
-   Estratégia de streaming de janelas individuais versus desktop
    completo.
-   Modelo de autenticação, pareamento e gestão de dispositivos.
-   Como obter capas/metadados e detectar jogos/aplicativos instalados.

## 12. Orientação para qualquer IA ou desenvolvedor que assumir o projeto

Trate este documento como a referência de visão e decisões do Project
Aether 2.0. Não descaracterize a experiência de console nem transforme o
produto em apenas um app genérico de controle remoto. Preserve a
identidade visual aprovada. Antes de implementar, inspecione os
repositórios e o código existente, identifique o que já foi construído e
proponha alterações incrementais. Não afirme que recursos estão
funcionando sem testes. Quando uma decisão estiver em aberto, apresente
opções e consequências em vez de inventar uma decisão. Priorize primeiro
uma prova de infraestrutura funcional, depois o Host e então a interface
Mobile.
