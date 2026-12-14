# PROJECT AETHER 2.0

## Plano mestre de desenvolvimento e protocolo de trabalho para IAs

**Versão:** 1.1  
**Data:** 2 de dezembro de 2026  
**Status:** planejamento aprovado como direção do projeto; implementação sujeita a planos por etapa e aprovação explícita do responsável.

------------------------------------------------------------------------

## 1. Instrução principal para qualquer IA que trabalhar neste projeto

Este documento é a referência de planejamento do Project Aether 2.0. Leia-o antes de propor alterações, escrever código ou modificar arquivos.

O responsável pelo projeto conduzirá o desenvolvimento por etapas. Quando ele disser **"vamos para a Etapa X"**, isso significa que deseja iniciar o planejamento daquela etapa — **não significa autorização automática para implementar**.

### Protocolo obrigatório de aprovação

Para cada etapa, siga sempre este processo:

1. **Entender o escopo:** consultar este documento, o brief visual/funcional, a documentação existente, o código e as decisões anteriores relevantes.
2. **Auditar o estado atual:** identificar o que já existe, o que funciona, o que está incompleto e o que precisa ser alterado. Não presumir que uma tarefa está pendente sem verificar.
3. **Apresentar um plano de desenvolvimento:** dividir a etapa em tarefas pequenas e ordenadas, com dependências, arquivos/componentes afetados, decisões técnicas, riscos, testes e entregáveis.
4. **Aguardar aprovação explícita:** não implementar, não editar arquivos e não executar mudanças destrutivas antes da aprovação do plano.
5. **Se o plano for recusado:** receber as correções, revisar o plano e apresentá-lo novamente. Continuar nesse ciclo até aprovação.
6. **Após aprovação:** implementar somente o escopo aprovado. Se surgir uma necessidade que altere significativamente o plano, parar, explicar a mudança e solicitar aprovação adicional.
7. **Testar e apresentar evidências:** executar os testes pertinentes e informar exatamente o que passou, falhou ou não pôde ser testado.
8. **Entregar o relatório da etapa:** listar arquivos criados/alterados, decisões tomadas, testes, limitações conhecidas e tarefas restantes.
9. **Aguardar autorização para avançar:** não iniciar a etapa seguinte por conta própria. O responsável dirá quando deseja avançar.

**Aprovação de plano não equivale à aprovação automática de alterações fora do escopo.** Não declarar uma funcionalidade concluída apenas porque o código foi escrito ou compilou.

Se o responsável disser "corrija", "ajuste o plano" ou apontar problemas, interprete isso como solicitação de revisão, não como autorização para implementar.

Se ele disser "aprovado, pode executar" ou expressão inequívoca equivalente, a implementação do plano aprovado está autorizada.

------------------------------------------------------------------------

## 2. Visão do produto

O Project Aether é um ecossistema de console remoto pessoal. Seu objetivo é permitir que o usuário utilize um celular ou tablet Android para ligar, acessar e controlar o computador Windows de casa, navegar por uma biblioteca visual de jogos e aplicativos e utilizar remotamente os programas que são executados no computador.

A experiência principal deve lembrar a navegação de um PlayStation 5/SteamOS, mas não será apenas um aplicativo de streaming de desktop. O usuário deverá selecionar um aplicativo ou jogo individualmente e receber no dispositivo móvel a interface remota adequada àquele tipo de conteúdo.

O processamento e a execução dos programas acontecem no computador doméstico. O dispositivo Android funciona como interface de navegação, visualização e entrada de comandos.

## 3. Identidade visual aprovada

Preservar a direção visual das referências aprovadas:

- Fundo escuro, preto e azul-marinho.
- Azul elétrico e roxo como cores de destaque.
- Brilhos e gradientes discretos.
- Cards arredondados, ícones claros e tipografia legível.
- Navegação inspirada em consoles, com adaptação a celulares e tablets.
- Experiência consistente entre todas as telas.

As imagens de referência e o documento `PROJECT_AETHER_2.0_BRIEF.md` devem ser consultados quando disponíveis no repositório. Imagens conceituais são referências de direção visual, não prova de que a interface já foi implementada nem especificação exata de pixels.

## 4. Componentes e nomenclatura

