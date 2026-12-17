# Pendências

## Fase 1.5.2 — Integração Loader/Validator com API e Persistência (concluída no host aarch64)

- Endpoints REST: `POST/GET/PUT/DELETE /api/v1/workflows`, `POST /api/v1/workflows/validate`, `GET /api/v1/workflows/schema` implementados.
- Validação obrigatória em criação/atualização: sintática, estrutural e semântica antes de persistir.
- Repository `create_workflow`/`update_workflow` com `validate=True` (default); `validate_workflow_definition` standalone.
- `delete_workflow` com verificação de integridade (bloqueia se houver execuções).
- JSON Schema automático via `WorkflowDefinition.model_json_schema()`; OpenAPI via modelos Pydantic.
- Testes: 4 novos testes API (validate, schema, delete, delete com execuções) + 82 anteriores = 86 testes.
- Suite completa: 86 testes passam; `pip check` limpo; `git diff --check` limpo.
- `execution.enabled: false` mantido.
- **Validação host aarch64**: 86 passed, live server OK, memória OK, bind 127.0.0.1 OK

## Fase 1.5.2 — Validação J4 ARMv7 (PENDENTE - CRÍTICO)

- Executar suite completa (86 testes) no Samsung Galaxy J4 Plus
- Ambiente: Debian PRoot armv7l, Python 3.13.5, `PROOT_NO_SECCOMP=1 proot-distro login debian`
- Dependências: Pydantic 2.14.4 + pydantic-core 2.50.5 wheel ARMv7, PyYAML 6.0.5 puro ARMv7
- Testar todos os 7 endpoints via live server no J4
- Medir RSS, RAM disponível, swap no J4
- Confirmar `execution.enabled: false` e bind 127.0.0.1
- Não interromper n8n, WAHA, Headroom, 9router, Tailscale

## Fase 1.5.3 — Próximos passos (após validação J4)

- Runtime de execução de workflows (engine, scheduler, task runners).
- Worker/consumer para processar operações enfileiradas.
- Testes de integração completos: Loader → Validator → API → Repository → Runtime.
- Documentação de contratos de execução (inputs/outputs, step results, error handling).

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
