# ROADMAP

- [x] Fase 1.0: base do projeto.
- [x] Fase 1.1: coleta, persistência, monitor, logging e CLI.
- [x] Fase 1.1.1: timeout sem threads órfãs.
- [x] Fase 1.1.1: RSS em bytes com page size real.
- [x] Fase 1.1.1: testes de timeout, concorrência, RSS e fallback CPU.
- [x] Fase 1.1.1: fallback para `/proc/stat` bloqueado usando resumo do `top` do Termux.
- [x] Fase 1.2 / Etapa 1: contratos arquiteturais de CPU e SQLite.
- [x] Fase 1.2 / Etapa 1: instalação editável e contrato de caminhos.
- [x] Fase 1.2 / Etapa 2: repositório SQLite exclusivamente somente leitura.
- [x] Fase 1.2 / Etapa 3: classificação descritiva de processos, sem gerenciamento ativo.
- [x] Fase 1.2 / Etapa 3: apresentação e análises históricas futuras.
- [x] Fase 1.2 / Etapa 4: detecção descritiva de anomalias de RAM, Swap e processos.
- [x] Fase 1.2 / Etapa 5: análise integrada, apresentação JSON/terminal e CLI `analyze`.

## Limites da Etapa 4

Detecção é descritiva e sem efeitos colaterais. Não inferir função pelo nome, não gerar recomendações, score de confiança, alertas operacionais ou gerenciamento ativo. Crescimento requer histórico e persistência; dados inválidos são omitidos com limitação explícita.

## Limites da Etapa 3

Não inferir função pelo nome. RSS alto e crescimento isolado não são tratados como vazamento ou anomalia. Não produzir recomendações, scores de confiança, alertas, CLI `analyze` ou gerenciamento ativo.

## Entregas da Etapa 5

- `AnalysisService` coordena `ReadRepository`, `ProcessClassifier` e `AnomalyDetector` em modo somente leitura.
- Resultados imutáveis preservam período, contagens, identidades, classificações, anomalias, evidências e limitações.
- JSON usa chaves e ordenação estáveis; terminal expõe resumo legível.
- A análise não infere função por nome, não declara vazamento, não inventa score/confiança e não executa gerenciamento ativo.
