# Status v1.2

## Implementado nesta rodada

- Agente Termux em Python sem root, API GET `/api/v1/health`, `/metrics`, `/services` e `/system`.
- Identificador persistente do host, valores não acessíveis como `null`, verificações HTTP/TCP de serviços.
- Assinatura HMAC-SHA256 com janela temporal, nonce anti-replay e integridade HMAC da resposta.
- Cliente Android permite configurar host/porta/chave, armazena chave cifrada com Android Keystore e fixa a identidade no primeiro pareamento.
- Dashboard usa dados obtidos do host e apresenta o estado de conexão; host ausente não preenche valores com leituras locais.
- 25 SVGs do pacote foram convertidos em vetores XML.
- App versionCode 3/versionName 1.2.0, pacote e ABIs mantidos.

## Validação

- JDK 17: `gradlew.bat testDebugUnitTest assembleDebug assembleDebugAndroidTest` — BUILD SUCCESSFUL.
- Testes Kotlin unitários passaram; AndroidTest compilou, não executado por falta de dispositivo/AVD online.
- Agente: `python -m unittest -v` — 6 testes passaram, cobrindo autenticação/replay, chave, resposta assinada, identidade, API somente leitura e dados indisponíveis.
- Testes locais do computador não validam o funcionamento real no Galaxy J4 Plus nem no POCO M5s.

## Pendências que impedem declarar todos os critérios v1.2 concluídos

- Preferências da tela inicial (visibilidade, reordenação, seções, aplicação imediata e restauração).
- Persistência em Room e gráfico histórico específicos do dispositivo host; nesta implementação o retorno remoto permanece em memória durante a sessão.
- Polling remoto contínuo em segundo plano, com atualização WorkManager/serviço e alertas baseados no J4.
- Aplicação dos vetores convertidos em todas as telas (a interface ainda contém ícones Material existentes).
- Execução Android instrumentada e comunicação física J4 ↔ POCO.

A build APK foi gerada localmente; a distribuição final aguarda decisão sobre as pendências listadas se o critério integral for exigido.
