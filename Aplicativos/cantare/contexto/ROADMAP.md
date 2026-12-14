# ROADMAP.md — Cantare

## Visão Geral

O desenvolvimento do Cantare segue uma abordagem baseada em **validação antes de implementação**. Cada etapa deve ser concluída e validada antes de iniciar a próxima. Nenhuma etapa é marcada como concluída sem execução e evidência.

---

## Etapas

### 1. Descoberta e Definição dos Requisitos
**Status:** Em andamento (documentação inicial concluída)

- [x] Documentar visão, propósito, público-alvo (CONTEXTO.md)
- [x] Listar restrições conhecidas (CONTEXTO.md)
- [x] Separar requisitos confirmados, propostos, indefinidos (REQUISITOS.md)
- [x] Registrar questões em aberto (PENDENCIAS.md)
- [ ] Entrevistas com cantores/usuários potenciais
- [ ] Definição de critérios de aceite para MVP
- [ ] Priorização final de requisitos para v1

**Critério de conclusão:** REQUISITOS.md validado com stakeholders, PENDENCIAS.md reduzido a questões técnicas.

---

### 2. Pesquisa e Validação das Tecnologias de Reconhecimento Vocal
**Status:** Não iniciado

- [ ] Levantamento de abordagens: ASR cantado, pitch tracking, forced alignment, hybrid.
- [ ] Avaliação de modelos/bibliotecas: Whisper, Vosk, CREPE, PyWorld, Essentia, MFA, custom.
- [ ] Testes de latência e precisão em dispositivo móvel (Android/iOS).
- [ ] Avaliação de ruído ambiente (instrumentos, plateia).
- [ ] Avaliação de variações: repetição, salto, improvisação, rubato.
- [ ] Decisão: processamento 100% local vs. híbrido (offline obrigatório para apresentação).
- [ ] Registro de decisão em DECISOES.md.

**Critério de conclusão:** Prova de conceito funcional demonstrando acompanhamento básico em áudio real, com métricas documentadas.

---

### 3. Prova de Conceito do Acompanhamento de Letras
**Status:** Não iniciado

- [ ] Pipeline mínimo: áudio → features → alinhamento → posição na letra.
- [ ] Testes com letras reais (diferentes estruturas, idiomas, tempos).
- [ ] Simulação de variações: repetição de verso, salto para refrão, rubato.
- [ ] Métricas: precisão de posição, latência, robustez a ruído.
- [ ] Validação offline completa.
- [ ] Decisão de arquitetura baseada em evidências (ARQUITETURA.md, DECISOES.md).

**Critério de conclusão:** PoC validado tecnicamente, arquitetura definida, decisão de plataforma/framework registrada.

---

### 4. Desenvolvimento do Aplicativo
**Status:** Não iniciado (aguarda etapa 3)

- [ ] Configuração de projeto (framework definido na etapa 3).
- [ ] Arquitetura base: navegação, estado, persistência local.
- [ ] Módulo de áudio: captura, buffer, pré-processamento, thread de inferência.
- [ ] Módulo de acompanhamento: integração com modelo validado.
- [ ] Interface de apresentação: tela cheia, letra sincronizada, controles mínimos.
- [ ] Testes automatizados (unitários, integração do pipeline de áudio).
- [ ] Build e distribuição para testes internos.

**Critério de conclusão:** App funcional em dispositivo, acompanhando letras em tempo real offline, com interface de apresentação usável.

---

### 5. Importação e Gerenciamento de Músicas
**Status:** Não iniciado

- [ ] Parser para formatos: texto simples, ChordPro, PDF (OCR/texto), MusicXML.
- [ ] Editor de metadados: título, artista, tom, andamento, estrutura (estrofe, refrão, ponte).
- [ ] Biblioteca: listagem, busca, filtros, ordenação, favoritos.
- [ ] Edição de letra e sincronização manual (fallback).
- [ ] Exportação/backup da biblioteca.
- [ ] Validação com usuários reais.

**Critério de conclusão:** Usuário consegue importar, organizar e editar músicas sem fricção.

---

### 6. Modo de Apresentação
**Status:** Não iniciado

- [ ] Tela cheia, alto contraste, fonte configurável.
- [ ] Visualização: rolagem suave, destaque de linha atual, paginação.
- [ ] Controles: play/pause manual, salto para seção, reinício.
- [ ] Modo "setlist": sequência de músicas com transição.
- [ ] Orientação retrato/paisagem.
- [ ] Bloqueio de tela/notificações durante apresentação.
- [ ] Teste em condições de palco (brilho, distância, iluminação).

**Critério de conclusão:** Modo apresentação usável em ensaio real sem intervenção técnica.

---

### 7. Sincronização Inteligente
**Status:** Não iniciado (evolução contínua do núcleo)

- [ ] Detecção robusta de: repetição, salto, rubato, prolongamento, improvisação.
- [ ] Recuperação automática após perda de sincronia.
- [ ] Confiança do modelo exibida (indicador visual sutil).
- [ ] Calibração opcional por voz do usuário.
- [ ] Suporte a múltiplos cantores (duetos, corais) — futuro.
- [ ] Aprendizado contínuo local (opcional, preservando privacidade).

**Critério de conclusão:** Acompanhamento resiliente às variações reais de performance.

---

### 8. Testes em Situações Reais
**Status:** Não iniciado

- [ ] Testes em ensaios com banda completa.
- [ ] Testes em apresentações reais (pequeno porte).
- [ ] Coleta de feedback qualitativo e quantitativo.
- [ ] Medição de latência, precisão, bateria, estabilidade em campo.
- [ ] Correção de bugs e ajustes de UX baseados em uso real.
- [ ] Testes de acessibilidade (tamanho fonte, contraste, VoiceOver/TalkBack).

**Critério de conclusão:** App validado em condições de uso real por múltiplos cantores.

---

### 9. Otimização e Publicação
**Status:** Não iniciado

- [ ] Otimização de performance (memória, CPU, bateria, tamanho do app).
- [ ] Polimento de UX/UI.
- [ ] Documentação de usuário (manual, FAQ, vídeos).
- [ ] Preparação para stores (Play Store, App Store) — se aplicável.
- [ ] Estratégia de distribuição (gratuito, freemium, open source).
- [ ] Lançamento v1.0.
- [ ] Monitoramento pós-lançamento (crashes, feedback, métricas).

**Critério de conclusão:** v1.0 publicado e estável.

---

## Observações

- Etapas 1–3 são **obrigatórias e sequenciais**. Não inicie etapa 4 sem validação da etapa 3.
- Etapas 5–7 podem ter desenvolvimento paralelo após etapa 4 base pronta.
- Etapa 8 requer etapa 6 funcional.
- Etapa 9 requer etapa 8 concluída.
- Qualquer mudança de escopo deve ser registrada em DECISOES.md e refletida aqui.