# Architecture Decision Records — Index

Links: [[HOME]] · [[06_DECISIONS/INITIAL-DECISIONS]] · [[06_DECISIONS/ADR-TEMPLATE]] · [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[00_CORE/CURRENT-STATE]]

Registre decisões que afetam arquitetura, segurança, dependências, licenças, compatibilidade, custo ou manutenção. Um item neste índice não significa que existe ADR técnico completo.

## Registros

- ADR-0001: Identidade e escopo original do Project Aether — aprovado como direção do produto.
- ADR-0002: Android como plataforma prioritária — aprovado.
- ADR-0003: TV Edition como fase futura — aprovado.
- ADR-0004: Obsidian + Markdown como memória portátil — aprovado.
- ADR-0005: Sunshine como servidor pretendido — direção escolhida, integração a validar.
- ADR-0006: Moonlight Android como base pretendida — direção escolhida, integração/licença a validar.
- ADR-0007: C#/.NET para Windows Agent — proposta não aprovada; substituída por ADR-0009 no Windows 10 Pro 22H2.
- ADR-0008: Console remoto unificado para jogos e aplicativos — direção de produto aprovada em 2026-12-01; ver [[06_DECISIONS/ADR-0008-UNIFIED-REMOTE-CONSOLE]].
- ADR-0009: Runtime do Aether Host (Python 3.15 stdlib + ctypes no Windows 10 Pro 22H2) — aprovado em 2026-12-03 (`D3.1`); ver [[06_DECISIONS/ADR-0009-HOST-RUNTIME-PYTHON]].
- ADR-0010: Modelo de execução do Aether Host (agente na sessão do usuário + IPC local ACL/SID, sem serviço/Session 0) — aprovado em 2026-12-03 (`D3.2`); ver [[06_DECISIONS/ADR-0010-HOST-USER-SESSION-AND-LOCAL-IPC]].

Criar ADR individual para decisões técnicas relevantes. Não promover propostas a aprovadas sem decisão explícita.
