# Status

## Estrutura inicial

- Projeto Android Kotlin DSL com módulo `app` criado.
- Compose e Material 3 configurados com tema escuro.
- `minSdk` 28 e ABIs `armeabi-v7a` (J4) e `x86_64` (emulador do PC).
- Dashboard inicial contém somente identidade e texto de preparação; nenhuma métrica é apresentada.
- Nenhum serviço, permissão de rede, Tailscale ou acesso root configurado.

## Validação

- Ambiente: Windows, Gradle wrapper 8.9, JDK 17, Android SDK 35.
- `gradlew.bat testDebugUnitTest`: tarefa concluída; `NO-SOURCE`, pois ainda não há testes unitários.
- `gradlew.bat assembleDebug`: **BUILD SUCCESSFUL**.
- APK confirmado por `aapt dump badging`: pacote `com.luiggi.cloud`, min SDK 28, target SDK 35 e ABIs `armeabi-v7a` e `x86_64`.
- SHA-256 do APK de debug: `5047DE4724327D50BDBF1D9A6F7060629E3B4613B0A4AEE835D25FF285E9D07A`.
- O APK foi gerado localmente em `app/build/outputs/apk/debug/app-debug.apk`; artefatos de build são ignorados pelo Git.
- O primeiro build usou por engano o JBR 25 do Android Studio e falhou; com JDK 17 explícito, as tarefas solicitadas passaram.
- Um AVD Pixel 9 Pro / Android 15 (API 35) com Google Play foi criado para testes gerais de APK.
- O emulador não iniciou: a aceleração por hardware do Android Emulator não está instalada/ativada. A sessão Windows atual não tem privilégios administrativos; ativar WHPX ou instalar o driver AEHD exige elevação e pode exigir reinicialização.
- Ainda não foi instalado nem executado em dispositivo físico ou emulador inicializado.
