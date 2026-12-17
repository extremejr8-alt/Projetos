# Pendências

## Fase 1.5.1 — Workflow Loader e Validator (concluída)

- Loader, Models, Validator, Exceptions implementados e testados (39 testes).
- Suite completa: 82 testes passam; `pip check` limpo; `git diff --check` limpo.
- `execution.enabled: false` mantido.

## Fase 1.5.2 — Próximos passos

- Integrar Loader/Validator com API de workflows (endpoints de criação/atualização devem validar definition_yaml).
- Adicionar endpoint de validação standalone (`POST /api/v1/workflows/validate`).
- Persistir workflows validados no banco (já feito via `create_workflow` que usa `yaml.safe_load`).
- Definir schema JSON/OpenAPI para workflow definition.
- Testes de integração Loader+Validator+API.
- Validação no J4 ARMv7.

## Fase 1.4 — aprovada

- Carga sustentada + matriz J4 comprovadas.
- Matriz filtros/paginação host+J4 concluída (43 testes). Events não oferecem paginação no contrato atual.
- Backoff API validado na suíte. Aviso upstream Starlette/TestClient permanece; revisar quando dependências estabilizarem.
- Supervisão/boot e operação persistente no Android não validadas; não configurar autostart nesta fase.
- Sem executor/worker de workflows; `execution.enabled` deve permanecer false.
- API de persistência ainda sem autenticação; manter somente em loopback/rede privada até implementar autorização.
- `backup_enabled` é configuração reservada; backup automático antes de migration não implementado.
- Validação multi-processo e persistência real no ARMv7: Smoke no J4 bloqueado por toolchain (Termux Python falha para `pydantic-core`; Debian proot assertion nativa).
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
