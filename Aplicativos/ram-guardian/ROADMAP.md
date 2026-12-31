# ROADMAP

- [x] Fase 1.0: base do projeto.
- [x] Fase 1.1: coleta, persistência, monitor, logging e CLI.
- [x] Fase 1.1.1: timeout sem threads órfãs.
- [x] Fase 1.1.1: RSS em bytes com page size real.
- [x] Fase 1.1.1: testes de timeout, concorrência, RSS e fallback CPU.
- [x] Fase 1.1.1: fallback para `/proc/stat` bloqueado usando resumo do `top` do Termux.
- [x] Fase 1.2 / Etapas 1–5: contratos, histórico somente leitura, classificação, detecção, análise integrada e CLI.
- [x] Fase 1.2: documentação e pendências revisadas; encerramento registrado.

## Limites da Fase 1.2

Análise descritiva, determinística e somente leitura. Não inferir função pelo nome, não declarar vazamento sem evidências, não gerar recomendações, scores de confiança, alertas operacionais ou executar gerenciamento ativo.

## Fase 1.3 — Motor de recomendações explicáveis

- [x] 1.3.1: escopo, contrato, limites e critérios de aceite definidos.
- [x] 1.3.2: núcleo puro de recomendações e testes unitários adicionados.
- [x] 1.3.3: recomendações integradas à apresentação JSON/terminal e à CLI existente.
- [ ] 1.3.4: executar suíte completa no Redmi Note 11, revisar falsos positivos e publicar validação.

A implementação foi publicada, mas ainda não foi executada/validada no ambiente ARM64. Nenhuma etapa pode executar gerenciamento de processos, alterar memória, modificar configurações do Android ou escrever no histórico.


## Fase 1.4 — concluída
Implementação inicial remota: inventário `/proc`, identidade `(pid, starttime_jiffies)`, dependências observacionais, classificação conservadora, políticas YAML, relatórios JSON/texto, auditoria e executor SIGTERM dry-run. Android/SELinux pode ocultar dados; ausência de evidência bloqueia ação.
Fase 1.3 validada no Redmi: 174 testes aprovados, compilação aprovada, `git diff --check` aprovado.

## Complementação Fase 1.4
- [x] Correção executor, identidade e pidfd
- [x] Políticas schema 1 fail-closed
- [x] Inventário completo/parcial/indisponível
- [x] Boot Termux opt-in reversível
- [x] Testes específicos e validação Redmi
