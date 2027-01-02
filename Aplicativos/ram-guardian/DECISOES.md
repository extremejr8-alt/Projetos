# DECISOES

## 2026-12-30 — Timeout sem worker

Usar `SIGALRM`/`ITIMER_REAL` no processo principal. Evita threads órfãs após timeout e mantém o monitor estritamente sequencial.

Alternativa rejeitada: `ThreadPoolExecutor`, porque `future.result(timeout=...)` não encerra o worker bloqueado.

## 2026-12-30 — RSS

Manter `rss_pages` no schema SQLite para preservar dados existentes. Expor `rss_bytes` calculado por `os.sysconf("SC_PAGE_SIZE")`; o CLI converte bytes para kB.

## 2026-12-30 — CPU global sem `/proc/stat`

No Redmi, a montagem `/proc` usa `hidepid=2`; `/proc/stat`, `/proc/loadavg` e `/proc/uptime` estão bloqueados. `/proc/cpuinfo`, sysfs de CPUs e `top` estão acessíveis.

Usar `top -b -n 1` como fallback. `top -q` foi rejeitado: no Toybox 0.8.6-android ele oculta o cabeçalho, incluindo a linha `%cpu` necessária ao parser. O resumo `N%cpu ...` é convertido em `usage_percent`, limitado a 0–100. Fallback não possui contadores acumulados; jiffies ficam ausentes (`NULL`) e o estado delta `/proc/stat` é resetado.

## 2026-12-30 — Contrato de origem da CPU

`CPUSample.source` usa `proc_stat`, `top`, `unavailable` ou `unknown`. `/proc/stat` é a única fonte com contadores acumulados válidos para delta. Falhas de fallback retornam indisponibilidade explícita.

## 2026-12-30 — SQLite schema v2 não destrutivo

Adicionar `source` ao histórico global de CPU. Bancos v1 são migrados preservando IDs e valores, marcando linhas históricas como `unknown`; contadores aceitam `NULL` para amostras `top`. CPU indisponível não é persistida como zeros.

## 2026-12-30 — Contrato de caminho SQLite

Caminhos relativos de storage e logging são resolvidos relativos ao diretório do arquivo de configuração. Não criar uma segunda implementação de storage gravável; conexão somente leitura para análise usa camada independente na Etapa 2.

## 2026-12-30 — Instalação

Após verificar dependências, usar `pip install -e . --no-deps`. `PYTHONPATH=src` continua procedimento de desenvolvimento sem instalação.

## 2026-12-30 — Limitação de SIGALRM

`SIGALRM`/`ITIMER_REAL` permanece no processo principal para evitar worker órfão. É limitado à thread principal, processo-global e potencialmente interfere em outro handler/timer durante a coleta; o contexto restaura o estado anterior.

## 2026-12-30 — Repositório histórico somente leitura

`ReadRepository` resolve exclusivamente `Config.storage_path`, abre o SQLite com URI `mode=ro`, ativa `query_only`, valida schema v2 e não importa `Storage`. Não cria banco/diretório, não migra nem repara dados. Consultas retornam dataclasses tipadas, com intervalos inclusivos, ordenação `timestamp ASC, id ASC` e limite padrão de 1000.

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

## 2026-12-31 — Motor de recomendações da Fase 1.3

O `RecommendationEngine` é uma camada pura e determinística que consome o resultado da análise histórica e produz recomendações explicáveis com severidade categórica, justificativa, evidências e passos de inspeção manual. Regras desconhecidas geram limitação, não inferência.

As recomendações não são diagnósticos causais nem prova de vazamento. O motor não executa comandos, não acessa SQLite ou sistema operacional, não encerra processos, não altera prioridades, não limpa RAM/Swap e não modifica configurações. A identidade do processo é preservada por PID e starttime; nomes são exibidos apenas como observação, nunca usados para inferir função.

Severidade representa prioridade de atenção definida pela regra, não probabilidade ou score de confiança.


## 2026-12-31 — Fase 1.4
Modelo B: investigação automática, gerenciamento somente com autorização explícita. SIGTERM único; dry-run padrão; revalidação de identidade; dependências incertas bloqueiam.

## 2027-01-01 — Correção de segurança do executor
Reclassificação após inventário fresco, bloqueio de varredura parcial e autorização PID+starttime+ação. Execução real exige pidfd; ausência bloqueia, sem fallback `os.kill`. Sinal enviado permanece não confirmado até verificação posterior.


## 2027-01-01 — Política e identidade do executor
O YAML de processos protegidos possui contrato próprio (nomes e lista de processos críticos), separado do YAML de autorizações gerenciadas (PID, starttime, nome e ações). Qualquer erro de leitura ou schema inválido bloqueia gerenciamento ativo. PPID visível é evidência observacional, não dependência funcional. Após pidfd_open, a identidade PID/starttime é relida antes do envio do SIGTERM. A resposta diferencia decisão da política do resultado operacional e nunca declara encerramento confirmado apenas porque o sinal foi enviado.


## 2027-01-01 — Lock interprocesso do monitor
Usar fcntl.flock(LOCK_EX | LOCK_NB) sobre arquivo determinístico ao lado do banco SQLite (<database>.monitor.lock). O descritor permanece aberto durante todo o monitor; o kernel libera o lock quando o processo termina, sem depender de PID gravado ou limpeza de arquivo. O arquivo não deve ser removido no encerramento, pois remover o inode pode criar corrida entre instâncias. Em plataformas sem fcntl, falhar de forma explícita e segura.

## 2027-01-01 — Validação de janelas históricas
Horas de consultas e análise devem ser finitas e estritamente positivas. Limites devem ser inteiros positivos. A validação existe na CLI e na API pública do Storage para impedir que chamadas internas contornem a CLI.

## 2027-01-01 — Configuração única do pytest

## 2027-01-02 — Inventário contínuo sem crescimento de relatórios

Integrar a observação de processos ao ciclo já existente do monitor, sem criar daemon paralelo. A observação é opt-in pela chave `process_observation.enabled`; o guardian.yaml de produção a habilita, enquanto o default geral permanece desabilitado para preservar ambientes de teste e integrações que não solicitaram inventário. Cada ciclo substitui atomicamente um único snapshot `process_inventory_latest.json`, evitando um arquivo por ciclo. Falhas do inventário não derrubam coleta de RAM/CPU. Esta integração é estritamente observacional; não envia sinais nem altera processos.

Manter pytest.ini como fonte oficial porque contém pythonpath=src e filterwarnings; remover a seção duplicada tool.pytest.ini_options do pyproject.toml. Isso elimina o warning sem perder as opções efetivamente usadas pelo ambiente Termux.


## 2027-01-01 — Contrato de cobertura temporal da análise
`history_sufficient` permanece definido exclusivamente pela quantidade mínima de amostras válidas do detector. Não deve ser reinterpretado como cobertura integral da janela solicitada. A apresentação expõe `observed_span_coverage_percent`, calculado pelo intervalo entre a primeira e a última amostra válida de memória, limitado à janela solicitada. O JSON também informa durações e o método de cálculo. Cobertura parcial gera limitação explícita. Essa métrica não prova continuidade nem ausência de lacunas internas; não substituir a suficiência por quantidade por essa métrica sem uma decisão futura fundamentada.
