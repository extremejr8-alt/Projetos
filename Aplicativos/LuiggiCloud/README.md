# Luiggi Cloud

Aplicativo Android nativo para acompanhar métricas locais do dispositivo e verificar serviços locais configuráveis. A versão inicial salva amostras e alertas no próprio dispositivo.

## Tecnologias e compatibilidade

- Kotlin, Gradle Kotlin DSL, Jetpack Compose e Material 3
- Tema escuro personalizado, minimalista
- Android 9 (API 28) como versão mínima; compile/target SDK 35
- ABIs `armeabi-v7a` (aparelhos antigos), `arm64-v8a` (inclui o POCO M5s) e `x86_64` (emuladores)
- Verificações opcionais de hosts e portas configuráveis; não depende do Tailscale nem exige root

## Recursos

- Dashboard com leituras reais de memória, armazenamento, CPU quando acessível, bateria, conectividade e tempo ligado. Métricas bloqueadas pelo Android ou fabricante aparecem como “Indisponível”.
- Histórico local em Room com gráficos das últimas 24 horas e retenção configurável.
- Verificação configurável de n8n em `http(s)://<host>:<porta>/<caminho>` (padrão `/healthz`) e de porta TCP SSH. `localhost` se refere ao celular onde o app roda. A verificação TCP não valida autenticação SSH.
- Estado de instalação do Termux, sem alegar que processos internos estejam ativos. Um agente complementar ainda não está implementado.
- Alertas locais configuráveis para memória, armazenamento e bateria; notificações quando permitidas pelo usuário.
- Coleta contínua opcional por serviço em primeiro plano, com tarefa periódica de recuperação e tentativa de retomada após reinício.

Inicie o monitoramento dentro do app para habilitar a coleta em segundo plano. Android pode atrasar tarefas e limitar serviços conforme bateria, fabricante e versão. O agendamento periódico do WorkManager tem intervalo mínimo de 15 minutos; a cadência escolhida é usada pelo serviço contínuo enquanto o sistema o mantém ativo.

## Arquitetura

O módulo `app` organiza a apresentação e os pontos de extensão por responsabilidade:

```text
com.luiggi.cloud/
├── data/                 # preferências, repositório e banco Room
├── monitoring/           # coleta local, métricas e regras de alerta
├── services/             # verificações, notificações e coleta em segundo plano
└── ui/
    ├── alerts/           # alertas
    ├── dashboard/        # tela inicial
    ├── history/           # histórico
    ├── services/          # estado dos serviços
    └── theme/             # paleta e tema Material 3
```

Detalhes, decisões e validações estão em [`docs/`](docs/).

## Desenvolvimento

Use Java 17 e Android SDK com a plataforma 35 instalada:

```powershell
.\gradlew.bat testDebugUnitTest
.\gradlew.bat assembleDebug
```

O APK de debug é gerado em `app/build/outputs/apk/debug/app-debug.apk`.

## Etapas planejadas

1. Validar métricas e ciclo de vida em Galaxy J4 Plus físico.
2. Melhorar os gráficos e exportação local de histórico a partir de uso real.
3. Avaliar integração opcional e segura com Termux, se o sistema expuser uma interface apropriada.
4. Definir autenticação e transporte antes de qualquer função de acesso remoto.

Cada etapa deve respeitar limites do Android 9 e apresentar indisponibilidade de sensores como tal, sem inventar valores.
