# Pendências

- Definir se o proprietário usará o próprio APK no J4, um navegador remoto ou também um cliente Android em outro aparelho.
- Definir modelo de ameaça, autenticação e transporte antes de qualquer acesso remoto.
- Confirmar no Galaxy J4 Plus quais sensores e métricas o Android 9 expõe ao aplicativo sem root, em especial se o kernel permite ler `/proc/stat` para uso total de CPU.
- Validar que host/porta configurados para n8n e SSH correspondem à rede do dispositivo; `localhost` representa o próprio celular.
- Implementar agente Termux opcional com protocolo local autenticado antes de detectar processos ou versão do serviço.
- Avaliar limites de execução em segundo plano, notificações e otimização de bateria no aparelho.
- Executar suíte instrumentada de navegação, Room e WorkManager em dispositivo inicializado.
