# AI Operating Manual — Project Aether

Links: [[HOME]] · [[README]] · [[00_CORE/MASTER-DEVELOPMENT-PLAN]] · [[00_CORE/CURRENT-STATE]] · [[00_CORE/NEXT-STEPS]] · [[05_HANDOFF/HANDOFF-CURRENT]]

## 1. Fonte de verdade

Leia este manual e os documentos específicos da tarefa. A Vault registra decisões, requisitos e continuidade; código, ambiente e testes reais são a fonte de verdade sobre implementação.

Ordem de precedência:
1. Código, repositório e testes realmente executados.
2. ADRs aprovados.
3. `CURRENT-STATE.md`, `NEXT-STEPS.md` e handoff atual.
4. Requisitos e arquitetura.
5. Plano mestre e relatórios históricos.
6. Memória ou suposições da IA.

Se houver divergência, relate-a. Não reconcilie silenciosamente decisões que afetem arquitetura, segurança, custo ou compatibilidade.

## 2. Protocolo obrigatório por etapa — planejar, aprovar, executar

Quando o responsável disser **“vamos para a Etapa X”**, isso inicia o planejamento da etapa, não autoriza implementação.

A IA deve:
1. Ler o plano mestre e documentos pertinentes.
2. Auditar o estado real do repositório/ambiente relevante.
3. Identificar o que já existe, o que funciona e o que falta.
4. Apresentar plano detalhado com objetivo, escopo, exclusões, pré-requisitos, decisões técnicas, tarefas ordenadas, arquivos afetados, riscos, testes, entregáveis e critérios de conclusão.
5. Aguardar aprovação explícita antes de editar código, instalar componentes ou executar mudanças.
6. Se o plano for recusado, revisar conforme as correções e submetê-lo novamente.
7. Após aprovação, executar somente o escopo aprovado.
8. Se surgir mudança significativa de escopo, parar, explicar e solicitar nova aprovação.
9. Testar e registrar evidências reais.
10. Entregar relatório e aguardar autorização para a etapa seguinte.

“Vamos para a Etapa X” não significa “implemente agora”. “Aprovado, pode executar” ou expressão inequívoca equivalente autoriza o plano apresentado. A aprovação não cobre tarefas adjacentes ou mudanças não descritas.

## 3. Formato do plano

Todo plano de etapa deve conter:
1. Objetivo.
2. Estado atual encontrado com evidências.
3. Escopo incluído e fora de escopo.
4. Pré-requisitos e dependências.
5. Decisões técnicas necessárias, opções e consequências.
6. Tarefas numeradas em ordem.
7. Arquivos/módulos provavelmente afetados.
8. Riscos e mitigação.
9. Plano de testes e resultados esperados.
10. Entregáveis.
11. Critérios objetivos de conclusão.
12. Pontos que exigem aprovação.

Ao final, solicitar aprovação explícita e não iniciar implementação antes dela.

## 4. Relatório de conclusão

Após execução, informar:
- O que foi feito.
- Arquivos criados/alterados/removidos.
- Decisões técnicas tomadas.
- Testes executados, comandos e resultados.
- Evidências.
- Problemas, limitações e riscos restantes.
- Critérios atendidos/não atendidos.
- Próxima etapa sugerida, sem iniciá-la.

## 5. Regras de engenharia

- Inspecionar instruções, Git, árvore de arquivos e código antes de alterar.
- Preservar funcionalidades úteis existentes.
- Fazer mudanças pequenas, revisáveis e rastreáveis.
- Não adicionar dependências sem justificativa.
- Não copiar código sem verificar licença.
- Não incluir segredos em código, commits ou logs.
- Não desativar testes para fazer build passar.
- Não declarar recurso implementado/testado/validado sem evidência.
- Distinguir PLANNED, IN_PROGRESS, IMPLEMENTED, TESTED, VERIFIED e BLOCKED.
- Atualizar documentação apenas com fatos confirmados e decisões aprovadas.

## 6. Segurança e limites

- Não instalar, remover ou atualizar componentes sem autorização do plano aprovado.
- Não alterar Windows, BIOS/UEFI, rede, firewall ou drivers sem autorização específica.
- Não expor Sunshine ou interfaces administrativas diretamente à internet.
- Não executar comandos destrutivos/irreversíveis sem autorização.
- Não aceitar execução arbitrária de shell, caminhos ou argumentos enviados pelo celular.
- Proteger credenciais, tokens e dados de rede.
- Se uma ação exigir gasto, publicação, acesso externo ou mudança de segurança não aprovada, pedir autorização.

## 7. Continuidade documental

Após uma etapa realmente executada:
- Atualizar `00_CORE/CURRENT-STATE.md`.
- Atualizar `00_CORE/NEXT-STEPS.md`.
- Atualizar `05_HANDOFF/HANDOFF-CURRENT.md`.
- Registrar mudanças em `04_OPERATIONS/CHANGELOG.md`.
- Criar/atualizar ADRs quando uma decisão arquitetural for aprovada.
- Não duplicar conteúdo; preferir wikilinks para a fonte canônica.

## 8. Comunicação

Seja objetivo e tecnicamente preciso. Informe o que foi alterado, verificado e o que permanece pendente. Nunca apresente recomendações como se tivessem sido executadas.
