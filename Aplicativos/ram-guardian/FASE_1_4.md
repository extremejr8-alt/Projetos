# Fase 1.4 — correção e implantação observacional

Modelo B. Inventário e recomendações são automáticos; gerenciamento exige autorização explícita. Executor exige inventário completo, reclassificação fresca, identidade PID/starttime/ação exata e pidfd para execução real. Sem pidfd, execução real falha fechada. Dry-run é padrão; apenas SIGTERM; UNKNOWN, críticos, próprio processo e dependências incertas bloqueados.

CLI: `inventory --json`, `policy --pid PID`, `terminate PID [--execute]`. Termux:Boot é opt-in via `scripts/install-termux-boot.sh`; remoção via `scripts/remove-termux-boot.sh`. O monitor existente permanece o agente foreground; não há daemon paralelo nem gerenciamento automático.

Limitações: Android hidepid/SELinux pode produzir inventário parcial; isso bloqueia execução. SIGTERM enviado não equivale a encerramento confirmado. Validação operacional deve permanecer observacional.


## Confiabilidade do monitor — implementação publicada, validação pendente
O monitor adquire lock advisory interprocesso fcntl.flock em <caminho-do-banco>.monitor.lock antes de iniciar o loop. Uma segunda instância deve falhar sem executar ciclos. O lock não depende de PID e o kernel o libera quando o processo termina; o arquivo de lock pode permanecer no disco sem representar lock ativo. A plataforma precisa oferecer fcntl; caso contrário, a inicialização falha de forma segura.

As entradas hours de analyze/history/top e das consultas públicas do Storage devem ser finitas e > 0; limites devem ser inteiros > 0. pytest.ini é a única configuração oficial do pytest.

Essas alterações ainda exigem execução no Redmi Note 11. Soak test, concorrência SQLite, reinicialização e inicialização automática permanecem pendentes. Não habilitar Termux:Boot nem gerenciamento ativo.
