# Status

## v1.1

- Interface redesenhada em dark navy/verde com cabeçalho, resumo de estado, cartões de métricas, serviços e gráfico selecionável de 24h.
- Serviços, histórico, alertas e ajustes refinados e navegáveis; ícones usam o conjunto Material já incluído pelo Material 3 para manter o APK compacto.
- n8n permite host, porta, caminho e HTTPS configuráveis; SSH permite host e porta. Estados distinguem online, offline, resposta inesperada, erro de conexão e não configurado.
- CPU continua usando leitura real de `/proc/stat`; se o sandbox/SELinux bloquear, a interface informa indisponibilidade.
- Temperatura exibida é a temperatura real da bateria. Temperatura da CPU não é inferida quando sensores do fabricante não estão acessíveis.
- Room permanece na versão de esquema 1 e mantém o mesmo nome de banco; a atualização não executa migração destrutiva.
- O estado instalado de Termux não representa saúde do agente. O agente ainda não foi implementado e é apresentado como não configurado.

## Validação

- Aparelho-alvo principal atualizado para POCO M5s (Helio G95, MIUI baseada em Android 12); compatibilidade ampliada sem retirar J4, API 28+ e emuladores.
- Ambiente: Windows, Gradle wrapper 8.9, JDK 17, Android SDK 35.
- `gradlew.bat clean testDebugUnitTest assembleDebug assembleDebugAndroidTest`: **BUILD SUCCESSFUL**.
- 4 testes unitários passaram: cálculos de métricas disponíveis/indisponíveis e classificação de HTTP/conexões.
- Testes instrumentados de navegação (cinco destinos), persistência Room após reabrir o banco e agendamento WorkManager compilaram no APK AndroidTest; não foram executados porque o AVD permaneceu `offline` no ADB.
- `aapt dump badging`: pacote `com.luiggi.cloud`, versionCode 2, versionName 1.1, min SDK 28, target SDK 35 e ABIs `armeabi-v7a`, `arm64-v8a` e `x86_64`.
- Permissões verificadas no manifesto: Internet, estado de rede/Wi-Fi, serviço em primeiro plano, notificações e boot; sem root, localização ou Tailscale.
- `apksigner verify`: assinatura debug válida com esquema v2.
- APK: `app/build/outputs/apk/debug/LuiggiCloud-v1.1-debug.apk`; 26.381.194 bytes; SHA-256 `EEBB88062C6B2F6EF64E4EDB92EFB31E26D194C0F0253A95E04852B85E6F16DF`.
- Cópia para download direto em `outputs/LuiggiCloud-v1.1-debug.apk`, fora do Git.
- Tentativa de inicialização do AVD Pixel 9 Pro / Android 15 com `ANDROID_I_WANT_MY_TCG=yes` e `-accel off` não o trouxe online; sem execução Android real nesta rodada.
- Sem dispositivo físico conectado ao ADB; instalação e execução no Galaxy J4 Plus permanecem pendentes.
