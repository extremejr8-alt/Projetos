# STATUS.md — Cantare

## Fase Atual

**Planejamento inicial / Preparação da infraestrutura**

## Estrutura de Desenvolvimento

- [x] Diretório do projeto criado (`Aplicativos/cantare/`)
- [x] AGENTS.md global e específico criados
- [x] README.md global e específico criados
- [x] .gitignore global criado
- [x] Estrutura de pastas: `contexto/`, `docs/`, `src/`, `tests/`, `assets/`
- [x] Documentação transversal: `Documentacao/PADROES.md`, `Documentacao/HISTORICO.md`
- [x] Arquivos de contexto criados (7 arquivos)
- [ ] Configuração de build / framework (não iniciado — aguarda decisão de arquitetura)
- [ ] Ambiente de desenvolvimento configurado (não iniciado)

## Funcionalidades Implementadas

**Nenhuma.**

Todas as funcionalidades listadas no CONTEXTO.md e ROADMAP.md estão em estado **não iniciado**.

## Testes Realizados

**Nenhum.**

- Testes unitários: Não aplicável (sem código).
- Testes de integração: Não aplicável.
- Testes de reconhecimento vocal: Não realizados.
- Testes de latência: Não realizados.
- Testes em dispositivo: Não realizados.
- Testes com usuários: Não realizados.

## Próxima Etapa

**Definição técnica e validação do acompanhamento vocal (Prova de Conceito)**

Atividades esperadas:
1. Pesquisa de bibliotecas/modelos para reconhecimento de fala cantada (ASR singing, pitch tracking, lyric alignment).
2. Avaliação de viabilidade: processamento local em dispositivo móvel, latência, precisão.
3. Prototipagem mínima: capturar áudio → identificar posição em letra conhecida.
4. Definição de critérios de sucesso para avançar ao desenvolvimento do app.

## Bloqueadores Atuais

- Nenhum bloqueador técnico (fase de pesquisa).
- Decisão de plataforma/tecnologia pendente (registrada em PENDENCIAS.md).

## Métricas de Sucesso (Para Próxima Fase)

| Métrica | Alvo Mínimo | Alvo Ideal |
|---------|-------------|------------|
| Precisão de posição na letra | > 80% | > 95% |
| Latência fim-a-fim | < 300ms | < 100ms |
| Funcionamento offline | Sim | Sim |
| Consumo de bateria (1h uso) | < 20% | < 10% |
| Ruído ambiente (banda ao vivo) | Funcional | Robusto |

## Última Atualização

14/12/2026 — Estrutura inicial criada. Aguardando início da pesquisa técnica.