| Componente | Responsabilidade |
|---|---|
| **Aether Mobile** | Aplicativo Android, launcher, navegação e interface de controle |
| **Aether Host** | Agente no Windows; estado do PC, aplicativos, processos e sessões |
| **Aether Core** | Camada lógica de comunicação, autenticação, coordenação e estado |
| **Aether TV** | Experiência futura para televisão |
| **Aether Portable** | Experiência futura para dispositivos portáteis |
| **J4 auxiliar** | Possível intermediário sempre ligado para Wake-on-LAN e tarefas auxiliares |

O J4 não deve ser tratado como dependência obrigatória da arquitetura. Ele é uma opção de infraestrutura que deverá ser validada e poderá ser substituída sem reconstruir o Aether Mobile ou o Aether Host.

------------------------------------------------------------------------

# 5. Fluxo de inicialização obrigatório

Ao abrir o Aether Mobile:

1. Exibir uma splash breve com a marca Project Aether enquanto os componentes iniciais são carregados.
2. Verificar a conectividade e consultar o estado do Aether Host.
3. Se o PC estiver ligado e o Host acessível, entrar diretamente na tela inicial. Não mostrar a tela com o botão de ligar.
4. Se o PC estiver confirmado como desligado, apresentar a tela dedicada com o botão **Ligar Computador**.
5. Ao tocar no botão, solicitar o acionamento por Wake-on-LAN, usando o J4 como intermediário quando essa solução estiver configurada e disponível.
6. Mostrar o progresso da inicialização.
7. Aguardar o Windows iniciar e o Aether Host ficar pronto.
8. Quando o Host estiver disponível, entrar automaticamente na tela inicial.
9. Se o computador estiver inacessível, não presumir que está desligado. Apresentar diagnóstico, estado da conexão e opções de tentar novamente ou abrir as configurações.
10. Nunca deixar o usuário preso indefinidamente na splash: implementar timeout, recuperação e mensagens claras.

Estados que devem ser diferenciados: desligado confirmado, iniciando, Windows ligado mas Host indisponível, conectado/pronto, rede indisponível, J4 indisponível e estado desconhecido.

------------------------------------------------------------------------

# 6. Telas do Aether Mobile

## 6.1 Splash e inicialização

- Identidade visual do Aether.
- Verificação de estado.
- Entrada automática quando o PC já estiver pronto.
- Tela condicional para ligar o computador.
- Progresso e recuperação de falhas.

## 6.2 Início

- Biblioteca e destaques de jogos.
- Jogos recentes.
- Atalhos para Jogos, Aplicativos, Controle e Configurações.
- Estado da conexão.
- Acesso rápido aos itens usados recentemente.

## 6.3 Jogos

- Exibir jogos instalados ou cadastrados no computador.
- Mostrar capa, nome e informações disponíveis.
- Permitir favoritos e recentes.
- Iniciar o jogo no PC e abrir streaming/controles.

## 6.4 Aplicativos

- Biblioteca de programas configurados pelo usuário.
- Cards com ícone, nome, descrição e configuração de inicialização.
- Exemplos desejados: Claude/Claude Code, Codex CLI, 9Router, n8n, navegador, GitHub, VS Code, Docker, Google Sheets e Terminal.
- Permitir adicionar, editar, remover, categorizar e favoritar itens.
- Não presumir que todos os aplicativos estão instalados.

## 6.5 Painel de Controle

- Estado do computador e última comunicação.
- Ações para visualizar a tela, ligar, reiniciar e desligar.
- Confirmação para ações que possam interromper trabalho.
- CPU, RAM, GPU, armazenamento, temperatura e rede, quando disponíveis.
- Serviços, processos e sessões ativas.
- Acesso autorizado a arquivos e logs.

## 6.6 Configurações

- Tailscale e conectividade.
- Wake-on-LAN.
- Streaming, resolução, taxa de quadros e bitrate.
- Controles e dispositivos pareados.
- Gerenciamento e sincronização da biblioteca.
- Aparência, atualizações e opções avançadas.

------------------------------------------------------------------------

# 7. Experiência de aplicativos e jogos

A interface do Aether deve ser unificada, mas os mecanismos técnicos de execução serão diferentes por tipo de aplicativo.

