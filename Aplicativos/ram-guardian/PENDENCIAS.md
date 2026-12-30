# PENDENCIAS

## Próximas pendências

- [ ] Etapa 3: definir apresentação/consumo das classificações sem adicionar recomendações ou gerenciamento ativo.
- [ ] Etapa 3: avaliar janelas históricas e políticas de retenção para análises futuras.
- [ ] Etapa 4: não iniciada.

## Resolvido nesta rodada

- [x] Auditoria da origem CPU e fallback `top` com indisponibilidade explícita.
- [x] `ReadRepository` somente leitura com compatibilidade exata de schema v2.
- [x] Limites selecionam registros mais recentes com retorno cronológico determinístico.
- [x] Classificador independente de SQLite com identidade por PID/starttime, métricas, evidências e limitações.

## Limites preservados

Não inferir função pelo nome. Não produzir recomendações, scores de confiança, alertas ou gerenciamento ativo. Etapa 4 não foi iniciada.
