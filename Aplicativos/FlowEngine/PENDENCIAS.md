# Pendências

- O Git local ainda não tem commit inicial; todos os arquivos do projeto permanecem untracked para revisão.
- Definir política de atualização das versões fixadas antes de atualizar dependências.
- `fastapi.testclient.TestClient` emite aviso upstream de depreciação para HTTPX; testes passam. Rever estratégia quando a dependência recomendar migração estável.
- Servidor persistente `manage.py start` não foi deixado rodando; validar manualmente no dispositivo/porta de destino.
- `status` agora consulta a API externa; testar bind/rede no dispositivo e comportamento se API estiver indisponível.
- Supervisão de boot continua externa por SO (Termux:runit/Termux:Boot, systemd, Windows Service Control Manager); não há serviço de boot incluído.
- J4 Plus não disponível nesta execução; arquitetura/consumo/permissões Termux/Debian e autostart precisam de validação no aparelho.
- Shutdown gracioso e status foram exercitados em subprocessos locais; repetir no J4 antes de deployment real.
- Métricas locais não representam hardware J4; carga, idle e restart devem ser repetidos no telefone.
- SQLite WAL passou neste filesystem Linux local; Android shared storage não recomendado, usar `$HOME` privado e validar locks após reinício no telefone.
- Termux/Debian, `runit` e `systemd` podem não estar instalados; selecionar supervisor conforme ambiente real.
- Atualização segura requer backup, parar serviço e impedir duas instâncias; procedimento documentado no README.