| Conteúdo | Experiência pretendida | Abordagem a validar |
|---|---|---|
| Codex CLI | Terminal interativo no celular | Processo no Windows associado a terminal/PTY persistente |
| Claude Code | Terminal interativo no celular | Processo no Windows associado a terminal/PTY persistente |
| Claude Desktop | Interface gráfica remota | Streaming interativo de janela ou desktop |
| 9Router | Interface web dentro do Aether | WebView/navegador integrado por canal seguro |
| Jogos | Experiência de jogo remota | Streaming de vídeo e entrada, por exemplo Sunshine/Moonlight |
| Outros aplicativos Windows | Interface remota adequada | Streaming de janela ou desktop |
| Desktop completo | Controle integral do Windows | Solução de desktop remoto |

## 7.1 Sessões persistentes

- Cada sessão deve ter identificador único.
- A sessão deve permanecer no computador quando o Aether Mobile desconectar, desde que o processo continue ativo.
- Deve ser possível reconectar a uma sessão existente.
- O sistema deve recuperar a saída/histórico disponível.
- Deve permitir encerramento controlado.
- Deve mostrar sessões ativas e seu estado.
- Investigar PTY/ConPTY no Windows para terminais interativos.
- Não tratar uma simples chamada HTTP que executa um comando como substituto de terminal interativo.

A compatibilidade e o comportamento de cada ferramenta devem ser testados individualmente. Não assumir que Claude Code e Codex CLI possuem o mesmo fluxo de autenticação, permissões ou reconexão.

------------------------------------------------------------------------

# 8. Arquitetura conceitual

Tecnologias candidatas, ainda sujeitas a auditoria e validação:

- Kotlin e Jetpack Compose para Android.
- C# ou Python para componentes do Windows; escolher após avaliar requisitos e provar compatibilidade.
- Tailscale para conectividade privada.
- Wake-on-LAN para inicialização, condicionado ao suporte de BIOS/UEFI, placa de rede e rede local.
- Sunshine/Moonlight para streaming de desktop e jogos, sujeito a testes de compatibilidade.
- J4 com Termux como possível intermediário para enviar Magic Packet dentro da rede residencial.

O Aether Core é uma camada lógica do produto e não deve ser confundido com o J4 físico.

## 8.1 Aether Host e sessão gráfica do Windows

Separar responsabilidades de serviço em segundo plano e interação com a sessão gráfica do usuário. Serviços do Windows não devem presumir que podem abrir janelas diretamente na sessão interativa. Projetar um mecanismo seguro para iniciar aplicativos na sessão correta.

## 8.2 Segurança

- Não expor serviços administrativos diretamente à internet sem proteção.
- Parear e autenticar dispositivos.
- Autorizar ações por dispositivo e funcionalidade.
- Utilizar comunicação criptografada.
- Proteger tokens e credenciais; nunca gravá-los em logs.
- Restringir comandos executáveis e caminhos de arquivos.
- Exigir confirmação para desligamento, reinicialização e ações destrutivas.
- Implementar logs de auditoria, timeout, reconexão e tratamento de erros.

------------------------------------------------------------------------

# 9. Plano mestre — 12 etapas

As etapas abaixo definem o escopo de alto nível. O plano detalhado de cada uma deverá ser elaborado separadamente e submetido à aprovação antes da implementação. A sequência foi reorganizada em 2026-12-02 conforme decisão explícita do responsável: WoL/inicialização remota sai do início e passa à posição final. O PC será ligado manualmente durante as etapas anteriores; a ausência de WoL não bloqueia o desenvolvimento.

## Etapa 1 — Auditoria e preparação do projeto

**Objetivo:** conhecer o projeto existente e decidir o que será reutilizado.

Processos: localizar repositórios e documentação; analisar código/estrutura; identificar linguagens, frameworks e dependências; mapear módulos/estado e funcionalidades reutilizáveis; identificar débitos, riscos e incompatibilidades; comparar estado real com plano/brief; propor estrutura/migração; inventariar funcionalidades existentes, pendentes e descartadas.

**Entregáveis:** relatório de auditoria, arquitetura atual, inventário de funcionalidades e proposta de estrutura.  
**Critério:** identificar o que será reutilizado, alterado ou desenvolvido do zero, com evidências.

## Etapa 2 — Preparação da infraestrutura

**Objetivo:** preparar ambiente e dispositivos para o desenvolvimento, sem tornar o J4 dependência obrigatória.

