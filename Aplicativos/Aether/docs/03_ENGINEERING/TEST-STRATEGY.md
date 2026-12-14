# Test Strategy — Project Aether 2.0

Links: [[HOME]] · [[01_PRODUCT/PRODUCT_REQUIREMENTS]] · [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[03_ENGINEERING/DEVELOPMENT-RULES]] · [[04_OPERATIONS/CHANGELOG]]

> Estratégia planejada; testes não foram executados apenas por constarem neste documento. WoL/relay serão testados na Etapa 12; o PC será ligado manualmente nas etapas anteriores. Ver [[00_CORE/MASTER-DEVELOPMENT-PLAN]].

## Camadas

### Unitários
- Estados de conexão e inicialização.
- Parser/configuração da biblioteca.
- Construção e validação de Magic Packet.
- Autorização e validação de comandos.
- Máquina de estados de sessões.
- Gerenciamento de catálogo.

### Integração
- Mobile ↔ Core ↔ Host.
- Host ↔ processos/sessões Windows.
- Terminal persistente e reconexão.
- Interface web 9Router.
- Aether ↔ Sunshine/Moonlight.
- Persistência e pareamento.

### Dispositivo real
- Wake-on-LAN e relay J4.
- Splash com PC ligado/desligado/inacessível.
- Teclado, toque e lifecycle Android.
- Decoder, áudio, input e gamepad.
- Streaming local e remoto.
- Reconexão após perda de rede.
- Adaptação celular/tablet.

## Matriz inicial

| Cenário | Resultado esperado |
|---|---|
| PC e Host prontos | Entrar direto na tela inicial |
| PC desligado confirmado | Exibir botão Ligar Computador |
| WoL acionado | Mostrar progresso e aguardar Host |
| Rede indisponível | Diagnóstico, não declarar PC desligado |
| J4 offline | Informar relay indisponível e alternativa |
| Windows iniciou, Host não | Estado de espera/erro recuperável |
| Host pronto, Sunshine indisponível | Console disponível; streaming marcado indisponível |
| Codex/Claude em execução e Mobile fecha | Processo permanece conforme política de sessão |
| Mobile reconecta | Recuperar sessão ativa |
| 9Router indisponível | Mensagem clara, sem travar UI |
| Jogo não inicia | Erro claro e retorno ao console |
| Controle desconectado | Usuário informado |
| Desligamento remoto | Confirmação explícita |

## Desempenho

Começar com alvo de validação 1080p/60 FPS quando hardware/rede permitirem; ajustar com medições. 4K/120 FPS não são promessas.

Registrar modelo do cliente, versão Android, host, GPU/driver, versões de streaming, rede, resolução/FPS/bitrate/codec e métricas observadas.
