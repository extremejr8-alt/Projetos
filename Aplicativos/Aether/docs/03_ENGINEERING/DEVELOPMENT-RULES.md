# Development Rules

Links: [[HOME]] · [[00_CORE/AI-OPERATING-MANUAL]] · [[00_CORE/CURRENT-STATE]] · [[03_ENGINEERING/TEST-STRATEGY]] · [[04_OPERATIONS/CHANGELOG]] · [[05_HANDOFF/HANDOFF-CURRENT]]

## Antes de codificar

- Ler instruções do repositório e handoff.
- Inspecionar Git e árvore de arquivos.
- Confirmar requisito e critério de aceitação.
- Identificar dependências e impacto.
- Consultar documentação oficial atual.

## Durante

- Implementar incrementos pequenos.
- Manter separação de responsabilidades.
- Evitar abstrações prematuras.
- Não introduzir dependência sem justificar.
- Não copiar código sem verificar licença.
- Não adicionar segredos.
- Não desativar testes para fazer build passar.
- Não ignorar warnings relevantes.

## Depois

- Compilar.
- Executar testes relevantes.
- Fazer teste manual quando necessário.
- Registrar comandos e resultados.
- Atualizar docs.
- Resumir arquivos modificados.
- Deixar próxima tarefa clara.

## Estados de conclusão

- PLANNED: planejado, não implementado.
- IN_PROGRESS: em desenvolvimento.
- IMPLEMENTED: código criado, não necessariamente validado.
- TESTED: testes especificados executados com resultado registrado.
- VERIFIED: comportamento confirmado no ambiente indicado.
- BLOCKED: bloqueado por dependência/problema.

Nunca promover status sem evidência.