Processos: verificar ambiente Windows e ferramentas; identificar requisitos de dispositivos e conectividade; avaliar Tailscale/J4, Termux, SSH, firewall e serviços auxiliares somente no escopo autorizado; documentar inicialização, logs e diagnóstico.

**Entregáveis:** inventário de infraestrutura e validações autorizadas.  
**Critério:** ambiente documentado e limitações registradas, com alternativa aprovada quando necessária.

## Etapa 3 — Aether Host

**Objetivo:** planejar e, após aprovação específica, criar o agente Windows que oferece estado/readiness e executa somente operações locais explicitamente autorizadas.

**Escopo de alto nível:** avaliar e decidir linguagem/runtime após a compatibilidade oficial com Windows 10 Pro 22H2 ser resolvida; definir limites Host/Core/Mobile; definir modelo de execução Windows (serviço, agente interativo ou combinação) e IPC seguro; preparar estado/readiness, logs, catálogo allowlisted, gerenciamento de processos e sessões persistentes; avaliar terminal interativo/ConPTY e reconexão; definir autenticação/autorização junto ao contrato do Core sem antecipar sua implementação; planejar integração gráfica/streaming sem instalar ou configurar Sunshine/Moonlight nesta etapa; definir teste, empacotamento e recuperação conforme decisões aprovadas.

**Fora do escopo desta etapa:** Wake-on-LAN e qualquer inicialização remota (Etapa 12); implementação do Aether Core (Etapa 4); app Mobile (Etapas 5–6); integrações completas Claude Code/Codex/9Router (Etapa 7); streaming/biblioteca (Etapa 8); painel administrativo amplo (Etapa 9); endurecimento global e otimização final (Etapa 10); distribuição final (Etapa 11). Nenhum destes itens é autorizado por este plano mestre isoladamente.

**Entregáveis:** Aether Host funcional, documentado e testado dentro do escopo de implementação posteriormente aprovado; evidências de compatibilidade, segurança e comportamento de processos/sessões.  
**Critério:** funções autorizadas disponíveis somente a clientes autenticados conforme o contrato aprovado, sem execução arbitrária, com estado/logs verificáveis e testes aprovados.

## Etapa 4 — Aether Core

**Objetivo:** implementar comunicação, autenticação e coordenação.

Processos: definir protocolo/contratos; identidade de dispositivos; pareamento/autenticação; integrar componentes; heartbeat/estados; descoberta/registro; reconexão e sessões; logs, timeouts e recuperação.

**Entregáveis:** camada Core documentada e integrada.  
**Critério:** comunicação autenticada e estados confiáveis entre componentes.

## Etapa 5 — Estrutura do Aether Mobile

**Objetivo:** criar a base do aplicativo Android.

Processos: configurar projeto/ferramentas; definir arquitetura/navegação/estado/armazenamento; pareamento; integração com Core; reconexão/erros; adaptação a celular/tablet; teclado/toque/controles; build e testes iniciais.

**Entregáveis:** aplicativo instalável com estrutura funcional.  
**Critério:** navegação básica, estado e comunicação integrados.

## Etapa 6 — Interface visual e experiência

**Objetivo:** implementar o design aprovado.

Processos: design system e componentes; splash/fluxo de estado; Início, Jogos, Aplicativos, Painel e Configurações; estados de carregamento/vazio/erro/desconectado; transições; validação em tamanhos de tela.

**Entregáveis:** telas aprovadas implementadas e navegáveis.  
**Critério:** interface consistente com referências e conectada a estados reais.

## Etapa 7 — Integração de aplicativos

**Objetivo:** permitir iniciar e usar aplicativos Windows pelo celular.

Processos: modelo de catálogo; configuração validada de executáveis/diretórios; adaptador de terminal persistente; integrações Claude Code, Codex CLI e 9Router; reconexão/histórico; permissões/aprovações; mensagens de ausência/indisponibilidade; testes de tarefas longas e desconexão.

**Entregáveis:** integrações funcionais e documentadas.  
**Critério:** usar os aplicativos no PC remotamente com reconexão testada.

## Etapa 8 — Streaming e biblioteca de jogos

**Objetivo:** integrar streaming e experiência de console.

Processos: auditar compatibilidade Sunshine; escolher/configurar Moonlight ou equivalente após aprovação; pairing; perfis de qualidade; controles; catálogo/capas/favoritos/recentes; início/encerramento; retorno ao Aether; testes locais/remotos, latência e estabilidade.

