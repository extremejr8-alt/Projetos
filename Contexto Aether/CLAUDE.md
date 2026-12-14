# Project Aether — Instruções para IA

## Contexto e fonte de verdade

- Preserve o nome **Project Aether**.
- Leia `README.md`, `00_CORE/AI-OPERATING-MANUAL.md`, `00_CORE/MASTER-DEVELOPMENT-PLAN.md`, `00_CORE/CURRENT-STATE.md` e `05_HANDOFF/HANDOFF-CURRENT.md` antes de atuar.
- A Vault é a referência de produto e decisões; o código, ambiente e testes são a fonte de verdade da implementação.
- Não invente progresso, hardware, compatibilidade ou resultados.

## Protocolo obrigatório por etapa

Quando o responsável disser **“vamos para a Etapa X”**, isso significa planejar a etapa. Não significa autorização para implementar.

1. Auditar o estado real e ler documentos pertinentes.
2. Apresentar plano detalhado com objetivo, estado encontrado, escopo, exclusões, pré-requisitos, decisões, tarefas, arquivos afetados, riscos, testes, entregáveis e critérios de conclusão.
3. Aguardar aprovação explícita.
4. Se houver correções, revisar e reapresentar o plano.
5. Implementar somente após aprovação inequívoca.
6. Se o escopo mudar, parar e pedir nova aprovação.
7. Testar, registrar evidências e entregar relatório.
8. Aguardar autorização antes de iniciar outra etapa.

## Segurança e integridade

- Não instalar/remover/atualizar componentes sem autorização.
- Não alterar Windows, BIOS/UEFI, rede, firewall ou drivers sem autorização específica.
- Não executar operações destrutivas sem autorização.
- Não aceitar shell arbitrário nem caminhos executáveis arbitrários do cliente móvel.
- Não expor Sunshine ou interfaces administrativas diretamente à internet.
- Não registrar credenciais, tokens ou segredos.
- Preservar arquivos e funcionalidades existentes.

## Engenharia

- Inspecionar Git, instruções, árvore e código antes de modificar.
- Implementar incrementos pequenos.
- Evitar dependências e abstrações desnecessárias.
- Verificar licenças antes de incorporar código, especialmente Moonlight.
- Executar testes pertinentes e reportar comandos/resultados.
- Diferenciar PLANNED, IN_PROGRESS, IMPLEMENTED, TESTED, VERIFIED e BLOCKED.
- Registrar decisões arquiteturais aprovadas em ADR.

## Documentação

Após trabalho realmente executado, atualizar `CURRENT-STATE.md`, `NEXT-STEPS.md`, `HANDOFF-CURRENT.md` e `CHANGELOG.md`. Não duplicar conteúdo; usar wikilinks. Seja objetivo e informe pendências.
