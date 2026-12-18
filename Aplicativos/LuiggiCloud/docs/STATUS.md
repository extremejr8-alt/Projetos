# Status

## Primeira versão funcional

- Projeto Android Kotlin DSL com módulo `app` criado.
- Compose e Material 3 configurados com tema escuro.
- `minSdk` 28 e ABIs `armeabi-v7a` (J4) e `x86_64` (emulador do PC).
- Dashboard e navegação para serviços, histórico, alertas e ajustes implementados.
- Coleta local Android, persistência Room, configuração de verificações localhost, alertas, serviço em primeiro plano, WorkManager e receiver de boot implementados.
- Sem Tailscale, acesso root, agente remoto ou serviço externo.

## Validação

- Ambiente: Windows, Gradle wrapper 8.9, JDK 17, Android SDK 35.
- `gradlew.bat clean testDebugUnitTest assembleDebug`: **BUILD SUCCESSFUL**.
- 2 testes unitários passaram; cobrem percentuais derivados e ausência de métricas.
- `aapt dump badging`: pacote `com.luiggi.cloud`, min SDK 28, target SDK 35; ABIs `armeabi-v7a` e `x86_64`.
- `apksigner verify`: assinatura de debug válida (esquema v2).
- APK de debug: 26.200.866 bytes; SHA-256 `187ADE73396790B89233969E064174857204F64646785E0F55C7AB936E346CD6`.
- Cópia pronta para instalação manual: `outputs/LuiggiCloud-v1.0-debug.apk` (fora do repositório versionado).
- O APK foi gerado localmente em `app/build/outputs/apk/debug/app-debug.apk`; artefatos de build são ignorados pelo Git.
- O primeiro build usou por engano o JBR 25 do Android Studio e falhou; com JDK 17 explícito, as tarefas solicitadas passaram.
- Um AVD Pixel 9 Pro / Android 15 (API 35) com Google Play foi criado para testes gerais de APK.
- O emulador não iniciou: a aceleração por hardware do Android Emulator não está instalada/ativada. A sessão Windows atual não tem privilégios administrativos; ativar WHPX ou instalar o driver AEHD exige elevação e pode exigir reinicialização.
- Ainda não foi instalado nem executado em dispositivo físico ou emulador inicializado; o J4 não está conectado ao ADB.