**Entregáveis:** streaming e biblioteca integrados.  
**Critério:** iniciar e jogar remotamente com qualidade aceitável nos dispositivos-alvo.

## Etapa 9 — Painel administrativo e gerenciamento

**Objetivo:** permitir administrar o PC pelo Aether.

Processos: métricas; temperatura quando disponível; rede/serviços; processos; encerramento autorizado; logs; acesso/transferência de arquivos restritos; sessões; ações de energia confirmadas.

**Entregáveis:** painel com dados reais e funções testadas.  
**Critério:** administrar funções previstas com proteção adequada.

## Etapa 10 — Segurança, testes e otimização

**Objetivo:** validar confiabilidade, desempenho e segurança.

Processos: revisar autenticação/autorização, rede, segredos, comandos/caminhos; testar ações destrutivas, estados, rede, sessões, recursos e streaming; corrigir falhas críticas/altas; documentar limitações.

**Entregáveis:** relatórios de segurança, testes e desempenho.  
**Critério:** fluxos principais aprovados, falhas críticas resolvidas e limitações registradas.

## Etapa 11 — Finalização e distribuição

**Objetivo:** preparar uma versão estável e instalável.

Processos: revisar código/dependências; remover o desnecessário; otimizar build; finalizar identidade/ícones; versionar; gerar/assinar APK; criar instalador Host; testar instalação/atualização; documentar instalação, arquitetura, manutenção, backup e recuperação; publicar artefatos.

**Entregáveis:** APK, instalador Windows, documentação e pacote de release.  
**Critério:** instalação/atualização reproduzíveis e aceite final aprovado.

## Etapa 12 — Wake-on-LAN e inicialização remota

**Objetivo:** habilitar inicialização remota confiável quando hardware, firmware, rede e segurança permitirem. O PC será ligado manualmente nas Etapas 3–11; esta etapa não é pré-requisito do desenvolvimento anterior.

**Escopo preservado da etapa original:** identificar MAC correto sem expô-lo nos relatórios; verificar placa-mãe, firmware, adaptador e estados de energia; avaliar/configurar BIOS/UEFI e Windows somente com autorização específica; testar Magic Packet na LAN e pelo J4 opcional; testar desligamento normal, reinicialização e perda de energia; avaliar Ethernet versus Wi-Fi; comparar acesso LAN/remoto, relays e alternativas seguras; implementar estado/progresso/diagnóstico distinguindo desligado confirmado, iniciando, indisponível e Host pronto.

**Entregáveis:** decisão e procedimento de WoL/inicialização remota, relatório de testes e limitações/alternativa aprovada.  
**Critério:** inicialização remota repetível validada nos cenários suportados; se inviável, limitação e alternativa documentadas e aprovadas.

------------------------------------------------------------------------

# 10. Priorização

| Funcionalidade | Prioridade |
|---|---|
| Conexão remota segura | Essencial |
| Wake-on-LAN | Essencial; execução na Etapa 12 |
| Aether Host | Essencial |
| Aether Core | Essencial |
| Splash inteligente | Essencial |
| Interface console | Essencial |
| Codex CLI | Essencial |
| Claude Code | Essencial |
| 9Router | Essencial |
| Sessões persistentes | Essencial |
| Desktop remoto | Essencial |
| Biblioteca de jogos | Alta |
| Sunshine/Moonlight | Alta |
| Monitoramento de hardware | Alta |
| Gerenciador de arquivos | Média |
| Aether TV | Futura |
| Aether Portable | Futura |

A priorização não autoriza pular dependências técnicas. A sequência oficial é a deste plano, reorganizada em 2026-12-02; novas mudanças exigem plano e aprovação.

------------------------------------------------------------------------

# 11. Contexto conhecido do ambiente

Última configuração informada; confirmar durante a auditoria, pois pode ter mudado:

- Windows 10 Pro 22H2, 64 bits.
- Intel Core i3-10100F.
- NVIDIA GeForce RTX 3050 6 GB.
- 16 GB RAM (2 × 8 GB).
- Placa-mãe DUEX H510.
- Monitor 720p.
- Samsung J4 Plus, modelo SM-J415G, Android 9.
- J4 utilizado com Termux e Tailscale em experiências anteriores.
- A conexão do PC foi anteriormente descrita como Wi-Fi; Ethernet ainda precisa ser confirmada.

