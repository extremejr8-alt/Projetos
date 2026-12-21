# Status v1.2

## Implementado

- Agente Termux Python, sem root, com GET autenticados para health, métricas, serviços e sistema.
- HMAC-SHA256 em solicitações/respostas, anti-replay, identidade persistente e API sem rotas de controle.
- POCO permite configurar IP/porta/chave do J4; chave cifrada via Android Keystore e ID de host fixado após pareamento.
- Dashboard mostra somente dados autenticados do host; sem conexão não usa métricas locais.
- Room v2 migra sem apagar dados v1 e distingue snapshots e verificações por `sourceDeviceId`. Histórico de 24 h usa o host vinculado.
- Personalização salva visibilidade e ordem de cartões/seções, atualiza na hora e permite restaurar padrão. O indicador de conexão permanece fixo.
- 25 SVG convertidos em vetores; navegação e cartões de métricas usam os ícones fornecidos.
- Package `com.luiggi.cloud`, minSdk 28, ABIs ARMv7/ARM64/x86_64, versionCode 3/versionName 1.2.0.

## Validação

- JDK 17: `gradlew.bat testDebugUnitTest assembleDebug assembleDebugAndroidTest` — BUILD SUCCESSFUL.
- Testes Kotlin unitários passaram e AndroidTest compilou; instrumentados não foram executados porque ADB não tem dispositivo online.
- Agente: `python -m unittest -v` — 6 testes passaram (HMAC, anti-replay, API, identidade, chave privada e dados indisponíveis).
- Não foi alegado teste físico no Galaxy J4 Plus ou POCO M5s.

## Limitações restantes

- O serviço em primeiro plano consulta o host na cadência escolhida e WorkManager é recuperação periódica; alertas do J4 ainda não são avaliados.
- Telas secundárias ainda usam alguns Material Icons.
- HMAC protege autenticidade e integridade, não cifra HTTP; restringir a LAN confiável ou túnel cifrado privado.
- Teste físico e validação de sensores/Termux:API continuam necessários.
