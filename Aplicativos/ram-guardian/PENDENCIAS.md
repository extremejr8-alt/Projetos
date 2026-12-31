# PENDENCIAS

## Fase 1.2 — encerramento

- [x] Etapa 3: classificação descritiva de processos implementada e integrada à análise histórica.
- [x] Etapa 3: consultas temporais e limites históricos definidos no ReadRepository.
- [x] Etapa 4: detecção de anomalias integrada à camada de análise e apresentação.
- [x] Etapa 5: análise integrada, apresentação estruturada e CLI concluídas.
- [x] Corrigidas referências antigas que indicavam a Etapa 5 como não iniciada.

## Pendências para a Fase 1.3

- [ ] Definir objetivo funcional, escopo, critérios de aceite e limites de segurança da Fase 1.3 antes de implementar.
- [ ] Identificar dependências e riscos a partir da arquitetura consolidada na Fase 1.2.

## Resolvido

- [x] Auditoria da origem CPU e fallback `top` com indisponibilidade explícita.
- [x] `ReadRepository` somente leitura com compatibilidade exata de schema v2.
- [x] Limites selecionam registros mais recentes com retorno cronológico determinístico.
- [x] Classificador independente de SQLite com identidade por PID/starttime, métricas, evidências e limitações.
- [x] Detector de anomalias de RAM/Swap com contexto, tendências, pressão, degradação e dados inválidos controlados.
- [x] Serviço integrado de análise histórica reutilizando repositório, classificador e detector.
- [x] JSON determinístico e saída terminal legível.
- [x] CLI `analyze` com janela, limite, erros controlados e stdout JSON limpo.
- [x] Tratamento explícito de histórico insuficiente, dados ausentes/inválidos, duplicatas e PID reutilizado.

## Limites preservados

Não inferir função pelo nome. Não produzir recomendações, scores de confiança, alertas ou gerenciamento ativo. A Fase 1.2 permanece descritiva e somente leitura.
