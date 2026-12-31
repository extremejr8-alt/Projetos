# CONTEXTO — RAM Guardian

## Estado final
Fase 1.4 concluída. Escopo planejado termina nesta fase; não criar Fase 1.5.

## Ambiente
Redmi Note 11 `2201117TG` / `spes`, Android 13, `aarch64`, usuário `u0_a302`. Repositório `/data/data/com.termux/files/home/Projetos-GitHub`, projeto `Aplicativos/ram-guardian`, branch `feature/ram-guardian-phase1.3`.

## Implementação
`process_management.py`: inventário `/proc`, identidade `(pid,starttime_jiffies)`, dados ausentes, dependências pai/filho, classificação, políticas, executor SIGTERM, dry-run, auditoria JSONL e relatórios JSON/texto. `main.py`: `inventory`, `policy`, `terminate`. Configurações editáveis: `config/protected_processes.yaml`, `config/managed_processes.yaml`.

## Integração
Componentes históricos preservados. `AnalysisService` e `RecommendationEngine` continuam somente leitura/informativos; executor não foi acoplado a eles para evitar efeitos colaterais e dependência circular. Monitor existente usa timeout sem threads órfãs.

## Segurança
Dry-run padrão; somente SIGTERM; sem SIGKILL. UNKNOWN, PROTECTED, SYSTEM_CRITICAL, RAM_GUARDIAN, identidade ausente/divergente e dependência incerta bloqueados. Autorização exige identidade exata e ação explícita.

## Validação
`PYTHONPATH=src pytest -q`: 179 passed. `python -m compileall -q src tests`: passou. `git diff --check`: passou. CLI inventory/policy/terminate dry-run executada. Testes específicos: `tests/test_process_management.py`, 5 passed. O teste prático SIGTERM enviou o sinal, mas `sleep` não terminou no timeout no Android; comportamento foi registrado como limitação e não foi usado como aprovação de encerramento prático.

## Comandos
`PYTHONPATH=src python -m ram_guardian.main inventory --json`
`PYTHONPATH=src python -m ram_guardian.main policy --pid PID`
`PYTHONPATH=src python -m ram_guardian.main terminate PID`
`PYTHONPATH=src python -m ram_guardian.main terminate PID --execute`

## Limitações reais
Android/SELinux/hidepid pode ocultar `/proc`; ausência de evidência bloqueia ação. Relação pai-filho não prova dependência funcional. SIGTERM pode não produzir encerramento observável em processos Android; executor registra falha/resultado, sem SIGKILL automático.
