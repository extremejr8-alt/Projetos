# Cantare

**Acompanhamento vocal inteligente para cantores.**

## Visão Geral

O Cantare é um aplicativo que acompanha a cantora durante uma apresentação musical, identificando em qual trecho da letra ela está através do microfone do dispositivo e sincronizando automaticamente o texto exibido na tela.

## Problema

Cantores precisam acompanhar letras durante apresentações, mas:
- Virar páginas manualmente interrompe a performance.
- Telões ou tablets com scroll manual exigem atenção visual.
- Aplicativos atuais não acompanham variações naturais (repetições, improvisos, mudanças de tempo).

## Solução Proposta

Captura de áudio em tempo real → Reconhecimento vocal cantado → Alinhamento com letra importada → Exibição sincronizada automática.

## Funcionalidades Planejadas

- Importação de letras (texto, PDF, formatos padrão).
- Biblioteca musical organizada.
- Modo de apresentação com texto sincronizado.
- Acompanhamento robusto a variações: repetições, saltos, improvisos, mudança de tempo, ruído ambiente.
- Funcionamento **offline** durante apresentações.

## Estado Atual

**Fase: Planejamento inicial / Preparação da infraestrutura**

Nenhuma funcionalidade implementada. Estrutura de projeto, documentação e contexto criados. Próxima etapa: pesquisa e validação de tecnologias de reconhecimento vocal cantado.

## Documentação de Contexto

Todos os arquivos de contexto estão em `contexto/`:
- `CONTEXTO.md` — Propósito, público, restrições, estado atual
- `STATUS.md` — Fase, progresso, próximos passos
- `ROADMAP.md` — Etapas do planejamento à publicação
- `REQUISITOS.md` — Requisitos confirmados, propostos, indefinidos
- `ARQUITETURA.md` — Alternativas técnicas em avaliação
- `DECISOES.md` — Decisões técnicas registradas
- `PENDENCIAS.md` — Questões em aberto

## Regras para Agentes

Consulte `AGENTS.md` (neste diretório) e `AGENTS.md` global (raiz do repositório).

## Diretórios

```
cantare/
├── AGENTS.md
├── README.md
├── contexto/       # Documentos de contexto compartilhado
├── docs/           # Documentação técnica derivada
├── src/            # Código-fonte (futuro)
├── tests/          # Testes (futuro)
└── assets/         # Recursos estáticos (futuro)
```