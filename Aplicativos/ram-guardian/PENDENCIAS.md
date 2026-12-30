# PENDENCIAS

- [ ] Decidir se o pacote será instalado/editável ou se `pythonpath = src` é o procedimento oficial.
- [ ] Verificar se o banco SQLite deve ser relativo à raiz do projeto; configuração atual resolve em `config/data/`.
- [ ] Avaliar, em fase futura, se `CPUSample` deve expor a fonte (`/proc/stat` ou `top`) para consumidores que precisam distinguir contadores acumulados de percentual instantâneo.

## Concluído nesta rodada

- [x] Fonte alternativa de CPU global validada no Redmi (`top`).
- [x] Formato de CPU global definido: resumo do `top`, `usage_percent` limitado a 0–100.
- [x] Validação final do CLI no Redmi.
