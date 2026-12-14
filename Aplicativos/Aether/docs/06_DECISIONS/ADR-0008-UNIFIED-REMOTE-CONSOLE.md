# ADR-0008 — Unified Remote Console

- **Status:** Aprovado como direção de produto
- **Data:** 2026-12-01
- **Escopo:** experiência e comportamento do produto; não define stack final.

## Contexto

A direção original enfatizava streaming de jogos. O responsável definiu que o Project Aether deve funcionar como um console remoto completo, com biblioteca visual de jogos e aplicativos e experiências remotas específicas por tipo de conteúdo.

## Decisão

Aether Mobile será um console Android inspirado na navegação PS5/SteamOS. O usuário poderá selecionar jogos e aplicativos executados no PC Windows doméstico. O Android apresentará a interface remota adequada.

Experiências previstas:
- Codex CLI e Claude Code em sessões de terminal interativas persistentes.
- 9Router em interface web integrada.
- Jogos e aplicativos gráficos por streaming interativo.
- Desktop completo como alternativa.
- Biblioteca, Painel de Controle e Configurações.

A abertura do app terá splash/verificação condicional:
- PC/Host pronto: entrar diretamente no console.
- PC confirmado desligado: apresentar botão para ligar.
- PC inacessível: apresentar diagnóstico e recuperação, sem assumir que está desligado.

O J4 poderá auxiliar WoL/diagnóstico, mas não será dependência obrigatória.

## Consequências

- Produto passa a abranger mais do que streaming de jogos.
- A UI será unificada, mas os mecanismos de execução serão diferentes por tipo de aplicativo.
- Aether Host precisará gerenciar aplicativos e sessões persistentes, além de estado e jogos.
- Segurança, autenticação e controle de sessão são requisitos centrais.
- O plano mestre de 12 etapas e aprovação por etapa orienta o desenvolvimento.

## Fora desta decisão

Não aprova automaticamente Kotlin/Compose, C#/.NET, Python, protocolo do Core, incorporação Moonlight, estratégia de streaming, modelo de WoL ou acesso externo. Essas decisões exigem pesquisa, prova de conceito e ADRs próprios.
