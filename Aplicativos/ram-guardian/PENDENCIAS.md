# PENDENCIAS

## Fase 1.3 — em andamento

- [ ] Executar testes do novo `RecommendationEngine` no Redmi Note 11.
- [ ] Integrar recomendações ao contrato JSON e à saída terminal sem quebrar consumidores existentes.
- [ ] Validar ordenação, duplicatas, limitações e severidades com cenários reais/sintéticos.
- [ ] Executar suíte completa, compilação e `git diff --check` no ambiente ARM64.
- [ ] Revisar regras e falsos positivos antes de considerar a fase concluída.

## Concluído na Fase 1.2

- [x] Etapa 3: classificação descritiva e consultas históricas.
- [x] Etapa 4: detecção descritiva de anomalias.
- [x] Etapa 5: análise integrada, JSON/terminal e CLI.
- [x] Referências antigas e contraditórias sobre a Etapa 5 removidas.

## Limites preservados

O motor de recomendações é informativo. Não executa comandos, encerra processos, altera prioridades, limpa RAM/Swap, modifica configurações, infere função pelo nome ou declara vazamento. Não usa score numérico de confiança.
