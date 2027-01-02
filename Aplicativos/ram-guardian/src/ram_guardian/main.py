"""
Ponto de entrada CLI do RAM Guardian.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

from .analysis_presenter import render_json, render_terminal
from .analysis_service import AnalysisService
from .config import ConfigError, get_config, reset_config
from .cpu import CPUCollector
from .logging_config import LoggedOperation, get_logger, setup_logging
from .memory import MemoryCollector
from .monitor import Monitor
from .process_management import (
    AuditLog,
    DependencyAnalyzer,
    PolicyEngine,
    ProcessExecutor,
    ProcessInventory,
    ReportWriter,
    load_policy,
)
from .read_repository import ReadRepositoryError
from .storage import Storage


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ram-guardian",
        description="RAM Guardian - Monitor de recursos para Android/Termux",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  ram-guardian collect          # Coleta única
  ram-guardian monitor          # Monitoramento periódico
  ram-guardian history --hours 24  # Histórico de 24h
  ram-guardian top --hours 1      # Top processos última hora
        """,
    )
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        help="Caminho para guardian.yaml",
        default=None,
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Log nível DEBUG no console",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="RAM Guardian 1.4.1 (Phase 1.4)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # collect
    collect_parser = subparsers.add_parser("collect", help="Coleta única de métricas")
    collect_parser.add_argument(
        "--no-store",
        action="store_true",
        help="Não persistir no SQLite",
    )
    collect_parser.add_argument(
        "--json",
        action="store_true",
        help="Saída em JSON",
    )

    # monitor
    monitor_parser = subparsers.add_parser("monitor", help="Monitoramento periódico")
    monitor_parser.add_argument(
        "--interval",
        type=int,
        help="Sobrescreve intervalo (segundos)",
    )

    # history
    history_parser = subparsers.add_parser("history", help="Mostra histórico")
    history_parser.add_argument(
        "--hours",
        type=float,
        default=24,
        help="Horas de histórico (padrão: 24)",
    )
    history_parser.add_argument(
        "--limit",
        type=int,
        default=50,
        help="Limite de registros (padrão: 50)",
    )
    history_parser.add_argument(
        "--type",
        choices=["memory", "cpu", "all"],
        default="all",
        help="Tipo de métrica (padrão: all)",
    )

    # analyze
    analyze_parser = subparsers.add_parser(
        "analyze", help="Analisa histórico de memória e processos"
    )
    analyze_parser.add_argument(
        "--hours",
        type=float,
        default=24,
        help="Horas de histórico (padrão: 24)",
    )
    analyze_parser.add_argument(
        "--limit",
        type=int,
        default=1000,
        help="Máximo de amostras por consulta (padrão: 1000)",
    )
    analyze_parser.add_argument(
        "--json",
        action="store_true",
        help="Saída JSON estruturada",
    )

    # top
    top_parser = subparsers.add_parser("top", help="Top processos por CPU")
    top_parser.add_argument(
        "--hours",
        type=float,
        default=1,
        help="Janela de tempo em horas (padrão: 1)",
    )
    top_parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Número de processos (padrão: 20)",
    )

    # cleanup
    cleanup_parser = subparsers.add_parser("cleanup", help="Remove registros antigos")
    cleanup_parser.add_argument(
        "--days",
        type=int,
        help="Sobrescreve max_age_days",
    )
    cleanup_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Apenas mostra o que seria removido",
    )

    # vacuum
    subparsers.add_parser("vacuum", help="Executa VACUUM no banco")

    # integrity
    subparsers.add_parser("integrity", help="Verifica integridade do banco")
    inv = subparsers.add_parser("inventory", help="Inventário de processos")
    inv.add_argument("--json", action="store_true")
    p = subparsers.add_parser("policy", help="Consulta política")
    p.add_argument("--pid", type=int)
    t = subparsers.add_parser("terminate", help="SIGTERM; dry-run padrão")
    t.add_argument("pid", type=int)
    t.add_argument("--execute", action="store_true")

    return parser


