# Fase 1.4 — Gerenciamento Semiautônomo Modelo B

Inventário observacional, políticas explícitas, dry-run padrão e SIGTERM apenas. Identidade exige `(pid, starttime_jiffies)`. Processos desconhecidos, protegidos, críticos, próprios ou com dependências incertas são bloqueados. Relatórios preservam histórico em `config/reports/`; auditoria em `audit.jsonl`. Limitações Android/SELinux são registradas.
