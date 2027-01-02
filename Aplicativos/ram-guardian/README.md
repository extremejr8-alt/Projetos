# RAM Guardian

Monitor de RAM, Swap, CPU e processos para Android/Termux.

## Execução

Instalação editável, após confirmar dependências disponíveis no dispositivo:

```sh
pip install -e . --no-deps
```

Procedimento sem instalação:

```sh
PYTHONPATH=src python -m ram_guardian.main collect --no-store --json
PYTHONPATH=src python -m ram_guardian.main monitor
```

## Testes e ferramentas de qualidade

Instale as dependências de desenvolvimento em um ambiente virtual isolado:

```sh
python -m pip install -e ".[dev]"
```

Execute a suíte e as verificações de qualidade:

```sh
PYTHONPATH=src python -m pytest -q
python -m black --check src tests
python -m ruff check src tests
python -m compileall -q src tests
git diff --check
```

O CI executa os testes e o Ruff em Python 3.11 e 3.13. O Black também é executado, mas sua falha não bloqueia o CI neste momento: a base legada possui 29 arquivos fora do formato padrão e uma reformatação global foi evitada por não fazer parte desta correção. A instalação do extra `dev` não é necessária para a execução normal do monitor no Android.

## CPU global

`/proc/stat` é a fonte primária. Quando bloqueado no Android, o coletor tenta o resumo do Toybox `top` (`top -b -n 1`). A amostra expõe `source` como `proc_stat`, `top`, `unavailable` ou `unknown`; registros anteriores à migração aparecem como `unknown`.

`top` fornece somente percentual instantâneo. Seus contadores jiffy ficam `NULL`, nunca são usados em deltas e não são preenchidos com zeros. Saída vazia, formato/valores inválidos, timeout, comando ausente e falha de execução resultam em `source=unavailable`, `usage_percent=null` e `error` explícito. Amostras indisponíveis não geram linha falsa no SQLite.

## Repositório histórico somente leitura

`ram_guardian.read_repository.ReadRepository` abre exclusivamente `Config.storage_path` com URI SQLite `mode=ro`. Não cria arquivo ou diretório, não executa migrações e não usa `Storage`. Valida schema v2, consulta memória, Swap, CPU, processos e identidades `(pid, starttime_jiffies)` em intervalos explícitos, com ordenação cronológica e limite padrão de 1000 registros.

Resultados são dataclasses tipadas. `None` permanece `None`; zero observado permanece zero; ausência de registros retorna lista vazia. A origem CPU (`proc_stat`, `top`, `unavailable`, `unknown`) é preservada.

## Caminhos

Caminhos relativos de `storage.path` e `logging.path` são resolvidos relativos ao diretório do arquivo de configuração (`config/guardian.yaml` por padrão), não ao diretório corrente. Caminhos absolutos permanecem absolutos.

## Limitações do timeout

O monitor usa `SIGALRM`/`ITIMER_REAL` no processo principal. Portanto, o timeout só pode ser instalado na thread principal, é processo-global e pode interferir temporariamente em outro uso de `SIGALRM`/`ITIMER_REAL`. O contexto restaura handler e timer anteriores ao sair. O monitor não cria worker para a coleta.

## Classificação descritiva de processos

`ram_guardian.process_classifier.ProcessClassifier` é independente de SQLite: recebe observações tipadas e pode consumir registros fornecidos por `ReadRepository`. A identidade é `(pid, starttime_jiffies)`; reutilização de PID cria outra análise. Amostras de RSS ausentes/inacessíveis permanecem ausentes, nunca viram zero.

Categorias disponíveis: `high_memory_usage`, `significant_memory_share`, `growing_memory_usage`, `stable_memory_usage`, `insufficient_data` e `unclassified`. Uma análise expõe RSS atual, mínimo, máximo, variação absoluta, variação percentual, participação no RSS observado no timestamp atual, quantidade de amostras, janela temporal, persistência do crescimento, evidências e limitações. Amostras de timestamps distintos não são somadas como snapshot simultâneo.

Padrões padrão: RSS alto em `262144 kB` (256 MiB); participação significativa em `20%`; crescimento mínimo de `65536 kB` (64 MiB) e `25%`; estabilidade até `10%` de variação; mínimo de 3 amostras RSS válidas; persistência de crescimento de 75%. Esses limites são configuráveis na seção `classification` de `guardian.yaml` e validados na carga.

A Etapa 3 não infere função pelo nome, não declara vazamento ou anomalia por RSS alto/crescimento isolado, não produz recomendações, scores de confiança, alertas ou gerenciamento ativo.


## Detecção de anomalias de RAM e Swap

`ram_guardian.anomaly_detector.AnomalyDetector` é uma API pura, sem SQLite, escrita no sistema ou gerenciamento ativo. Recebe `MemorySample`/`MemoryRecord` (ou `MemoryObservation`) e classificações de processos fornecidas pela aplicação. O resultado é determinístico: `AnomalyDetectionResult` contém anomalias, evidências, janela observada e limitações.

Tipos identificados: `high_memory_usage`, `memory_pressure`, `growing_memory_usage`, `high_swap_usage`, `growing_swap_usage`, `progressive_memory_degradation` e `process_memory_behavior`. RAM alta exige uso percentual alto e disponibilidade percentual baixa. Swap alta exige percentual e quantidade absoluta. Tendências exigem histórico mínimo, crescimento líquido, limiar absoluto, percentual e persistência; crescimento isolado não dispara anomalia.

