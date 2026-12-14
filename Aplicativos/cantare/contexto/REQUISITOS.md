# REQUISITOS.md — Cantare

## Legenda

- ✅ **Confirmado** — Decisão tomada, implementação obrigatória.
- 🔄 **Proposto** — Sugestão válida, precisa de validação/confirmação.
- ❓ **Indefinido** — Em aberto, requer pesquisa ou decisão.

---

## Requisitos Funcionais

### Importação e Biblioteca

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RF-01 | Importar letras de arquivo de texto simples | 🔄 | Formato base, delimitadores de seção |
| RF-02 | Importar letras de PDF (extração de texto) | 🔄 | Requer OCR ou PDF com texto selecionável |
| RF-03 | Importar ChordPro (.cho, .pro, .chordpro) | 🔄 | Padrão comum entre músicos |
| RF-04 | Importar MusicXML | ❓ | Avaliar necessidade real |
| RF-05 | Editor de metadados (título, artista, tom, BPM, estrutura) | ✅ | Essencial para organização |
| RF-06 | Biblioteca com busca, filtros, ordenação | ✅ | Mínimo viável |
| RF-07 | Edição manual de letra e sincronização | 🔄 | Fallback quando automático falha |
| RF-08 | Exportação/backup da biblioteca | 🔄 | Formato proprietário ou padrão |

### Modo Apresentação

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RF-09 | Tela cheia, alto contraste, fonte configurável | ✅ | Acessibilidade básica |
| RF-10 | Destaque visual da linha/trecho atual | ✅ | Core do acompanhamento |
| RF-11 | Rolagem suave automática sincronizada | ✅ | Core |
| RF-12 | Paginação alternativa à rolagem | 🔄 | Preferência de usuário |
| RF-13 | Controles: play/pause, salto para seção, reinício | ✅ | Controle manual de emergência |
| RF-14 | Modo setlist (sequência de músicas) | 🔄 | Para shows completos |
| RF-15 | Bloqueio de notificações/tela durante apresentação | ✅ | Evita interrupções |
| RF-16 | Orientação retrato e paisagem | 🔄 | Tablets em pé vs. deitado |

### Acompanhamento Vocal (Core)

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RF-17 | Captura de áudio do microfone em tempo real | ✅ | Base |
| RF-18 | Identificação de posição na letra a partir do áudio | ✅ | Objetivo central |
| RF-19 | Atualização de exibição sincronizada (< 200ms latência) | ✅ | Requisito de UX |
| RF-20 | Funcionamento 100% offline durante apresentação | ✅ | Inegociável |
| RF-21 | Resiliência a repetição de palavras/versos | 🔄 | Comum em performances |
| RF-22 | Resiliência a salto para estrofes anteriores/posteriores | 🔄 | Repetição de refrão, etc. |
| RF-23 | Resiliência a variação de velocidade (rubato, accelerando) | 🔄 | Expressão musical |
| RF-24 | Resiliência a prolongamento de notas (fermatas) | 🔄 | Comum em finais |
| RF-25 | Resiliência a improvisações vocais | ❓ | Grau de tolerância a definir |
| RF-26 | Resiliência a ruído de instrumentos/ambiente | 🔄 | Palco real |
| RF-27 | Detecção de perda de sincronia e recuperação automática | 🔄 | Auto-correção |
| RF-28 | Indicador sutil de confiança do acompanhamento | ❓ | UX para cantor saber se confia |
| RF-29 | Calibração opcional por voz do usuário | ❓ | Pode melhorar precisão |

### Configuração e Usabilidade

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RF-30 | Configuração de sensibilidade do microfone | 🔄 | Ambientes variados |
| RF-31 | Seleção de dispositivo de áudio (interno, USB, interface) | 🔄 | Profissionais usam interfaces |
| RF-32 | Tema claro/escuro | 🔄 | Palco escuro vs. ensaio claro |
| RF-33 | Idiomas da interface (PT-BR, EN, outros) | ❓ | Iniciar com PT-BR |
| RF-34 | Ajuda/tutorial integrado | 🔄 | Onboarding |

---

## Requisitos Não-Funcionais

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RNF-01 | Latência fim-a-fim < 200ms (ideal < 100ms) | ✅ | Crítico para UX |
| RNF-02 | Funcionamento offline completo (apresentação) | ✅ | Inegociável |
| RNF-03 | Consumo de bateria < 20% em 1h de uso contínuo | 🔄 | Alvo |
| RNF-04 | Tamanho do app < 100MB (incluindo modelos) | 🔄 | Distribuição |
| RNF-05 | Inicialização do modo apresentação < 3s | 🔄 | Praticidade |
| RNF-06 | Suporte Android API 24+ (Android 7.0+) | 🔄 | Cobertura ampla |
| RNF-07 | Suporte iOS 15+ | 🔄 | Se multiplataforma |
| RNF-08 | Privacidade: nenhum áudio sai do dispositivo | ✅ | LGPD/GDPR |
| RNF-09 | Acessibilidade: TalkBack/VoiceOver, fonte dinâmica | 🔄 | Inclusão |
| RNF-10 | Estabilidade: 0 crashes em 1h de apresentação | ✅ | Confiabilidade |

---

## Requisitos de Plataforma e Distribuição

| ID | Requisito | Status | Observações |
|----|-----------|--------|-------------|
| RP-01 | Plataforma inicial: Android | 🔄 | Maior base, acesso a microfone fácil |
| RP-02 | Plataforma secundária: iOS | ❓ | Avaliar após PoC Android |
| RP-03 | Desktop (Windows/macOS/Linux) | ❓ | Para ensaio/preparação |
| RP-04 | Distribuição via Play Store | 🔄 | Padrão |
| RP-05 | Distribuição via F-Droid / GitHub Releases | ❓ | Opção open source |
| RP-06 | Atualizações over-the-air (sem store) | ❓ | Para iteração rápida |

---

## Observações

- Requisitos **confirmados (✅)** são a base do MVP. Não serão removidos sem justificativa forte registrada em DECISOES.md.
- Requisitos **propostos (🔄)** devem ser validados na etapa de pesquisa (ROADMAP etapa 2) ou testes com usuários.
- Requisitos **indefinidos (❓)** requerem decisão explícita antes de implementação.
- Novos requisitos devem ser adicionados aqui com ID sequencial e status inicial ❓.