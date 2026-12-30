# PENDENCIAS

- [ ] Etapa 2: definir conexão SQLite somente leitura para análise sem criar ou alterar banco.
- [ ] Etapa 2: definir contratos da camada de análise sem iniciar classificação, anomalias ou recomendações.

## Resolvido na Etapa 1

- [x] Fonte da CPU explícita e compatível com histórico (`proc_stat`, `top`, `unavailable`, `unknown`).
- [x] Fallback `top` sem contadores falsos e sem delta jiffy.
- [x] Estados de comando ausente, timeout, saída vazia, formato inválido, valores inválidos e falha de execução controlados.
- [x] Migração SQLite v2 não destrutiva; dados existentes preservados e marcados como `unknown`.
- [x] Caminho SQLite relativo ao diretório do arquivo de configuração formalizado.
- [x] Instalação editável oficial documentada.
- [x] Limitações de `SIGALRM`/`ITIMER_REAL` documentadas e testadas.
