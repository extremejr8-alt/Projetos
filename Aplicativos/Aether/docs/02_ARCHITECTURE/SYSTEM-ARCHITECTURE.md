# System Architecture — Project Aether 2.0

> Wake-on-LAN/inicialização remota é Etapa 12; até lá, o PC será ligado manualmente. Aether Host é Etapa 3, Core é Etapa 4. Ver [[00_CORE/MASTER-DEVELOPMENT-PLAN]].

Links: [[HOME]] · [[00_CORE/PROJECT-IDENTITY]] · [[01_PRODUCT/PRODUCT_REQUIREMENTS]] · [[02_ARCHITECTURE/ANDROID-ARCHITECTURE]] · [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]] · [[02_ARCHITECTURE/NETWORKING-AND-WOL]] · [[02_ARCHITECTURE/STREAMING-INTEGRATION]] · [[06_DECISIONS/ADR-INDEX]]

> Arquitetura-alvo conceitual. Componentes e integrações ainda não implementados/validados. Ver [[00_CORE/CURRENT-STATE]].

## Visão

Aether Mobile é o console Android. Aether Host administra o PC Windows. Aether Core coordena comunicação, autenticação, estados e sessões. O J4 pode atuar como relay auxiliar de Wake-on-LAN, mas não é requisito obrigatório. Sunshine/Moonlight ou alternativa compatível podem fornecer streaming de jogos/desktop.

## Componentes

### Aether Mobile
- Splash e decisão de entrada conforme estado real.
- Navegação de console e biblioteca.
- Aplicativos, jogos, controle e configurações.
- Cliente autenticado do Core/Host.
- Interface de terminal, web e streaming.
- Preferências e estado de sessões.

### Aether Host
- Estado/readiness do Windows.
- Inventário de aplicativos e jogos permitidos.
- Inicialização controlada de aplicativos por IDs configurados.
- Gerenciamento de processos e sessões persistentes.
- Interface segura para status, métricas e ações administrativas.
- Ponte para sessão gráfica interativa quando necessária.

### Aether Core
- Identidade e pareamento de dispositivos.
- Comunicação autenticada.
- Coordenação de estado e heartbeat.
- Descoberta/registro de serviços.
- Gerenciamento de sessões e reconexão.
- Contratos compartilhados entre Mobile, Host e relay.

### J4 auxiliar (opcional)
- Dispositivo Android 9 com Termux/Tailscale, se validado.
- Pode receber solicitação autenticada e emitir Magic Packet na LAN.
- Pode auxiliar diagnóstico/relay.
- Não executa Claude, Codex, jogos ou streaming.
- Não deve se tornar dependência rígida; permitir substituição por roteador ou outro relay.

### Sunshine/Moonlight
- Streaming de vídeo/áudio e encaminhamento de input.
- Integração, licença, API e compatibilidade devem ser validadas antes de escolher incorporação ou processo separado.

## Tipos de execução

1. Terminal interativo: Codex CLI e Claude Code em processos Windows com PTY/ConPTY, gerenciamento de sessão e reconexão.
2. Interface web: 9Router e serviços web locais apresentados dentro do Aether por canal autenticado.
3. Aplicativo gráfico/jogo: streaming interativo de janela ou desktop.
4. Desktop completo: acesso remoto alternativo.

Não forçar todos os aplicativos pelo mesmo mecanismo.

## Fluxo de inicialização

1. Abrir Aether Mobile e mostrar splash breve.
2. Consultar Core/Host e classificar estado.
3. Host pronto: ir direto à tela inicial.
4. PC confirmado desligado: mostrar tela Ligar Computador.
5. Acionar WoL diretamente ou pelo relay J4 configurado.
6. Mostrar progresso e aguardar Windows/Host.
7. Host pronto: entrar automaticamente no console.
8. Estado desconhecido/inacessível: diagnóstico e recuperação; nunca assumir desligamento nem permanecer indefinidamente na splash.

## Estados separados

- PC desligado confirmado.
- PC acordando/iniciando.
- Windows iniciado.
- Aether Host indisponível.
- Host pronto.
- Sunshine/streaming indisponível.
- Sessão iniciando/ativa/encerrando.
- Rede ou relay indisponível.
- Estado desconhecido.

Ping isolado não comprova Windows pronto. Host pronto não comprova Sunshine pronto. Sunshine pronto não comprova jogo iniciado nem stream saudável.

## Segurança

- Sem shell arbitrário remoto.
- Aplicativos iniciados por registros/IDs previamente autorizados.
- Autenticação e autorização por dispositivo.
- Comunicação criptografada e segredos protegidos.
- Não expor interfaces administrativas ou Sunshine diretamente à internet.
- Confirmação para ações de energia e outras ações destrutivas.
- Separar plano de controle de streaming e sessão gráfica.

## Decisões abertas

- Linguagem e modelo de execução do Host.
- Contratos/protocolo e autenticação.
- J4 ou outro relay WoL.
- Estratégia de terminal interativo Windows.
- Integração Sunshine/Moonlight e obrigações GPL.
- Streaming de janela versus desktop.
- Catálogo e metadados de aplicativos/jogos.
- Acesso remoto externo e limites de rede.

Registrar decisões relevantes como ADR antes de implementar.
