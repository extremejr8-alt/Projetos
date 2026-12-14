# AGENTS.md — Instruções Específicas do Cantare

Este documento define as regras para agentes de IA trabalhando no projeto **Cantare**.

## Regras Obrigatórias (Além do AGENTS.md Global)

1. **Leia o AGENTS.md global** (`/workspace/Projetos/AGENTS.md`) antes de qualquer ação.
2. **Leia este AGENTS.md** antes de trabalhar no Cantare.
3. **Leia todos os arquivos em `contexto/`** antes de executar alterações:
   - `CONTEXTO.md` — Visão geral, propósito, restrições
   - `STATUS.md` — Estado atual do desenvolvimento
   - `ROADMAP.md` — Planejamento por etapas
   - `REQUISITOS.md` — Requisitos confirmados, propostos e indefinidos
   - `ARQUITETURA.md` — Alternativas técnicas em avaliação
   - `DECISOES.md` — Registro de decisões técnicas
   - `PENDENCIAS.md` — Questões em aberto
4. **Não presuma funcionalidades implementadas** — O Cantare está em fase de planejamento inicial. Nenhuma funcionalidade de reconhecimento vocal, sincronização ou interface foi desenvolvida.
5. **Atualize `STATUS.md`** após cada etapa relevante concluída e validada.
6. **Registre em `DECISOES.md`** toda escolha técnica (plataforma, bibliotecas, algoritmos, arquitetura).
7. **Mantenha `ROADMAP.md`** sincronizado com o progresso real.
8. **Registre em `PENDENCIAS.md`** dúvidas técnicas, dependências externas, riscos.
9. **Analise código existente** — Mesmo que mínimo, antes de modificar.
10. **Não execute operações destrutivas** sem autorização explícita.
11. **Não faça commit ou push** sem autorização explícita do usuário.
12. **Não modifique outros projetos** em `Aplicativos/`.

## Especificidades do Cantare

### Prioridades
- **Funcionamento offline** durante apresentações — Requisito inegociável.
- **Confiabilidade do acompanhamento** — Precisão > velocidade > recursos extras.
- **Prova de conceito primeiro** — Validar reconhecimento vocal cantado antes de construir o app completo.

### Restrições Técnicas Conhecidas
- Reconhecimento de fala cantada é mais difícil que fala falada (melodia, prolongamentos, vibrato).
- Latência deve ser imperceptível (< 100ms ideal, < 200ms aceitável).
- Deve funcionar em dispositivos móveis comuns (CPU/GPU limitados).
- Ruído ambiente (instrumentos, plateia) interfere no microfone.

### O que NÃO fazer nesta fase
- Não escolha framework definitivo (React Native, Flutter, nativo).
- Não implemente reconhecimento de áudio.
- Não crie interface de usuário.
- Não configure CI/CD.
- Não adicione dependências.

### Próximos Passos Esperados
1. Pesquisa e validação de tecnologias de reconhecimento vocal cantado.
2. Prova de conceito: acompanhamento de letra a partir de áudio real.
3. Definição de arquitetura baseada em evidências.
4. Só então: desenvolvimento do aplicativo.

## Passagem de Contexto entre IAs

Ao encerrar uma sessão, atualize:
- `STATUS.md` — O que foi feito, o que falhou, onde parou.
- `PENDENCIAS.md` — Novas dúvidas surgidas.
- `DECISOES.md` — Decisões tomadas na sessão.

A próxima IA deve conseguir continuar lendo apenas estes arquivos.