def cmd_collect(args) -> int:
    """Executa coleta única."""
    config = get_config(args.config)
    logger = get_logger("cli.collect")

    if args.verbose:
        setup_logging(config, "DEBUG")

    memory_collector = MemoryCollector(config)
    cpu_collector = CPUCollector(config)

    try:
        with LoggedOperation(logger, "coleta_unica"):
            memory = memory_collector.collect()
            cpu_global, processes = cpu_collector.collect_all()
    except Exception as e:
        logger.error(f"Falha na coleta: {e}")
        return 1

    if not args.no_store:
        storage = Storage(config)
        storage.save_all(memory, cpu_global, processes)
        logger.info("Dados persistidos no SQLite")

    # Output
    if args.json:
        import json

        output = {
            "timestamp": memory.timestamp,
            "memory": {
                "total_kb": memory.total_kb,
                "free_kb": memory.free_kb,
                "available_kb": memory.available_kb,
                "buffers_kb": memory.buffers_kb,
                "cached_kb": memory.cached_kb,
                "swap_total_kb": memory.swap_total_kb,
                "swap_free_kb": memory.swap_free_kb,
                "ram_used_percent": memory.ram_used_percent,
                "swap_used_percent": memory.swap_used_percent,
            },
            "cpu_global": {
                "usage_percent": cpu_global.usage_percent,
                "num_cpus": cpu_global.num_cpus,
                "source": cpu_global.source,
                "error": cpu_global.error,
            },
            "processes": [
                {
                    "pid": p.pid,
                    "name": p.name,
                    "cpu_percent": p.cpu_percent,
                    "num_threads": p.num_threads,
                    "rss_kb": p.rss_bytes // 1024,
                }
                for p in processes
            ],
        }
        print(json.dumps(output, indent=2))
    else:
        # Human readable
        print(f"=== RAM Guardian - Coleta {time.ctime(memory.timestamp)} ===")
        print(
            f"RAM: {memory.ram_used_percent:.1f}% usado ({memory.available_kb:,} kB disponível de {memory.total_kb:,} kB)"
        )
        if memory.swap_used_percent is not None:
            print(
                f"Swap: {memory.swap_used_percent:.1f}% usado ({memory.swap_free_kb:,} kB livre de {memory.swap_total_kb:,} kB)"
            )
        else:
            print("Swap: não configurado")
        if cpu_global.usage_percent is None:
            reason = f" — {cpu_global.error}" if cpu_global.error else ""
            print(f"CPU Global: indisponível (fonte: {cpu_global.source}){reason}")
        else:
            print(
                f"CPU Global: {cpu_global.usage_percent:.1f}% ({cpu_global.num_cpus} CPUs; fonte: {cpu_global.source})"
            )
        if processes:
            print(f"\nTop {min(len(processes), 10)} processos por CPU:")
            print(f"{'PID':>6}  {'%CPU':>6}  {'Threads':>7}  {'RSS(kB)':>10}  Nome")
            for p in processes[:10]:
                rss_kb = p.rss_bytes // 1024
                cpu_str = (
                    f"{p.cpu_percent:.1f}" if p.cpu_percent is not None else "  N/A"
                )
                print(
                    f"{p.pid:>6}  {cpu_str:>6}  {p.num_threads:>7}  {rss_kb:>10,}  {p.name}"
                )

    return 0


def cmd_monitor(args) -> int:
    """Executa monitoramento periódico."""
    config = get_config(args.config)
    logger = get_logger("cli.monitor")

    if args.verbose:
        setup_logging(config, "DEBUG")

    # Override interval se fornecido
    if args.interval is not None:
        if args.interval <= 0:
            print("Erro: interval deve ser um inteiro maior que zero", file=sys.stderr)
            return 2
        config._validated["monitoring"]["interval_seconds"] = args.interval

    monitor = Monitor(config)

    try:
        stats = monitor.run()
        print("\nMonitor encerrado:")
        print(f"  Ciclos completados: {stats.cycles_completed}")
        print(f"  Ciclos falharam: {stats.cycles_failed}")
        print(f"  Tempo total: {time.time() - stats.start_time:.1f}s")
        return 0
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuário")
        return 130
    except Exception as e:
        logger.error(f"Erro fatal no monitor: {e}", exc_info=True)
        return 1


