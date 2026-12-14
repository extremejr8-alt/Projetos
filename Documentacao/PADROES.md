# PADROES.md — Padrões de Desenvolvimento e Documentação

Este documento estabelece convenções transversais a todos os projetos do repositório (`Aplicativos/*`).

---

## 1. Convenções de Nomes

### Arquivos e Diretórios
- **kebab-case** para arquivos e pastas: `minha-funcionalidade.tsx`, `utils/`, `teste-integracao/`
- **PascalCase** para componentes React/Flutter: `BotaoPrincipal.tsx`, `TelaApresentacao.dart`
- **camelCase** para variáveis, funções, métodos: `carregarMusica()`, `estadoAtual`
- **UPPER_SNAKE_CASE** para constantes: `MAX_LATENCIA_MS`, `VERSAO_SCHEMA`
- **SCREAMING_SNAKE_CASE** para variáveis de ambiente: `API_BASE_URL`

### Código
- **Interfaces/Types:** Prefixo `I` opcional (`IMusica`, `MusicaProps`) — consistência por projeto.
- **Enums:** PascalCase singular (`StatusApresentacao`, `TipoSecao`).
- **Booleans:** Prefixo `is`, `has`, `should`, `can` (`isPlaying`, `hasMicrophonePermission`).
- **Funções assíncronas:** Sufixo `Async` se necessário para clareza (`carregarBibliotecaAsync()`).

### Git
- **Branches:** `tipo/descricao-curta` — `feat/importacao-pdf`, `fix/latencia-audio`, `docs/readme-cantare`, `chore/estrutura-inicial`
- **Commits:** `tipo(escopo): descrição imperativa` — `feat(audio): adiciona captura de microfone`, `fix(align): corrige offset em repetições`
  - Tipos: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `perf`, `ci`
- **Tags de release:** `v<major>.<minor>.<patch>` — `v1.0.0`, `v0.3.2-beta`

---

## 2. Organização de Arquivos

### Estrutura Padrão por Aplicativo (`Aplicativos/<nome>/`)
```
<nome>/
├── AGENTS.md              # Instruções para IAs (obrigatório)
├── README.md              # Visão geral do projeto
├── contexto/              # Contexto compartilhado entre IAs (obrigatório)
│   ├── CONTEXTO.md
│   ├── STATUS.md
│   ├── ROADMAP.md
│   ├── REQUISITOS.md
│   ARQUITETURA.md
│   DECISOES.md
│   PENDENCIAS.md
├── docs/                  # Documentação técnica derivada
├── src/                   # Código-fonte
│   ├── core/              # Tipos, utilidades, constantes compartilhadas
│   ├── <modulo>/          # Módulos funcionais (audio, library, presentation...)
│   └── platform/          # Código específico de plataforma
├── tests/                 # Testes (unit, integration, e2e)
│   ├── unit/
│   ├── integration/
│   └── e2e/
└── assets/                # Recursos estáticos (fontes, ícones, modelos ML)
    ├── fonts/
    ├── icons/
    └── models/
```

### Princípios
- **Colocação por funcionalidade** (feature-based) > por tipo (layer-based).
- **Arquivos de contexto** sempre em `contexto/` na raiz do app.
- **Modelos ML** em `assets/models/` (não em `src/`).
- **Testes** espelham estrutura de `src/`.

---

## 3. Padrões de Documentação

### Arquivos de Contexto (Obrigatórios em `contexto/`)
| Arquivo | Propósito | Atualização |
|---------|-----------|-------------|
| `CONTEXTO.md` | Visão, propósito, restrições, estado | Mudanças de escopo/visão |
| `STATUS.md` | Fase, progresso real, métricas, próximos passos | Após cada etapa relevante |
| `ROADMAP.md` | Etapas planejadas, critérios de conclusão | Planejamento/repriorização |
| `REQUISITOS.md` | Requisitos ✅/🔄/❓ com IDs rastreáveis | Novos requisitos, validações |
| `ARQUITETURA.md` | Alternativas, decisões técnicas, diagramas | Decisões de arquitetura |
| `DECISOES.md` | Registro imutável de decisões (DEC-XXX) | **Toda** decisão técnica |
| `PENDENCIAS.md` | Questões em aberto (PEND-XXX) | Novas dúvidas, resoluções |

### Regras de Escrita
- **Markdown** com headings hierárquicos (`#`, `##`, `###`).
- **Tabelas** para dados estruturados (requisitos, decisões, métricas).
- **IDs rastreáveis:** `RF-XX`, `RNF-XX`, `DEC-XXX`, `PEND-XXX`.
- **Status visual:** ✅ Confirmado, 🔄 Proposto, ❓ Indefinido, 🚫 Rejeitado.
- **Data** em decisões e atualizações relevantes (DD/MM/AAAA).
- **Não apague** histórico — adicione entradas novas.

### README.md (Raiz do App)
- Visão geral (1 parágrafo).
- Problema + Solução.
- Funcionalidades principais.
- Estado atual (badge ou texto claro).
- Link para `contexto/` e `AGENTS.md`.
- Estrutura de diretórios resumida.

---

## 4. Estratégia de Testes

### Pirâmide de Testes
```
         E2E (poucos, críticos)
       /                        \
   Integração (médios, fluxos)
  /                                \
Unitários (muitos, rápidos, isolados)
```

