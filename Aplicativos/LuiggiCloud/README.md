# Luiggi Cloud v1.2

Cliente Android nativo para monitorar o Galaxy J4 Plus via agente Termux autenticado. O POCO M5s é o dispositivo de visualização. O dashboard mostra métricas somente após resposta autenticada do host; não usa amostras locais do POCO como substituição.

## Tecnologias

Kotlin, Jetpack Compose, Material 3, Gradle Kotlin DSL, Room, WorkManager, Android Keystore AES/GCM, Android mínimo API 28. ABIs: `armeabi-v7a`, `arm64-v8a` e `x86_64`. Package: `com.luiggi.cloud`.

## Agente e configuração

Consulte [instalação do agente e protocolo](docs/AGENTE_J4.md). O cliente aceita IP, porta e chave HMAC. Ajustes no app: informe o IP/porta do agente e a chave do J4. Host sem configuração, desconexão, falha de autenticação, timeout, dados antigos e identidade diferente são estados próprios.

O agente expõe somente GET e não requer root, Tailscale ou serviços externos. HTTP não cifra o corpo: use apenas rede privada confiável ou túnel cifrado privado, sem publicar a porta na Internet.

## Arquitetura

- `agent-j4/`: API Python de leitura para Termux.
- `app`: app Compose; `services/J4AgentClient` assina requisições e valida assinatura da resposta.
- `data`: preferências; chave local cifrada pelo Android Keystore; Room conserva dados existentes da versão 1.1.
- `monitoring`: coletores Android legados e regras; não são fonte do dashboard remoto.
- `ui`: dashboard e telas existentes.
- `docs`: protocolo, limitações, decisões e status de validação.

Os 25 SVG fornecidos foram convertidos em VectorDrawable em `app/src/main/res/drawable/*_icon.xml`. A substituição global dos ícones na interface ainda está pendente.

## Desenvolvimento e validação

Com JDK 17 e Android SDK 35:

```powershell
.\gradlew.bat testDebugUnitTest assembleDebug assembleDebugAndroidTest
python -m unittest -v
```

O APK de debug fica em `app/build/outputs/apk/debug/LuiggiCloud-v1.2-debug.apk`.

## Pendências da versão

A personalização com ocultar/reordenar e persistência, o histórico Room separado por host remoto, o polling em segundo plano direcionado ao J4 e a integração visual completa do pacote de ícones seguem pendentes. Comunicação física com J4/POCO e testes Android instrumentados precisam de dispositivos conectados; não são alegados como realizados.