def cmd_analyze(args) -> int:
    """Executa análise histórica sem modificar o banco."""
    if not math.isfinite(args.hours) or args.hours <= 0:
        print(
            "Erro de análise: hours deve ser um número finito maior que zero",
            file=sys.stderr,
        )
        return 2
    end = time.time()
    start = end - (args.hours * 3600)
    result = AnalysisService(get_config(args.config)).analyze(start, end, args.limit)
    print(render_json(result) if args.json else render_terminal(result))
    return 0


def cmd_history(args) -> int:
    """Mostra histórico."""
    if not math.isfinite(args.hours) or args.hours <= 0:
        print("Erro: hours deve ser um número finito maior que zero", file=sys.stderr)
        return 2
    if args.limit <= 0:
        print("Erro: limit deve ser maior que zero", file=sys.stderr)
        return 2
    config = get_config(args.config)
    storage = Storage(config)

    since_hours = args.hours
    limit = args.limit

    if args.type in ("memory", "all"):
        print(f"=== Memória (últimas {since_hours}h, max {limit}) ===")
        rows = storage.get_memory_history(since_hours, limit)
        for r in rows:
            ts = time.ctime(r["timestamp"])
            print(
                f"  {ts} | RAM: {r['ram_used_percent']:.1f}% | Swap: {r['swap_used_percent']:.1f}% | Avail: {r['available_kb']:,}kB"
            )

    if args.type in ("cpu", "all"):
        print(f"\n=== CPU Global (últimas {since_hours}h, max {limit}) ===")
        rows = storage.get_cpu_global_history(since_hours, limit)
        for r in rows:
            ts = time.ctime(r["timestamp"])
            cpu = (
                f"{r['usage_percent']:.1f}%"
                if r["usage_percent"] is not None
                else "N/A"
            )
            print(f"  {ts} | CPU: {cpu} | CPUs: {r['num_cpus']}")

    return 0


def cmd_top(args) -> int:
    """Mostra top processos."""
    if not math.isfinite(args.hours) or args.hours <= 0:
        print("Erro: hours deve ser um número finito maior que zero", file=sys.stderr)
        return 2
    if args.limit <= 0:
        print("Erro: limit deve ser maior que zero", file=sys.stderr)
        return 2
    config = get_config(args.config)
    storage = Storage(config)

    rows = storage.get_top_processes(args.hours, args.limit)
    print(f"=== Top {len(rows)} processos (última {args.hours}h) ===")
    print(
        f"{'PID':>6}  {'Nome':<20}  {'Avg%':>6}  {'Max%':>6}  {'Amostras':>8}  {'Último'}"
    )
    for r in rows:
        last = time.ctime(r["last_seen"])
        print(
            f"{r['pid']:>6}  {r['name']:<20}  {r['avg_cpu']:>6.1f}  {r['max_cpu']:>6.1f}  {r['samples']:>8}  {last}"
        )

    return 0


def cmd_cleanup(args) -> int:
    """Remove registros antigos."""
    config = get_config(args.config)
    storage = Storage(config)

    days = args.days if args.days is not None else config.max_age_days
    if days <= 0:
        print("Retenção desabilitada (max_age_days <= 0)")
        return 0

    cutoff = time.time() - (days * 86400)
    print(f"Removendo registros anteriores a {time.ctime(cutoff)} ({days} dias)...")

    if args.dry_run:
        # Conta sem remover
        with storage._conn as cur:
            total = 0
            for table in ("memory_samples", "cpu_global_samples", "process_samples"):
                cur.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE timestamp < ?", (cutoff,)
                )
                total += cur.fetchone()[0]
        print(f"[DRY-RUN] Seriam removidos {total} registros")
        return 0

    removed = storage.cleanup_old(days)
    print(f"Removidos {removed} registros")
    return 0


