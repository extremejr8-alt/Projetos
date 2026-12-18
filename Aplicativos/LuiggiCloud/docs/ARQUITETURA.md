# Arquitetura inicial

## Limites desta etapa

O app contém uma Activity Compose, uma tela inicial sem métricas e um tema escuro Material 3. Ainda não há coleta, persistência, agendamento, serviços em primeiro plano, conectividade nem notificações.

## Pacotes

- `monitoring`: futuras interfaces para fontes de métricas expostas pelo Android.
- `services`: futuros componentes Android em segundo plano, somente quando requisitos e políticas do sistema forem definidos.
- `data`: modelos, persistência e repositórios locais.
- `ui/dashboard`, `ui/services`, `ui/history`, `ui/alerts`: telas e estado de apresentação por recurso.
- `ui/theme`: cores e configuração Material 3.

## Restrições

Android 9/API 28 é a versão mínima. O APK inclui `armeabi-v7a` para o Galaxy J4 Plus e `x86_64` para execução no emulador local. O app não solicita permissões de rede nesta etapa. Dados indisponíveis por restrições do Android devem ser tratados como indisponíveis, nunca estimados como se fossem reais.
