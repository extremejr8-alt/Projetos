# AGENTS.md — Regras Globais de Trabalho

Este documento define as regras gerais para todos os agentes de IA trabalhando neste repositório.

## Regras Obrigatórias

1. **Leia o AGENTS.md global antes de trabalhar** — Este arquivo deve ser a primeira leitura.
2. **Leia o AGENTS.md específico do projeto** — Cada aplicação tem seu próprio AGENTS.md em `Aplicativos/<nome>/AGENTS.md`.
3. **Leia os arquivos de contexto antes de executar alterações** — Em `Aplicativos/<nome>/contexto/`.
4. **Não presuma que uma funcionalidade está concluída sem evidências** — Verifique código, testes e documentação.
5. **Atualize STATUS.md após etapas relevantes** — Registre progresso real, não intenções.
6. **Registre decisões técnicas em DECISOES.md** — Inclua motivação, alternativas consideradas e data.
7. **Mantenha ROADMAP.md atualizado** — Marque etapas como concluídas apenas após validação.
8. **Registre dúvidas e pendências em PENDENCIAS.md** — Não deixe questões em aberto sem registro.
9. **Analise o código existente antes de modificá-lo** — Entenda o impacto antes de alterar.
10. **Não execute operações destrutivas sem autorização** — Exclusão de arquivos, refatorações amplas, etc.
11. **Não realize commit ou push sem autorização explícita do usuário** — O usuário controla o histórico Git.
12. **Não modifique outros projetos sem solicitação** — Cada pasta em `Aplicativos/` é isolada.

## Princípios Gerais

- **Funcionamento offline prioritário** — Aplicações devem funcionar sem internet em cenários críticos.
- **Documentação como fonte de verdade** — O que não está documentado não existe para outros agentes.
- **Contexto compartilhado** — Qualquer IA deve poder continuar o trabalho sem histórico de conversa anterior.
- **Validação antes de implementação** — Prova de conceito precede desenvolvimento completo.

## Compatibilidade entre Agentes

Este repositório deve ser utilizável por:
- OpenAI Codex
- Claude Code
- OpenCode
- AndCode
- Outros agentes baseados em Markdown + terminal

Todos os arquivos de contexto usam Markdown padrão. Não dependa de ferramentas proprietárias.