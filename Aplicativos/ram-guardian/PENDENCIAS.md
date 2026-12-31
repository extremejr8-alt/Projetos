# PENDENCIAS

## Fase 1.3 — validação pendente

- [ ] Executar testes do `RecommendationEngine` no Redmi Note 11.
- [ ] Executar a suíte completa, compilação e `git diff --check` no ambiente ARM64.
- [ ] Revisar regras e falsos positivos com resultados reais/sintéticos.
- [ ] Confirmar compatibilidade do JSON e da saída terminal com os consumidores existentes.

## Concluído na Fase 1.2

- [x] Etapa 3: classificação descritiva e consultas históricas.
- [x] Etapa 4: detecção descritiva de anomalias.
- [x] Etapa 5: análise integrada, JSON/terminal e CLI.
- [x] Referências antigas e contraditórias sobre a Etapa 5 removidas.

## Implementado na Fase 1.3

- [x] Contrato, escopo, critérios de aceite e limites de segurança documentados.
- [x] Motor puro de recomendações com severidade categórica, justificativa, evidências e passos manuais.
- [x] Mapeamento de anomalias e classificações conhecidas.
- [x] Tratamento explícito de histórico insuficiente e sinais sem regra.
- [x] Consolidação e ordenação determinísticas.
- [x] Integração ao JSON e à saída terminal.

## Limites preservados

O motor de recomendações é informativo. Não executa comandos, encerra processos, altera prioridades, limpa RAM/Swap, modifica configurações, infere função pelo nome ou declara vazamento. Não usa score numérico de confiança.


## Fase 1.4 — concluída
Implementação inicial remota: inventário `/proc`, identidade `(pid, starttime_jiffies)`, dependências observacionais, classificação conservadora, políticas YAML, relatórios JSON/texto, auditoria e executor SIGTERM dry-run. Android/SELinux pode ocultar dados; ausência de evidência bloqueia ação.
Fase 1.3 validada no Redmi: 174 testes aprovados, compilação aprovada, `git diff --check` aprovado.

## Auditoria de implantação
- [x] Executor fail-closed e pidfd
- [x] Validação schema 1 das políticas
- [x] Inventário parcial explícito
- [x] Boot opt-in reversível
- [ ] Período prolongado de observação e medição de consumo
- [ ] Encerramento SIGTERM observável depende do comportamento do alvo Android
