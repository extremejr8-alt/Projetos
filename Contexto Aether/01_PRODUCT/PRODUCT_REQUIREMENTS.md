# Product Requirements — Project Aether 2.0

Links: [[HOME]] · [[00_CORE/PROJECT-IDENTITY]] · [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[03_ENGINEERING/TEST-STRATEGY]] · [[06_DECISIONS/INITIAL-DECISIONS]]

> Requisitos aprovados como direção de produto; não significa que estejam implementados. Consulte [[00_CORE/CURRENT-STATE]].

## Objetivo

Criar um console remoto pessoal para Android que permita ligar e administrar o PC Windows, navegar por uma biblioteca de jogos/aplicativos e utilizar remotamente programas executados no computador.

## Requisitos funcionais

### P0 — Essenciais para o primeiro produto
- RF-001: Splash breve que verifica o estado do Aether Host.
- RF-002: Se PC/Host estiverem prontos, entrar diretamente na tela inicial.
- RF-003: Se PC estiver confirmado desligado, mostrar botão Ligar Computador.
- RF-004: Diferenciar PC desligado de falha de rede, J4 offline ou Host indisponível.
- RF-005: Implementar timeout, diagnóstico e tentativa de reconexão.
- RF-006: Console visual com Início, Jogos, Aplicativos, Painel de Controle e Configurações.
- RF-007: Comunicação autenticada entre Aether Mobile, Core e Host.
- RF-008: Iniciar aplicativos autorizados no PC por identificadores/configurações validados.
- RF-009: Integrar Codex CLI e Claude Code por terminal interativo persistente.
- RF-010: Integrar 9Router por interface web segura.
- RF-011: Permitir reconectar a sessões de terminal enquanto os processos permanecerem ativos.
- RF-012: Disponibilizar desktop remoto completo como alternativa.
- RF-013: Painel de status e ações administrativas protegidas.

### P1 — Streaming e biblioteca
- RF-014: Biblioteca de jogos cadastrados/detectados no PC.
- RF-015: Iniciar jogo no PC e transmitir áudio/vídeo para Android.
- RF-016: Controles touchscreen e suporte a gamepad compatível.
- RF-017: Streaming interativo de aplicativos gráficos.
- RF-018: Favoritos, recentes, categorias, capas e configurações por item.
- RF-019: Perfis de resolução, FPS, bitrate e controles.
- RF-020: Métricas de streaming e estado de sessão.

### P2 — Administração e expansão
- RF-021: Monitorar CPU, RAM, GPU, armazenamento, temperatura quando disponível e rede.
- RF-022: Listar processos e serviços autorizados.
- RF-023: Visualizar logs e acessar diretórios explicitamente permitidos.
- RF-024: Transferir arquivos por caminhos autorizados.
- RF-025: Gerenciar dispositivos e preferências.
- RF-026: Aether TV e Aether Portable em fases futuras.

## Tipos de experiência

| Tipo | Exemplos | Mecanismo pretendido |
|---|---|---|
| Terminal | Codex CLI, Claude Code | Sessão terminal interativa persistente no Windows |
| Web | 9Router | WebView/navegador integrado por canal seguro |
| Gráfico | Claude Desktop e outros | Streaming de janela ou desktop |
| Jogos | Jogos instalados no PC | Streaming interativo e controles |
| Desktop | Windows completo | Cliente de desktop remoto |

## Requisitos não funcionais

- RNF-001: Autenticação e autorização por dispositivo.
- RNF-002: Comunicação criptografada.
- RNF-003: Segredos protegidos e nunca registrados em logs.
- RNF-004: Comandos e caminhos restritos; não aceitar shell arbitrário.
- RNF-005: UI utilizável por toque, teclado e gamepad quando aplicável.
- RNF-006: Estados de conexão explícitos, timeout e reconexão.
- RNF-007: Sessões persistentes independentes da conexão móvel.
- RNF-008: Desempenho medido em dispositivos e redes reais.
- RNF-009: Build reproduzível, versionado e documentado.
- RNF-010: Ações destrutivas exigem confirmação.

## Fora do escopo inicial

- Cloud gaming comercial.
- Protocolo proprietário de vídeo.
- Compatibilidade universal com todos os launchers/aplicativos.
- Execução de jogos exigentes no Android.
- Exposição de serviços administrativos diretamente à internet.
- Aether TV/Portable antes da validação do Android.

## Critérios de aceitação

Não marcar requisito como concluído apenas por existir tela ou código. Exigir teste observável e registrar ambiente, passos, resultado e evidência.
