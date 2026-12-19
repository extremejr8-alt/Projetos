# Arquitetura atual v1.2

- `agent-j4/luiggi_cloud_agent.py`: API Python stdlib para Termux, identificação persistente, coleta best-effort e GET autenticados.
- `services/J4AgentClient`: HTTP client Kotlin; assina chamada e valida HMAC da resposta antes de parsear JSON.
- `data/CloudPreferences`: host/porta, identidade fixada e chave cifrada com Android Keystore.
- `data/database`: banco Room e histórico preexistente da v1.1, ainda sem isolamento/persistência do J4.
- `monitoring/AndroidMetricsCollector`: coleta local disponível para diagnóstico legado; nunca usada como fallback do dashboard do host.
- `ui`: destinos existentes; apresentação visual ainda precisa usar estado de conexão em todos os estados e não inclui ainda o editor de layout personalizado.

API HTTP não cifra o conteúdo. HMAC fornece autenticidade e integridade, mas não confidencialidade. Restrinja a LAN ou use camada de transporte cifrada particular. O agente não requer root, Tailscale ou privilégios de controle.
