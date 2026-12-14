# Networking and Wake-on-LAN

Links: [[HOME]] · [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]] · [[03_ENGINEERING/TEST-STRATEGY]] · [[06_DECISIONS/INITIAL-DECISIONS]]

> WoL é requisito pretendido, mas o funcionamento remoto não foi validado. Por decisão de 2026-12-02, planejamento/testes/integração pertencem à Etapa 12; o PC será ligado manualmente até lá. J4 é relay opcional. Ver [[00_CORE/MASTER-DEVELOPMENT-PLAN]], [[00_CORE/CURRENT-STATE]] e [[04_OPERATIONS/ENVIRONMENT-INVENTORY]].

## Objetivo

Permitir que Aether Mobile solicite a inicialização do PC com segurança e identifique quando Windows e Aether Host realmente estão prontos.

## Wake-on-LAN

Dependências possíveis:
- Placa-mãe e NIC compatíveis.
- Alimentação standby.
- BIOS/UEFI e driver configurados.
- MAC correto.
- Magic Packet enviado no segmento de rede apropriado.
- Roteador/rede que permita o mecanismo utilizado.

WoL em S5/desligamento completo não é garantido. Suspensão, hibernação e desligamento variam conforme hardware e firmware.

## J4 como relay opcional

O Samsung J4 com Android 9/Termux/Tailscale pode ser avaliado como dispositivo sempre ligado para:
- receber uma solicitação autenticada do Aether;
- emitir Magic Packet na LAN;
- fornecer diagnóstico básico de conectividade;
- atuar como relay quando o telefone estiver fora de casa.

Limitações a validar: suspensão do Android, execução contínua, bateria/energia, Wi-Fi, Tailscale, reinicialização do aparelho e disponibilidade do processo. O J4 não executará jogos, Claude, Codex ou streaming. A arquitetura deve permitir substituí-lo por roteador ou outro dispositivo.

## Fluxo correto

1. Aether consulta estado conhecido.
2. Se Host responde, entrar diretamente no console.
3. Se PC estiver confirmado desligado, oferecer botão para ligar.
4. Enviar Magic Packet diretamente na LAN ou via relay configurado.
5. Aguardar o PC aparecer.
6. Verificar Windows/Host.
7. Verificar Sunshine/serviço de streaming separadamente.
8. Confirmar sessão/aplicativo quando iniciado.

Não usar apenas ping ou atraso fixo como confirmação.

## Acesso externo

Tailscale/WireGuard podem fornecer conectividade privada, mas não garantem que broadcast WoL atravesse sub-redes. Pode ser necessário relay local. Não expor Sunshine nem interfaces administrativas diretamente à internet.

## Dados pendentes

- Modelo e configuração da placa-mãe.
- NIC/driver e suporte WoL em estados de energia.
- Modelo do roteador e topologia.
- Possibilidade de Ethernet.
- Testes locais e externos autorizados.
- Confiabilidade do J4 como relay.
