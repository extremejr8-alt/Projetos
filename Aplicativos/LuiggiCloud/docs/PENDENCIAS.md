# Pendências

- Direcionar o ciclo em segundo plano ao agente J4 e calcular stale por consulta periódica; o coletor legado atual monitora apenas o cliente.
- Avaliar alertas baseados em snapshots e serviços do J4 (as telas de alertas ainda não consomem eventos remotos).
- Aplicar os vetores do pacote nos componentes secundários e telas de serviços/alertas/ajustes.
- Validar pareamento, autenticação e coleta no J4 Android 9/ARMv7 e no POCO M5s; executar AndroidTest em dispositivo online.
- Confirmar no aparelho físico que a segunda amostra de `/proc/stat` fornece CPU no primeiro refresh após reiniciar o agente.
- Medir a rolagem no POCO com o APK atualizado; a otimização foi validada por compilação, mas não por perfil de frame no aparelho.
- Considerar TLS ou manter acesso restrito a LAN/túnel privado; HMAC não cifra tráfego HTTP.
