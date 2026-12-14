# DECISOES.md — Cantare

## Registro de Decisões Técnicas

Toda decisão técnica relevante deve ser registrada aqui com: **data**, **contexto**, **alternativas consideradas**, **decisão**, **justificativa** e **impacto**.

---

### DEC-001: Nome do Projeto
- **Data:** 14/12/2026
- **Contexto:** Necessidade de identidade para o aplicativo de acompanhamento vocal.
- **Alternativas:** Cantare, VocalSync, LyricFollow, AutoCanto, SongTrack.
- **Decisão:** **Cantare** (latim: "cantar", infinitivo; imperativo: "cante").
- **Justificativa:** Curto, sonoro, significado direto, disponível como marca em contextos relevantes.
- **Impacto:** Nome definitivo para branding, package ID, repositório.

---

### DEC-002: Objetivo Central
- **Data:** 14/12/2026
- **Contexto:** Definição do problema principal a resolver.
- **Alternativas:** 
  - A) Karaokê com scroll automático.
  - B) Acompanhamento de letra por reconhecimento vocal cantado.
  - C) Metrônomo visual para cantores.
  - D) Gravador de ensaios com marcação de letra.
- **Decisão:** **B) Acompanhamento automático de letras pela voz da cantora em tempo real.**
- **Justificativa:** Diferencial de mercado, resolve dor real (mãos livres, adaptação a performance), base técnica desafiadora mas viável.
- **Impacto:** Direciona toda arquitetura para pipeline de áudio → alinhamento → UI sincronizada.

---

### DEC-003: Prioridade: Funcionamento Confiável Durante Apresentações
- **Data:** 14/12/2026
- **Contexto:** Trade-offs entre features, plataformas, qualidade.
- **Alternativas:** 
  - Priorizar número de features (importação, setlist, temas, cloud sync).
  - Priorizar plataformas (Android + iOS + Desktop simultâneo).
  - Priorizar confiabilidade do core (acompanhamento) em uma plataforma.
- **Decisão:** **Confiabilidade do acompanhamento vocal > número de features > multiplataforma.**
- **Justificativa:** Se o core falha no palco, o app não serve. MVP deve fazer uma coisa bem feita.
- **Impacto:** Escopo reduzido para v1. Recursos secundários (setlist, cloud, multi-idioma) postergados.

---

### DEC-004: Desenvolvimento Iniciado pela Prova de Conceito (PoC)
- **Data:** 14/12/2026
- **Contexto:** Incerteza técnica sobre viabilidade de reconhecimento vocal cantado em dispositivo móvel offline.
- **Alternativas:** 
  - Iniciar desenvolvimento full-stack (app + backend + modelo) assumindo viabilidade.
  - Fazer PoC isolada do core de áudio antes de qualquer código de app.
  - Comprar/licenciar SDK de terceiros.
- **Decisão:** **PoC isolada do pipeline de áudio (captura → alinhamento → posição) antes de construir o aplicativo.**
- **Justificativa:** Risco técnico alto. Falha na PoC = redirecionamento ou cancelamento precoce. Sucesso = base para arquitetura.
- **Impacto:** Atraso aparente no "app visível", mas redução drástica de risco. Cronograma realista só após PoC.

---

### DEC-005: Arquitetura Ainda Não Definida
- **Data:** 14/12/2026
- **Contexto:** Múltiplas opções viáveis para plataforma, framework, modelo de ML, pipeline de áudio.
- **Alternativas:** Ver ARQUITETURA.md para lista completa.
- **Decisão:** **Nenhuma decisão de arquitetura tomada. Aguarda validação técnica na PoC (ROADMAP etapas 2-3).**
- **Justificativa:** Escolha prematura geraria retrabalho. Decisão baseada em evidências (latência, precisão, tamanho, bateria) medida em dispositivo real.
- **Impacto:** Todos os documentos de arquitetura mantêm alternativas abertas. DECISOES.md será atualizado quando houver escolha.

---

### DEC-006: Funcionamento Offline Obrigatório Durante Apresentação
- **Data:** 14/12/2026
- **Contexto:** Cenário de uso real (palco) frequentemente sem internet confiável.
- **Alternativas:** 
  - Online-first com cache offline.
  - Híbrido: online para melhoria, offline funcional.
  - 100% offline sempre.
- **Decisão:** **100% offline durante apresentação. Melhorias online (atualização de modelos, sync biblioteca) apenas opcionais e em background.**
- **Justificativa:** Confiabilidade zero-dependência. Privacidade (áudio nunca sai do dispositivo). Simplicidade operacional.
- **Impacto:** Modelos embutidos no binário. Tamanho do app maior. Atualizações de modelo via release de app ou download opcional.

---

### DEC-007: Letra Conhecida Previamente (Forced Alignment / Lyric-Guided)
- **Data:** 14/12/2026
- **Contexto:** Usuário importa a letra antes da apresentação.
- **Alternativas:** 
  - ASR aberto (reconhece qualquer fala/canto).
  - Alinhamento guiado por letra conhecida (forced alignment, lyric alignment).
- **Decisão:** **Abordagem baseada em letra conhecida (forced alignment / lyric-guided alignment).**
- **Justificativa:** Problema muito mais tratado (alinhamento vs. reconhecimento livre). Precisão muito maior. Modelo menor/mais rápido. Evita alucinações de ASR.
- **Impacto:** Pipeline assume letra como entrada. Necessita importação robusta. ASR aberto só se necessário para letras não importadas (futuro).

---

### DEC-008: Privacidade: Áudio Nunca Sai do Dispositivo
- **Data:** 14/12/2026
- **Contexto:** LGPD, GDPR, expectativa de usuários, sensibilidade de dados de voz.
- **Alternativas:** 
  - Enviar áudio para nuvem para processamento pesado.
  - Processamento local com telemetria anônima.
  - Processamento 100% local, zero telemetria de áudio.
- **Decisão:** **Processamento 100% local. Nenhum áudio bruto, features ou transcrição sai do dispositivo sem consentimento explícito e informado.**
- **Justificativa:** Confiança do usuário. Conformidade legal. Funcionamento offline alinhado.
- **Impacto:** Modelos devem rodar no dispositivo. Limita tamanho/complexidade do modelo. Telemetria apenas métricas agregadas opt-in (crashes, latência média).

---

## Como Registrar Novas Decisões

Use o formato:

```
### DEC-XXX: Título Curto
- **Data:** DD/MM/AAAA
- **Contexto:** Situação que exigiu a decisão.
- **Alternativas:** Opções consideradas.
- **Decisão:** Escolha feita.
- **Justificativa:** Por que esta opção.
- **Impacto:** Consequências para arquitetura, escopo, cronograma, usuários.
```

Numeração sequencial (DEC-009, DEC-010...). Registre **antes** de implementar.