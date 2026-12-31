# DECISOES

## 2026-12-30 â€” Timeout sem worker

Usar `SIGALRM`/`ITIMER_REAL` no processo principal. Evita threads Ã³rfÃ£s apÃ³s timeout e mantÃ©m o monitor estritamente sequencial.

Alternativa rejeitada: `ThreadPoolExecutor`, porque `future.result(timeout=...)` nÃ£o encerra o worker bloqueado.

## 2026-12-30 â€” RSS

Manter `rss_pages` no schema SQLite para preservar dados existentes. Expor `rss_bytes` calculado por `os.sysconf("SC_PAGE_SIZE")`; o CLI converte bytes para kB.

## 2026-12-30 â€” CPU global sem `/proc/stat`

No Redmi, a montagem `/proc` usa `hidepid=2`; `/proc/stat`, `/proc/loadavg` e `/proc/uptime` estÃ£o bloqueados. `/proc/cpuinfo`, sysfs de CPU e `top` estÃ£o acessÃ­veis.

Usar `top -b -n 1` como fallback. `top -q` foi rejeitado: no Toybox 0.8.6-android ele oculta o cabeÃ§alho, incluindo a linha `%cpu` necessÃ¡ria ao parser. O resumo `N%cpu ...` Ã© convertido em `usage_percent`, limitado a 0â€“100. Fallback nÃ£o possui contadores acumulados; jiffies ficam ausentes (`NULL`) e o estado delta `/proc/stat` Ã© resetado.

## 2026-12-30 â€” Contrato de origem da CPU

`CPUSample.source` usa `proc_stat`, `top`, `unavailable` ou `unknown`. `/proc/stat` Ã© a Ãºnica fonte com contadores acumulados vÃ¡lidos para delta. Falhas de fallback retornam indisponibilidade explÃ­cita.

## 2026-12-30 â€” SQLite schema v2 nÃ£o destrutivo

Adicionar `source` ao histÃ³rico global de CPU. Bancos v1 sÃ£o migrados preservando IDs e valores, marcando linhas histÃ³ricas como `unknown`; contadores aceitam `NULL` para amostras `top`. CPU indisponÃ­vel nÃ£o Ã© persistida como zeros.

## 2026-12-30 â€” Contrato de caminho SQLite

Caminhos relativos de storage e logging sÃ£o resolvidos relativos ao diretÃ³rio do arquivo de configuraÃ§Ã£o. NÃ£o criar uma segunda implementaÃ§Ã£o de storage gravÃ¡vel; conexÃ£o somente leitura para anÃ¡lise usa camada independente na Etapa 2.

## 2026-12-30 â€” InstalaÃ§Ã£o

ApÃ³s verificar dependÃªncias, usar `pip install -e . --no-deps`. `PYTHONPATH=src` continua procedimento de desenvolvimento sem instalaÃ§Ã£o.

## 2026-12-30 â€” LimitaÃ§Ã£o de SIGALRM

`SIGALRM`/`ITIMER_REAL` permanece no processo principal para evitar worker Ã³rfÃ£o. Ã‰ limitado Ã  thread principal, processo-global e potencialmente interfere em outro handler/timer durante a coleta; o contexto restaura o estado anterior.

## 2026-12-30 â€” RepositÃ³rio histÃ³rico somente leitura

`ReadRepository` resolve exclusivamente `Config.storage_path`, abre o SQLite com URI `mode=ro`, ativa `query_only`, valida schema v2 e nÃ£o importa `Storage`. NÃ£o cria banco/diretÃ³rio, nÃ£o migra nem repara dados. Consultas retornam dataclasses tipadas, com intervalos inclusivos, ordenaÃ§Ã£o `timestamp ASC, id ASC` e limite padrÃ£o de 1000.

## 2026-12-30 — Compatibilidade exata do schema de leitura

`ReadRepository` aceita somente schema v2. Versões antigas, futuras, ausentes ou inválidas falham de forma controlada; o repositório não migra, repara ou cria banco.

## 2026-12-30 — Limite de consultas históricas

Consultas inclusivas selecionam os registros mais recentes por `timestamp DESC, id DESC`, depois retornam o conjunto em `timestamp ASC, id ASC`. Isso evita truncar a janela pelo início e torna empates determinísticos.

## 2026-12-30 — Identidade de processo

A identidade analítica é `(pid, starttime_jiffies)`. PID reutilizado não compartilha histórico com a instância anterior.

## 2026-12-30 — Classificação descritiva de RSS

O classificador é independente de SQLite e usa limites configuráveis para RSS alto, participação relativa, crescimento persistente e estabilidade. Evidências preservam dados ausentes e distinguem observações de timestamps diferentes; RSS alto ou crescimento isolado não é tratado como vazamento/anomalia.

## 2026-12-30 — Limites da Etapa 3

Não inferir função por nome. Não produzir recomendações, scores de confiança, alertas ou gerenciamento ativo nesta etapa.


## 2026-12-30 — Detector sem efeitos colaterais

A Etapa 4 usa `AnomalyDetector` independente de SQLite. Recebe amostras e classificações fornecidas pela aplicação, retorna dataclasses imutáveis e não modifica banco, sistema, processos ou configuração de RAM/Swap.

## 2026-12-30 — Critérios de anomalia de memória

Estados atuais combinam percentuais contextualizados pela RAM total com limites absolutos quando aplicável. Tendências exigem histórico mínimo, crescimento líquido, variação absoluta, variação percentual e persistência. Pressão exige disponibilidade baixa e uso elevado ou Swap relevante.

## 2026-12-30 — Dados ausentes e falsos positivos

Sem histórico, somente estados atuais são avaliados. Sem Swap, a análise é omitida. Amostras inválidas são ignoradas com limitação explícita. RSS alto ou uma variação isolada não é suficiente para comportamento de processo potencialmente anormal.

## 2026-12-30 — Orquestração da análise histórica

Criar `AnalysisService` como camada de orquestração. Ele consulta `ReadRepository`, transforma registros nas observações já aceitas por `ProcessClassifier`, reutiliza `AnomalyDetector` e consolida limitações. Não copiar regras de classificação/detecção para a CLI ou apresentação.

## 2026-12-30 — Saída estruturada da análise

Usar `AnalysisResult` imutável, `to_dict` com contrato estável, JSON ordenado e apresentação terminal separada. Em `analyze --json`, stdout fica reservado ao JSON; logs continuam no arquivo e stderr.

## 2026-12-30 — Limites da Etapa 5

A análise histórica é somente leitura. Banco ausente ou incompatível falha de forma controlada; histórico insuficiente, campos ausentes, timestamps inválidos e duplicatas aparecem como limitações, nunca como evidência inventada. Não inferir função, vazamento, score de confiança, recomendação ou ação operacional.