### Regras
- **Unitários:** Funções puras, lógica de negócio, parsers, algoritmos de alinhamento. Cobertura alvo: > 80% em `core/` e módulos críticos.
- **Integração:** Pipeline áudio → alinhamento → UI, persistência, importação. Mock de hardware (microfone, arquivo de áudio).
- **E2E:** Fluxo completo usuário: importar → ensaiar → apresentar. Dispositivo real ou emulador.
- **Testes de áudio:** Arquivos de referência (`.wav` com ground truth) em `tests/fixtures/audio/`.
- **Performance:** Benchmarks de latência, memória, bateria em `tests/performance/`.
- **CI:** Rodar unitários + integração em PR. E2E + performance em merge/main.

### Nomenclatura
- Arquivos: `<nome>.test.ts` / `<nome>_test.dart` / `<nome>_test.py`
- Descrições: `deve <comportamento esperado> quando <condição>`

---

## 5. Boas Práticas Git

### Fluxo de Trabalho
1. **Branch** a partir de `main` para cada tarefa (feature, fix, docs).
2. **Commits pequenos e atômicos** — um commit por mudança lógica.
3. **Mensagens claras** — seguem convenção acima.
4. **PR obrigatório** para `main` — mesmo para commits próprios.
5. **Review** — pelo menos 1 aprovação (humano ou IA com contexto completo).
6. **Squash merge** ou **rebase linear** — histórico limpo.
7. **Tag** em releases.

### Proteções
- `main` protegida: requer PR, review, checks passing.
- **Force push proibido** em `main`.
- **Commits diretos em `main` proibidos** (exceto hotfix crítico com justificativa).

### .gitignore Padrão
Ver `.gitignore` na raiz do repositório. Cada app pode estender com seu `.gitignore` local.

---

## 6. Versionamento

### SemVer (Semantic Versioning)
- **MAJOR:** Mudança incompatível de API/UX core.
- **MINOR:** Nova funcionalidade compatível.
- **PATCH:** Correção de bug compatível.

### Pré-releases
- `v0.x.y` — Desenvolvimento inicial (API instável).
- `v1.0.0-beta.N` — Feature complete, testes.
- `v1.0.0-rc.N` — Candidato a release.
- `v1.0.0` — Primeira versão estável.

### Changelog
- `CHANGELOG.md` na raiz do app (formato Keep a Changelog).
- Atualizado em cada PR merged para `main`.
- Entradas: `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`.

---

## 7. Registro de Decisões (ADR Leve)

Use `contexto/DECISOES.md` (formato DEC-XXX). Não crie arquivos separados por decisão.

### Quando Registrar
- Escolha de framework, biblioteca principal, plataforma.
- Definição de algoritmo core (ex: método de alignment).
- Mudança de arquitetura (ex: thread model, state management).
- Trade-off explícito (performance vs. precisão, offline vs. online).
- Rejeição de alternativa após avaliação.

### Quando NÃO Registrar
- Ajustes de código triviais.
- Correções de bug óbvias.
- Formatação, refatoração interna sem impacto externo.

---

## 8. Procedimento de Passagem de Contexto entre IAs

### Ao Encerrar Sessão
1. **Atualize `STATUS.md`** — O que foi feito, o que falhou, onde parou, próximos passos imediatos.
2. **Atualize `PENDENCIAS.md`** — Novas dúvidas, riscos identificados, bloqueadores.
3. **Atualize `DECISOES.md`** — Decisões tomadas na sessão (mesmo as pequenas).
4. **Commit opcional** — Se autorizado: `chore(context): atualiza status e pendências <data>`.
5. **Resumo final** — Deixe uma nota no chat/terminal: "Próxima IA: leia STATUS.md, PENDENCIAS.md, DECISOES.md em contexto/".

### Ao Iniciar Sessão
1. **Leia `AGENTS.md` global** (raiz do repo).
2. **Leia `AGENTS.md` do app** (`Aplicativos/<nome>/AGENTS.md`).
3. **Leia TODOS os arquivos em `contexto/`** — `CONTEXTO.md`, `STATUS.md`, `ROADMAP.md`, `REQUISITOS.md`, `ARQUITETURA.md`, `DECISOES.md`, `PENDENCIAS.md`.
4. **Verifique `git status` e `git log --oneline -10`** — Estado do código.
5. **Pergunte se houver ambiguidade** — Não assuma.

### Checklist de Continuidade
- [ ] Contexto global lido
- [ ] Contexto do app lido
- [ ] STATUS.md reflete realidade atual
- [ ] PENDENCIAS.md não tem itens críticos sem dono
- [ ] DECISOES.md tem registro das últimas escolhas
- [ ] Próximo passo claro e registrado

---

## 9. Acessibilidade e Qualidade

- **Contraste:** WCAG AA mínimo (4.5:1 texto normal, 3:1 grande).
- **Fonte:** Tamanho base ≥ 16px, escalável (respeitar `fontSize` do sistema).
- **Touch targets:** ≥ 48x48dp / 44x44pt.
- **Semântica:** Labels, roles, live regions para screen readers.
- **Internacionalização:** Strings externalizadas desde o início (i18n ready).
- **Performance:** Perfilamento regular (CPU, memoria, bateria, frame drops).

---

## 10. Segurança e Privacidade

- **Nenhum segredo no código** — Variáveis de ambiente / keystore / secret manager.
- **Áudio do usuário** — Nunca logado, nunca enviado, processado 100% local (conforme DEC-008).
- **Permissões** — Mínimas necessárias (`RECORD_AUDIO`, `FOREGROUND_SERVICE` para áudio).
- **Dados locais** — Criptografia se sensível (SQLCipher, Keychain/Keystore).
- **Dependências** — Auditoria periódica (`npm audit`, `cargo audit`, `flutter pub outdated`).

---

*Este documento é vivo. Atualize quando houver consenso ou nova necessidade.*