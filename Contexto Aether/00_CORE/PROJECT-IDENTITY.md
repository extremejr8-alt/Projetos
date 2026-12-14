# Project Identity — Project Aether

Links: [[HOME]] · [[00_CORE/CURRENT-STATE]] · [[01_PRODUCT/PRODUCT_REQUIREMENTS]] · [[06_DECISIONS/INITIAL-DECISIONS]]

## Identidade

- **Nome oficial:** Project Aether.
- **Aplicativo principal:** Aether Mobile.
- **Conceito:** console remoto pessoal para Android, inspirado na navegação do PS5/SteamOS.
- **Plataforma prioritária:** celulares e tablets Android.
- **Fase:** planejamento documental da Etapa 3 — Aether Host; implementação do produto não comprovada. WoL/inicialização remota pertence à Etapa 12; ver [[00_CORE/MASTER-DEVELOPMENT-PLAN]].

Manter a grafia Aether. Não renomear sem decisão explícita do responsável pelo projeto.

## Nomenclatura planejada

| Nome | Responsabilidade | Maturidade |
|---|---|---|
| Aether Mobile | Launcher/console Android e interface remota | Planejado |
| Aether Host | Agente Windows que administra aplicativos, sessões e estado do PC | Fase 3.1–3.7 **IMPLEMENTED/TESTED/VERIFIED** (`297/297` testes) |
| Aether Core | Camada lógica de comunicação, autenticação e coordenação | Planejado |
| Aether TV | Expansão para televisão | Futuro |
| Aether Portable | Experiência para dispositivos portáteis | Futuro |
| J4 auxiliar | Dispositivo opcional para WoL e tarefas auxiliares | A validar; não é dependência obrigatória |

## Visão do produto

Transformar celular e tablet Android em um console pessoal conectado ao computador Windows de casa. O usuário abre o Aether, vê uma biblioteca visual de jogos e aplicativos e seleciona o que deseja utilizar. O computador executa o aplicativo/jogo; o Android apresenta a interface remota e encaminha entradas do usuário.

O Aether não deve ser apenas espelhamento integral do Windows. Deve unificar diferentes experiências:
- sessões de terminal interativas para Codex CLI e Claude Code;
- interface web integrada para 9Router e serviços semelhantes;
- streaming interativo para jogos e aplicativos gráficos;
- desktop remoto completo como alternativa.

## Experiência-alvo

1. Abrir Aether Mobile.
2. Exibir uma splash breve e verificar conectividade/estado do Aether Host.
3. Se o PC estiver pronto, entrar diretamente na tela inicial.
4. Se o PC estiver confirmado desligado, mostrar uma tela com botão para ligar.
5. Acionar WoL pela rede local, usando o J4 como relay opcional quando validado.
6. Aguardar Windows e Aether Host ficarem prontos.
7. Navegar pelo console e selecionar jogo ou aplicativo.
8. Iniciar a execução no PC e apresentar a experiência remota adequada no Android.
9. Permitir desconexão/reconexão sem encerrar indevidamente sessões persistentes.
10. Retornar à biblioteca e, quando autorizado, controlar energia do PC.

Se o PC estiver inacessível, não presumir que está desligado. Mostrar diagnóstico, timeout e opção de tentar novamente.

## Telas principais

- Splash/verificação e tela condicional para ligar o PC.
- Início/biblioteca de jogos.
- Aplicativos.
- Painel de Controle.
- Configurações do Sistema.
- Experiências dedicadas de terminal, web, streaming e desktop.

## Identidade visual

Referência aprovada: interface escura, preto/azul-marinho, azul elétrico e roxo, brilhos discretos, cards arredondados e navegação de console. Consultar `PROJECT_AETHER_2.0_BRIEF.md` e as imagens de referência quando estiverem no repositório.

## Princípios

- Executar aplicativos e jogos no PC; não fingir que são versões Android.
- Interface unificada, mecanismos técnicos diferentes por tipo de conteúdo.
- Baixo custo e preferência por ferramentas gratuitas/open source, sem presumir custo zero.
- Segurança por padrão.
- Baixa latência medida, não presumida.
- Modularidade sem abstrações prematuras.
- Compatibilidade comprovada por testes.
- Documentação portátil entre IAs.

## Não objetivos

- Não é serviço comercial de cloud gaming.
- Não executa jogos exigentes localmente no Android.
- Não promete suporte universal a jogos, launchers, dispositivos ou redes.
- Não expõe interfaces administrativas diretamente à internet.
- Não declara WoL, streaming ou acesso remoto como funcionais antes de testes.