A capacidade total contextualiza todos os percentuais. Sem histórico, apenas estados atuais são avaliados. Sem Swap, a análise de Swap é omitida explicitamente. Amostras inválidas são ignoradas e registradas em `limitations`. Um processo só é marcado como comportamento potencialmente anormal quando a classificação de crescimento persistente também ultrapassa RSS absoluto e participação configurados da RAM total; RSS alto sozinho não basta.

Exemplo: `AnomalyDetector().detect(memory_rows, process_classifications)`. O detector não infere função pelo nome, não produz recomendação ou score de confiança, não encerra processos e não altera RAM/Swap.

## Análise histórica integrada — Fase 1.2 / Etapa 5

O serviço `ram_guardian.analysis_service.AnalysisService` integra `ReadRepository`, `ProcessClassifier` e `AnomalyDetector` sem duplicar suas regras e sem alterar o SQLite. A análise usa intervalos inclusivos, limite determinístico, identidade de processo `(pid, starttime_jiffies)`, registros tipados, evidências e limitações explícitas. Banco ausente, schema incompatível, histórico insuficiente, RSS/Swap ausentes, timestamps inválidos, linhas inválidas e duplicatas não são tratados como evidência positiva.

O comando produz saída legível ou JSON estável:

```sh
PYTHONPATH=src python -m ram_guardian.main analyze --hours 24
PYTHONPATH=src python -m ram_guardian.main analyze --hours 24 --limit 1000 --json
```

A saída JSON contém período solicitado/observado, status, suficiência histórica, contagens, memória, Swap, identidades, classificações, anomalias, evidências e limitações. `--json` mantém stdout exclusivamente JSON; logs seguem para stderr. A análise abre o banco com `mode=ro` e `PRAGMA query_only = ON`, não coleta, persiste, repara, limpa, altera prioridade ou encerra processos.


## Recomendações explicáveis — Fase 1.3

`ram_guardian.recommendation_engine.RecommendationEngine` consome o resultado tipado da análise histórica e produz recomendações determinísticas com código, severidade categórica, resumo, justificativa, evidências e passos de inspeção manual. As regras são explícitas; anomalias desconhecidas geram limitação, não uma recomendação presumida. A identidade de processo preserva PID e `starttime_jiffies`; nomes não são usados para inferir função.

A apresentação JSON inclui `recommendations` e `recommendation_limitations`; a saída terminal apresenta severidade, resumo, justificativa e passos sugeridos. Severidade indica prioridade de atenção definida pela regra, não probabilidade ou score de confiança.

O motor não acessa SQLite, não executa comandos, não encerra processos, não altera prioridades, não limpa RAM/Swap e não modifica configurações. Recomendações são orientações para inspeção manual, não diagnósticos causais ou prova de vazamento.


## Fase 1.4 — estado atual

## Observação contínua de processos integrada ao monitor

Quando `process_observation.enabled: true` em `guardian.yaml`, cada ciclo do monitor executa um inventário observacional de `/proc`, classifica os processos usando as políticas protegida/gerenciada e substitui atomicamente `config/reports/process_inventory_latest.json`. O arquivo é um snapshot único e limitado: não cria um relatório novo a cada ciclo. O status da varredura, erros, corridas, contagens, categorias, identidades e limitações ficam explícitos.

A observação não envia sinais, não encerra processos, não altera prioridades e não modifica serviços. Falha de leitura de `/proc` é registrada e não interrompe a coleta de RAM/CPU nem o ciclo do monitor. Em configurações de teste ou ambientes que não habilitam a chave, a observação permanece desativada. A visibilidade de processos no Android depende de SELinux/hidepid e das permissões do UID Termux.

Implementação publicada: inventário `/proc`, identidade `(pid, starttime_jiffies)`, classificação conservadora, schemas separados para políticas protegidas e gerenciadas, bloqueio fail-closed, revalidação após `pidfd_open`, auditoria e executor SIGTERM dry-run. A validação da revisão atual no Redmi ainda está pendente. Android/SELinux pode ocultar dados; ausência de evidência bloqueia ação.
Validação da revisão atual no Redmi ainda pendente; não considerar o gerenciamento ativo aprovado.

## Segurança e validação da Fase 1.4\n\nPolíticas protegidas e gerenciadas usam schemas próprios. Arquivo inválido bloqueia gerenciamento ativo. Relação PPID é somente observacional; não prova dependência funcional. A execução com pidfd revalida a identidade após abrir o descritor. A saída distingue decisão de política e resultado de execução; `signal_sent_unverified` não confirma encerramento. Corridas de varredura tornam o inventário parcial e bloqueiam ações.\n\nA revisão publicada precisa ser validada no Redmi Note 11 antes de qualquer uso ativo. Gestão ativa continua desabilitada por padrão.\n\n## Operação local e Termux:Boot
Foreground: `PYTHONPATH=src python -m ram_guardian.main monitor`. Boot é opcional: `sh scripts/install-termux-boot.sh`; remover com `sh scripts/remove-termux-boot.sh`. O modo padrão é observacional e o monitor não encerra processos.


## Cobertura temporal da análise histórica

`history_sufficient` indica somente que a quantidade de amostras válidas atingiu o mínimo configurado pelo detector. Esse campo não afirma que toda a janela solicitada foi observada.

A saída JSON inclui em `period`:
- `requested_duration_seconds`: duração da janela solicitada;
- `observed_span_seconds`: intervalo entre a primeira e a última amostra válida de memória;
- `observed_span_coverage_percent`: percentual da janela solicitado coberto por esse intervalo;
- `coverage_method`: definição explícita do cálculo.

A cobertura é uma medida do span entre as amostras extremas. Ela não comprova amostragem contínua nem ausência de lacunas internas. Quando a cobertura é parcial, a análise registra uma limitação explícita. Interpretações e recomendações devem respeitar o período efetivamente observado.
