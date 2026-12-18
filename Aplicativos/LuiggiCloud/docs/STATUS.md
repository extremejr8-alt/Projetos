# Status

## Estrutura inicial

- Projeto Android Kotlin DSL com módulo `app` criado.
- Compose e Material 3 configurados com tema escuro.
- `minSdk` 28 e ABI `armeabi-v7a`.
- Dashboard inicial contém somente identidade e texto de preparação; nenhuma métrica é apresentada.
- Nenhum serviço, permissão de rede, Tailscale ou acesso root configurado.

## Validação

- Ambiente: Windows, Gradle wrapper 8.9, JDK 17, Android SDK 35.
- `gradlew.bat testDebugUnitTest`: tarefa concluída; `NO-SOURCE`, pois ainda não há testes unitários.
- `gradlew.bat assembleDebug`: **BUILD SUCCESSFUL**.
- APK confirmado por `aapt dump badging`: pacote `com.luiggi.cloud`, min SDK 28, target SDK 35 e ABI `armeabi-v7a`.
- SHA-256 do APK de debug: `84B3D130D39D0D0338011755BA771434C7B6E04058B70E82AE8BB99E47E7B6B2`.
- O APK foi gerado localmente em `app/build/outputs/apk/debug/app-debug.apk`; artefatos de build são ignorados pelo Git.
- O primeiro build usou por engano o JBR 25 do Android Studio e falhou; com JDK 17 explícito, as tarefas solicitadas passaram.
- Ainda não foi instalado nem executado em um Galaxy J4 Plus físico.