Não codificar esses valores como constantes. O Host deverá detectar o hardware e o sistema operacional quando possível.

------------------------------------------------------------------------

# 12. Critérios de aceitação do produto

O Aether 2.0 será considerado pronto para a primeira versão estável quando os cenários aplicáveis abaixo forem demonstrados:

1. Abrir o Aether com o PC ligado e Host disponível leva diretamente à tela inicial.
2. Abrir com PC desligado mostra a tela de ligar.
3. Acionar Wake-on-LAN inicia o computador quando a infraestrutura suporta; a inicialização remota será validada na Etapa 12.
4. A inicialização apresenta progresso e entra no console quando o Host está pronto.
5. Falha de rede não é confundida com PC desligado.
6. Timeout apresenta recuperação e diagnóstico.
7. O usuário abre a biblioteca de aplicativos.
8. Codex CLI e Claude Code funcionam em sessões interativas no PC.
9. Fechar o Mobile não encerra indevidamente sessões persistentes.
10. O usuário consegue reconectar às sessões ainda ativas.
11. 9Router é acessível pela integração aprovada.
12. Desktop e jogos podem ser transmitidos quando a configuração for compatível.
13. O painel apresenta dados reais disponíveis.
14. Ações administrativas são autenticadas e protegidas.
15. Instalação e atualização do aplicativo são reproduzíveis.

------------------------------------------------------------------------

# 13. Regras de engenharia e colaboração

Toda IA ou desenvolvedor deve:

- Ler este documento e os documentos complementares antes de atuar.
- Inspecionar o repositório real antes de propor mudanças.
- Preservar funcionalidades existentes que ainda sejam úteis.
- Não substituir tecnologias sem justificar vantagens, custos e riscos.
- Não inventar resultados de testes.
- Não afirmar que algo funciona sem evidência.
- Não incluir segredos, tokens ou credenciais em código, commits ou logs.
- Não executar comandos destrutivos sem autorização explícita.
- Fazer alterações pequenas, revisáveis e rastreáveis.
- Manter documentação e changelog atualizados.
- Registrar decisões arquiteturais relevantes.
- Distinguir requisitos aprovados, propostas e hipóteses.
- Pedir esclarecimento quando uma informação essencial estiver ausente.
- Não iniciar uma etapa posterior sem autorização do responsável.

## Formato obrigatório do plano de cada etapa

Quando o responsável disser **"vamos para a Etapa X"**, responder com um plano contendo objetivo; estado atual baseado em auditoria; escopo incluído e fora de escopo; pré-requisitos/dependências; decisões técnicas com opções/consequências; tarefas ordenadas; arquivos/módulos afetados; riscos/mitigações; testes/resultados esperados; entregáveis; critérios objetivos; pontos de aprovação.

Ao final, pedir aprovação explícita. Não iniciar implementação antes dela.

## Formato obrigatório do relatório de conclusão

Depois da implementação aprovada, apresentar resumo; arquivos criados/modificados/removidos; decisões; testes/resultados; evidências; problemas; limitações/riscos; critérios atendidos/não atendidos; próxima etapa sugerida sem iniciá-la.

------------------------------------------------------------------------

# 14. Documentos complementares

Este plano deve ser usado em conjunto com `PROJECT_AETHER_2.0_BRIEF.md`, `Project_Aether_2.0_Referencia.pdf` quando disponíveis, e repositórios/documentação técnica existentes como fonte da verdade sobre implementação.

Se houver divergência entre documentação e código, não corrigir silenciosamente. Relatar a divergência, identificar a fonte de cada informação e solicitar decisão quando necessário.

------------------------------------------------------------------------

# 15. Comando de início

O responsável iniciará cada etapa com uma instrução como:

> **Vamos para a Etapa 3.**

A IA deverá auditar o contexto e apresentar o plano detalhado da etapa para aprovação. Aprovação explícita do plano autoriza somente o escopo apresentado; corrigir e reapresentar se solicitado. Após execução, entregar relatório e aguardar a instrução para avançar.

**Princípio central do Project Aether: planejar, aprovar, implementar, testar, documentar e somente então avançar.**
