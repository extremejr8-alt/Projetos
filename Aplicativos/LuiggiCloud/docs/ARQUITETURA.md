# Arquitetura atual

## Limites desta etapa

O app usa uma Activity Compose com cinco destinos, tema escuro Material 3, repositório local, banco Room e componentes Android para coleta, verificações e notificações.

## Pacotes

- `monitoring`: futuras interfaces para fontes de métricas expostas pelo Android.
- `services`: futuros componentes Android em segundo plano, somente quando requisitos e políticas do sistema forem definidos.
- `data`: modelos, persistência e repositórios locais.
- `data/database`: tabelas Room para amostras, verificações de serviço e alertas. O schema fica na versão 1 para preservar o banco atual na atualização 1.1.
- `services/ServiceProbe`: verificações HTTP de n8n e TCP de SSH para hosts configurados; chamadas rodam em dispatcher IO.
- `services/MonitoringService` e `MonitoringWorker`: coleta opt-in contínua e recuperação periódica.
- `ui/dashboard`, `ui/services`, `ui/history`, `ui/alerts`: telas e estado de apresentação por recurso.
- `ui/theme`: cores e configuração Material 3.

## Restrições

Android 9/API 28 é a versão mínima. O APK inclui `armeabi-v7a`, `arm64-v8a` (POCO M5s e outros aparelhos atuais) e `x86_64` para emuladores. Métricas protegidas são representadas como indisponíveis. `/proc/stat` é tentado para CPU total, mas Android/SELinux pode impedir leitura; não há fallback estimado.

HTTP está habilitado para permitir health checks em servidores da rede local sem TLS; o verificador não envia credenciais. HTTPS pode ser escolhido na configuração de n8n. Hosts/portas remotos precisam estar acessíveis pela rede ativa do telefone.

O estado do pacote Termux não confirma processos. A integração “Termux Agent” ainda exige implementar e configurar um protocolo local autenticado antes de reportar saúde do serviço.
