# Initial Decisions — Project Aether

Links: [[HOME]] · [[06_DECISIONS/ADR-INDEX]] · [[00_CORE/PROJECT-IDENTITY]] · [[00_CORE/CURRENT-STATE]] · [[00_CORE/INITIAL-DECISIONS-NOTE]]

## Aprovadas como direção do produto

- D-001 — Nome oficial: Project Aether.
- D-002 — Android como plataforma prioritária.
- D-003 — TV/TV Stick em fase futura.
- D-004 — Obsidian/Markdown como memória portátil.
- D-005 — Preferência por orçamento inicial zero e ferramentas disponíveis.
- D-008 — Console remoto unificado: biblioteca de jogos e aplicativos, interface inspirada em PS5/SteamOS e execução no PC com apresentação remota no Android.
- D-009 — Fluxo de inicialização condicional: PC pronto entra direto; PC desligado confirmado mostra botão WoL; inacessível mostra diagnóstico.
- D-010 — Experiências remotas por tipo: terminal persistente, interface web, streaming gráfico/jogos e desktop remoto.
- D-011 — J4 é relay auxiliar opcional, não dependência obrigatória.
- D-012 — Protocolo de desenvolvimento por etapas com plano e aprovação explícita antes da implementação.

## Direções técnicas escolhidas, ainda sujeitas à validação

- Sunshine como servidor pretendido.
- Moonlight Android como base pretendida para streaming.
- Wake-on-LAN para inicialização.
- Kotlin + Jetpack Compose para Android.
- C#/.NET como candidato para Windows Host.

## Não decisões

- Linguagem final do Host.
- Arquitetura/protocolo do Core.
- Modelo de execução do Host na sessão interativa.
- Integração/incorporação Moonlight e conformidade GPL.
- Terminal persistente Windows.
- Estratégia de descoberta e autenticação.
- Acesso remoto pela internet e relay WoL.
- Catálogo e metadados de jogos/aplicativos.
