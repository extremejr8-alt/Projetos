# Luiggi Cloud

Aplicativo Android nativo para acompanhar o Samsung Galaxy J4 Plus. Esta entrega prepara a estrutura do app e uma tela inicial mínima; **não coleta nem exibe métricas ainda**.

## Tecnologias e compatibilidade

- Kotlin, Gradle Kotlin DSL, Jetpack Compose e Material 3
- Tema escuro personalizado, minimalista
- Android 9 (API 28) como versão mínima; compile/target SDK 35
- ABI `armeabi-v7a` para o Galaxy J4 Plus e `x86_64` para o emulador local
- Nenhuma permissão de rede, dependência do Tailscale ou requisito de root

## Arquitetura

O módulo `app` organiza a apresentação e os pontos de extensão por responsabilidade:

```text
com.luiggi.cloud/
├── data/                 # modelos e persistência local, planejados
├── monitoring/           # coletores Android, planejados
├── services/             # serviços em segundo plano, planejados
└── ui/
    ├── alerts/           # alertas
    ├── dashboard/        # tela inicial
    ├── history/           # histórico
    ├── services/          # estado dos serviços
    └── theme/             # paleta e tema Material 3
```

Detalhes e decisões estão em [`docs/`](docs/).

## Desenvolvimento

Use Java 17 e Android SDK com a plataforma 35 instalada:

```powershell
.\gradlew.bat testDebugUnitTest
.\gradlew.bat assembleDebug
```

O APK de debug é gerado em `app/build/outputs/apk/debug/app-debug.apk`.

## Etapas planejadas

1. Base Android, tema e shell Compose inicial.
2. Leitura de métricas suportadas pelas APIs do Android, sem root.
3. Persistência local, histórico e alertas com dados coletados.
4. Avaliação de integração opcional com serviços locais do Termux.
5. Avaliação de acesso remoto independente, com requisitos de segurança definidos.

Cada etapa deve respeitar limites do Android 9 e apresentar indisponibilidade de sensores como tal, sem inventar valores.
