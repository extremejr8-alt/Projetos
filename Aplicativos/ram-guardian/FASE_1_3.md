# Fase 1.3 — Motor de recomendações explicáveis

## Objetivo

Transformar resultados descritivos da Fase 1.2 em orientações informativas, rastreáveis e determinísticas. O motor não deve executar ações nem apresentar inferências como fatos.

## Escopo funcional

1. Receber exclusivamente resultados tipados de `AnalysisService`; não acessar SQLite, /proc, Android APIs ou processos.
2. Mapear tipos conhecidos de anomalia para recomendações com código estável, severidade categórica, título, resumo, justificativa, evidências e passos sugeridos.
3. Mapear classificações de processo somente quando houver sinal explícito e manter identidade `(pid, starttime_jiffies)`.
4. Informar histórico insuficiente sem preencher lacunas com suposições.
5. Consolidar duplicatas e ordenar resultados deterministicamente.
6. Preservar limitações da análise e sinalizar anomalias sem regra, sem inventar recomendações.

## Fora de escopo

- Encerrar, reiniciar, congelar ou alterar prioridade de processos.
- Limpar RAM/Swap, alterar configurações, executar shell ou chamar APIs de gerenciamento.
- Inferir a função de um processo pelo nome.
- Declarar vazamento de memória com base apenas em RSS alto ou crescimento observado.
- Score numérico de confiança, diagnóstico causal, alertas push ou automação.
- Escrita no banco histórico ou mudanças no coletor.

## Contrato inicial

O motor é uma função pura sobre um resultado de análise. Saída imutável e determinística, composta por recomendações com severidade categórica (`critical`, `high`, `medium`, `info`), explicação, evidências, limitações e passos de inspeção manual. Severidade expressa prioridade de atenção segundo regras explícitas, não probabilidade nem certeza clínica/técnica.

## Critérios de aceite

- Mesmo input produz saída idêntica e ordenada.
- Cada recomendação possui regra, evidência e justificativa verificáveis.
- Tipos desconhecidos não são interpretados por aproximação.
- Identidade de processo preserva PID e starttime.
- Histórico insuficiente gera orientação para coletar mais dados, não conclusão de normalidade.
- Nenhuma chamada de sistema, subprocesso, escrita SQLite ou mutação de processos.
- Testes cobrem cada mapeamento, dados ausentes, duplicatas, desconhecidos e ordenação.
- Suíte completa, compilação e verificações de estilo passam no Redmi Note 11 antes de concluir a fase.

## Etapas

- [x] 1.3.1 — contrato e limites documentados.
- [x] 1.3.2 — núcleo inicial puro de recomendações e testes unitários adicionados (aguardando execução local).
- [x] 1.3.3 — integração com apresentação JSON/terminal usada pela CLI existente; JSON mantém novos campos sem remover os anteriores.
- [ ] 1.3.4 — validação completa no Redmi Note 11 e revisão de falsos positivos.
