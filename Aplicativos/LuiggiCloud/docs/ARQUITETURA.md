# Arquitetura v1.2

- `agent-j4/luiggi_cloud_agent.py`: API Python stdlib para Termux; identidade persistente, coleta best-effort e GET autenticados.
- `services/J4AgentClient`: cliente HTTP Kotlin; assina chamadas e valida HMAC da resposta.
- `data/CloudPreferences`: host/porta/identidade, chave cifrada pelo Android Keystore e layout personalizável.
- `data/database`: Room v2, migração 1→2 sem apagar dados, snapshots e verificações filtrados por `sourceDeviceId`; host remoto fica separado do legado `client`.
- `MonitoringService` consulta o J4 na cadência selecionada; WorkManager consulta como recuperação periódica. O coletor local legado continua separado.
- `ui`: dashboard com estado remoto fixo, cartões/seções configuráveis e histórico do host vinculado.

Alertas baseados nos dados do J4 ainda não são avaliados. HTTP não cifra o conteúdo: restrinja a LAN confiável ou túnel cifrado privado.
