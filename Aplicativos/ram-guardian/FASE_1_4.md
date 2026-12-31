# Fase 1.4 — correção e implantação observacional

Modelo B. Inventário e recomendações são automáticos; gerenciamento exige autorização explícita. Executor exige inventário completo, reclassificação fresca, identidade PID/starttime/ação exata e pidfd para execução real. Sem pidfd, execução real falha fechada. Dry-run é padrão; apenas SIGTERM; UNKNOWN, críticos, próprio processo e dependências incertas bloqueados.

CLI: `inventory --json`, `policy --pid PID`, `terminate PID [--execute]`. Termux:Boot é opt-in via `scripts/install-termux-boot.sh`; remoção via `scripts/remove-termux-boot.sh`. O monitor existente permanece o agente foreground; não há daemon paralelo nem gerenciamento automático.

Limitações: Android hidepid/SELinux pode produzir inventário parcial; isso bloqueia execução. SIGTERM enviado não equivale a encerramento confirmado. Validação operacional deve permanecer observacional.
