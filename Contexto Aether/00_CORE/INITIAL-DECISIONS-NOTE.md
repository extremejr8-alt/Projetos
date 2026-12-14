# Nota de consolidação de decisões — 2026-12-01

Esta nota registra decisões de produto confirmadas pelo responsável na conversa de 2026-12-01. Não converte propostas técnicas em decisões finais.

## Aprovadas como direção do produto

- Aether Mobile deve apresentar um console visual inspirado no PS5, com biblioteca de jogos e aplicativos.
- Navegação superior entre áreas como Jogos, Aplicativos, Projetos/Recentes, Controle e Configurações.
- Telas principais: Início, Aplicativos, Painel de Controle e Configurações.
- Identidade visual: escura, azul elétrico e roxo, cards e brilhos discretos.
- Ao abrir: splash/verificação; se PC/Host estiver pronto, entrar direto no console; se PC estiver confirmado desligado, mostrar botão para ligar; se inacessível, mostrar diagnóstico.
- Aplicativos e jogos são executados no PC; Android apresenta a experiência remota.
- Claude Code e Codex CLI devem ser apresentados como terminais interativos remotos; 9Router como interface web; jogos/apps gráficos via streaming; desktop completo como alternativa.
- Sessões de desenvolvimento devem continuar no PC quando o Mobile desconectar, permitindo reconexão se o processo continuar ativo.
- J4 é auxiliar opcional para Wake-on-LAN/diagnóstico, substituível e não obrigatório.
- Desenvolvimento por etapas: a IA primeiro apresenta plano detalhado; responsável aprova ou pede correções; implementação somente após aprovação explícita.

## Ainda não aprovadas como decisão técnica final

- Kotlin/Jetpack Compose.
- C#/.NET ou Python para Host.
- Arquitetura e protocolo do Core.
- Uso definitivo do J4 como relay.
- Incorporação do Moonlight no app e implicações GPL.
- Método final de streaming de janelas.
- Modelo de autenticação, descoberta e acesso remoto externo.