def cmd_vacuum(args) -> int:
    """Executa VACUUM."""
    config = get_config(args.config)
    storage = Storage(config)

    print("Executando VACUUM...")
    storage.vacuum()
    print("Concluído")
    return 0


def cmd_integrity(args) -> int:
    """Verifica integridade."""
    config = get_config(args.config)
    storage = Storage(config)

    print("Verificando integridade do banco...")
    ok = storage.integrity_check()
    if ok:
        print("OK - banco íntegro")
        return 0
    else:
        print("FALHA - banco corrompido")
        return 1


def _pm(args):
    c = get_config(args.config)
    root = c._config_path.parent
    inv = ProcessInventory()
    rs = inv.scan()
    ds = DependencyAnalyzer().analyze(rs)
    protected = load_policy(
        root / "protected_processes.yaml", {}, policy_type="protected"
    )
    managed = load_policy(root / "managed_processes.yaml", {}, policy_type="managed")
    p = PolicyEngine(protected, managed)
    return c, root, inv, rs, ds, p


def cmd_inventory(args):
    c, root, inv, rs, ds, p = _pm(args)
    rs = [p.classify(r, ds) for r in rs]
    jp, tp = ReportWriter(root / "reports").write(rs, ds, os.uname().nodename)
    print(
        json.dumps({"json": str(jp), "text": str(tp), "processes": len(rs)}, indent=2)
    )
    return 0


def cmd_policy(args):
    c, root, inv, rs, ds, p = _pm(args)
    for r in rs:
        if args.pid is None or r.identity.pid == args.pid:
            print(json.dumps(p.decide(p.classify(r, ds)), sort_keys=True))
    return 0


def cmd_terminate(args):
    c, root, inv, rs, ds, p = _pm(args)
    r = next((x for x in rs if x.identity.pid == args.pid), None)
    if not r:
        return 1
    p.classify(r, ds)
    print(
        json.dumps(
            ProcessExecutor(
                p, AuditLog(root / "reports" / "audit.jsonl"), not args.execute
            ).terminate(r, inv, ds),
            indent=2,
        )
    )
    return 0


# Mapeamento de comandos
COMMANDS = {
    "collect": cmd_collect,
    "monitor": cmd_monitor,
    "history": cmd_history,
    "analyze": cmd_analyze,
    "top": cmd_top,
    "cleanup": cmd_cleanup,
    "vacuum": cmd_vacuum,
    "integrity": cmd_integrity,
    "inventory": cmd_inventory,
    "policy": cmd_policy,
    "terminate": cmd_terminate,
}


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada principal."""
    reset_config()
    parser = create_parser()
    args = parser.parse_args(argv)

    # Configura logging inicial (pode ser sobrescrito por verbose)
    try:
        config = get_config(args.config)
    except ConfigError as e:
        print(f"Erro de configuração: {e}", file=sys.stderr)
        return 2

    console_stream = "stderr" if args.command == "analyze" and args.json else "stdout"
    if args.verbose:
        setup_logging(config, "DEBUG", console_stream)
    else:
        setup_logging(config, console_stream=console_stream)

    # Executa comando
    cmd_func = COMMANDS.get(args.command)
    if not cmd_func:
        parser.print_help()
        return 2

    try:
        return cmd_func(args)
    except ConfigError as e:
        print(f"Erro de configuração: {e}", file=sys.stderr)
        return 2
    except ReadRepositoryError as e:
        print(f"Erro de histórico: {e}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"Erro de análise: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        logger = get_logger("cli")
        logger.error(f"Erro não tratado: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
