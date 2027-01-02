"""Conservative Phase 1.4 process inventory, policy and executor."""

from __future__ import annotations

import json
import os
import signal
import stat
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    starttime_jiffies: int


@dataclass
class ProcessRecord:
    identity: ProcessIdentity
    ppid: int | None = None
    name: str | None = None
    user: str | None = None
    state: str | None = None
    rss_bytes: int | None = None
    vsz_bytes: int | None = None
    runtime_jiffies: int | None = None
    executable: str | None = None
    accessible: bool = True
    unavailable: list[str] | None = None
    category: str = "UNKNOWN"
    evidence: list[str] | None = None

    def to_dict(self):
        d = asdict(self)
        d["identity"] = asdict(self.identity)
        return d


@dataclass(frozen=True)
class Dependency:
    source: ProcessIdentity
    target: ProcessIdentity
    relation: str
    certainty: str
    evidence: tuple[str, ...]


class ProcessInventory:
    def __init__(self, proc_base=Path("/proc"), page_size=None):
        self.proc_base = Path(proc_base)
        self.page_size = page_size or os.sysconf("SC_PAGESIZE")
        self.scan_status = "unknown"
        self.scan_errors = []
        self.scan_races = 0

    def _one(self, path):
        try:
            pid = int(path.name)
        except ValueError:
            return None
        try:
            raw = (path / "stat").read_text()
            end = raw.rfind(")")
            f = raw[end + 2 :].split()
            name = raw[raw.index("(") + 1 : end]
            ppid = int(f[1])
            state = f[0]
            runtime = int(f[11]) + int(f[12])
            start = int(f[19])
            vsz = int(f[20])
            rss = int(f[21])
        except (OSError, ValueError, IndexError) as exc:
            return ProcessRecord(
                ProcessIdentity(pid, -1),
                accessible=False,
                unavailable=[f"stat: {type(exc).__name__}: {exc}"],
                evidence=["/proc/<pid>/stat unavailable"],
            )
        missing = []
        try:
            user = (path / "status").read_text().split("Uid:", 1)[1].split()[0]
        except (OSError, IndexError):
            user = None
            missing.append("user unavailable")
        try:
            executable = os.readlink(path / "exe")
        except OSError as exc:
            executable = None
            missing.append(f"executable: {type(exc).__name__}")
        return ProcessRecord(
            ProcessIdentity(pid, start),
            ppid,
            name,
            user,
            state,
            rss * self.page_size,
            vsz,
            runtime,
            executable,
            True,
            missing,
            "UNKNOWN",
            ["/proc/<pid>/stat"],
        )

    def scan(self):
        self.scan_errors = []
        self.scan_races = 0
        try:
            entries = list(self.proc_base.iterdir())
        except OSError as exc:
            self.scan_status = "unavailable"
            self.scan_errors = [f"proc listing: {exc}"]
            return []
        records = []
        for entry in entries:
            try:
                if not entry.name.isdecimal() or not stat.S_ISDIR(entry.stat().st_mode):
                    continue
                record = self._one(entry)
            except FileNotFoundError:
                self.scan_races += 1
                continue
            except OSError as exc:
                self.scan_errors.append(f"{entry.name}: {exc}")
                continue
            if record is not None:
                records.append(record)
        self.scan_status = (
            "partial"
            if self.scan_errors
            or self.scan_races
            or any(not r.accessible for r in records)
            else "complete"
        )
        return records


class DependencyAnalyzer:
    def analyze(self, records):
        by_pid = {r.identity.pid: r for r in records}
        out = []
        for r in records:
            if r.ppid in by_pid:
                out.append(
                    Dependency(
                        r.identity,
                        by_pid[r.ppid].identity,
                        "parent-child",
                        "PROBABLE",
                        ("visible PPID",),
                    )
                )
            elif r.ppid is not None:
                out.append(
                    Dependency(
                        r.identity,
                        ProcessIdentity(r.ppid, -1),
                        "parent-child",
                        "UNRESOLVED",
                        ("parent not visible",),
                    )
                )
        return out


class PolicyEngine:
    def __init__(self, protected, managed, own_pid=None):
        self.protected = protected
        self.managed = managed
        self.own_pid = own_pid or os.getpid()
        self.invalid_policy = bool(protected.get("invalid") or managed.get("invalid"))

    def classify(self, record, dependencies=()):
        if self.invalid_policy:
            record.category = "POLICY_INVALID"
            record.evidence = ["protected or managed policy failed validation"]
            return record
        protected = set(self.protected.get("processes", []))
        critical = set(self.protected.get("system_critical", []))
        approvals = self.managed.get("processes", [])
        if record.identity.pid == self.own_pid:
            record.category = "RAM_GUARDIAN"
            record.evidence = ["own process"]
        elif record.name in critical or record.executable in critical:
            record.category = "SYSTEM_CRITICAL"
            record.evidence = ["system critical policy"]
        elif record.name in protected or record.executable in protected:
            record.category = "PROTECTED"
            record.evidence = ["protected policy"]
        # A visible PPID is observational, not proof of a functional dependency.
        elif any(
            d.source == record.identity
            and d.relation == "functional"
            and d.certainty in {"UNRESOLVED", "PROBABLE"}
            for d in dependencies
        ):
            record.category = "DEPENDENCY"
            record.evidence = ["functional dependency unresolved"]
        elif any(
            isinstance(x, dict)
            and x.get("pid") == record.identity.pid
            and x.get("name") == record.name
            and x.get("starttime_jiffies") == record.identity.starttime_jiffies
            for x in approvals
        ):
            record.category = "AUTHORIZED"
            record.evidence = ["exact managed identity"]
        elif not record.accessible:
            record.category = "UNKNOWN"
            record.evidence = ["insufficient evidence"]
        else:
            record.category = "CANDIDATE"
            record.evidence = ["visible process; review required"]
        return record

    def decide(self, record, action="SIGTERM", dependencies=()):
        result = "DENY"
        reason = "protected or insufficient evidence"
        if self.invalid_policy:
            reason = "policy configuration invalid; active management disabled"
        elif action != "SIGTERM":
            reason = "only SIGTERM supported"
        elif not record.accessible or record.identity.starttime_jiffies < 0:
            result = "INSUFFICIENT_EVIDENCE"
            reason = "identity unavailable"
        elif record.category in {
            "PROTECTED",
            "SYSTEM_CRITICAL",
            "RAM_GUARDIAN",
            "UNKNOWN",
            "DEPENDENCY",
            "POLICY_INVALID",
        }:
            reason = f"category {record.category} is blocked"
        elif record.category != "AUTHORIZED":
            result = "REQUIRE_REVIEW"
            reason = "explicit authorization required"
        else:
            a = next(
                (
                    x
                    for x in self.managed.get("processes", [])
                    if isinstance(x, dict)
                    and x.get("pid") == record.identity.pid
                    and x.get("name") == record.name
                    and x.get("starttime_jiffies") == record.identity.starttime_jiffies
                ),
                {},
            )
            if action in a.get("actions", []):
                result = "ALLOW"
                reason = "exact identity and action authorized"
            else:
                reason = "action absent from authorization"
        return {
            "result": result,
            "reason": reason,
            "identity": asdict(record.identity),
            "action": action,
        }


class AuditLog:
    def __init__(self, path):
        self.path = Path(path)

    def write(self, event, **data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf8") as f:
            f.write(
                json.dumps(
                    {"timestamp": time.time(), "event": event, **data}, sort_keys=True
                )
                + "\n"
            )


class ProcessExecutor:
    def __init__(self, policy, audit, dry_run=True):
        self.policy = policy
        self.audit = audit
        self.dry_run = dry_run

    def terminate(self, target, inventory, dependencies=()):
        fresh = inventory.scan()
        current = next(
            (r for r in fresh if r.identity.pid == target.identity.pid), None
        )
        if getattr(inventory, "scan_status", "complete") != "complete":
            decision = {
                "result": "INSUFFICIENT_EVIDENCE",
                "reason": f"inventory {inventory.scan_status}: {getattr(inventory, 'scan_errors', [])}; races={getattr(inventory, 'scan_races', 0)}",
                "identity": asdict(target.identity),
                "action": "SIGTERM",
            }
        elif not current or current.identity != target.identity:
            decision = {
                "result": "DENY",
                "reason": "absent or identity changed",
                "identity": asdict(target.identity),
                "action": "SIGTERM",
            }
        else:
            deps = list(dependencies) + DependencyAnalyzer().analyze(fresh)
            self.policy.classify(current, deps)
            decision = self.policy.decide(current, "SIGTERM", deps)

        self.audit.write("policy_decision", decision=decision, dry_run=self.dry_run)
        execution = {"status": "not_attempted", "reason": None}
        if decision["result"] == "ALLOW" and self.dry_run:
            execution = {"status": "dry_run", "reason": "no signal sent"}
        elif decision["result"] == "ALLOW":
            fd = None
            try:
                if not hasattr(os, "pidfd_open") or not hasattr(
                    signal, "pidfd_send_signal"
                ):
                    raise OSError("safe pidfd signaling unavailable")
                fd = os.pidfd_open(target.identity.pid)
                opened = inventory._one(inventory.proc_base / str(target.identity.pid))
                if (
                    opened is None
                    or not opened.accessible
                    or opened.identity != target.identity
                ):
                    raise OSError("process identity changed after pidfd_open")
                signal.pidfd_send_signal(fd, signal.SIGTERM)
                execution = {
                    "status": "signal_sent_unverified",
                    "reason": "SIGTERM submitted; process exit not confirmed",
                }
            except OSError as exc:
                execution = {"status": "failed", "reason": str(exc)}
            finally:
                if fd is not None:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
        self.audit.write(
            "action_result",
            outcome=execution["status"],
            reason=execution["reason"],
            identity=asdict(target.identity),
        )
        return {
            **decision,
            "policy_result": decision["result"],
            "execution": execution,
            "result": (
                "DRY_RUN"
                if execution["status"] == "dry_run"
                else (
                    "SIGNAL_SENT_UNVERIFIED"
                    if execution["status"] == "signal_sent_unverified"
                    else (
                        "EXECUTION_FAILED"
                        if execution["status"] == "failed"
                        else decision["result"]
                    )
                )
            ),
        }


def load_policy(path, default, policy_type="managed"):
    """Load and validate a policy; malformed files fail closed."""
    try:
        value = yaml.safe_load(Path(path).read_text(encoding="utf8"))
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            raise ValueError("invalid policy schema_version")
        items = value.get("processes", [])
        if not isinstance(items, list):
            raise TypeError("processes must be a list")
        if policy_type == "protected":
            if any(not isinstance(item, str) or not item.strip() for item in items):
                raise ValueError("protected processes must be non-empty names")
            critical = value.get("system_critical", [])
            if not isinstance(critical, list) or any(
                not isinstance(item, str) or not item.strip() for item in critical
            ):
                raise ValueError("system_critical must be a list of names")
            rules = value.get("rules", {})
            if not isinstance(rules, dict) or any(
                key not in {"deny_unknown", "deny_unresolved_dependencies"}
                or not isinstance(flag, bool)
                for key, flag in rules.items()
            ):
                raise ValueError("invalid protected policy rules")
        else:
            seen = set()
            for item in items:
                if (
                    not isinstance(item, dict)
                    or type(item.get("pid")) is not int
                    or item["pid"] <= 0
                    or type(item.get("starttime_jiffies")) is not int
                    or item["starttime_jiffies"] < 0
                    or not isinstance(item.get("name"), str)
                    or not item["name"].strip()
                ):
                    raise ValueError("invalid managed identity")
                actions = item.get("actions", [])
                if not isinstance(actions, list) or any(
                    action != "SIGTERM" for action in actions
                ):
                    raise ValueError("unsupported managed action")
                key = (item["pid"], item["starttime_jiffies"])
                if key in seen:
                    raise ValueError("duplicate managed identity")
                seen.add(key)
        return value
    except (OSError, yaml.YAMLError, ValueError, TypeError):
        return {"schema_version": 1, "processes": [], "invalid": True}


class ReportWriter:
    def __init__(self, directory):
        self.directory = Path(directory)

    def write(self, records, dependencies, device):
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        base = self.directory / f"inventory-{stamp}"
        data = {
            "timestamp": time.time(),
            "device": device,
            "counts": {
                "total": len(records),
                "inaccessible": sum(not r.accessible for r in records),
            },
            "processes": [r.to_dict() for r in records],
            "dependencies": [asdict(d) for d in dependencies],
            "risks": ["unknown or uncertain dependencies block termination"],
            "limitations": [
                "/proc visibility depends on Android SELinux/hidepid",
                "parent-child relation is not functional proof",
            ],
            "recommendations": ["human review required; no action performed"],
        }
        jp = base.with_suffix(".json")
        jp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf8")
        tp = base.with_suffix(".txt")
        tp.write_text(
            "RAM Guardian inventory\n"
            + "\n".join(
                f"{r.identity.pid} {r.name or '<unavailable>'} {r.category} RSS={r.rss_bytes}"
                for r in records
            ),
            encoding="utf8",
        )
        return jp, tp


class ProcessObserver:
    """Continuous, read-only process inventory with one bounded latest snapshot."""

    def __init__(self, config_dir, proc_base=Path("/proc")):
        self.config_dir = Path(config_dir)
        self.inventory = ProcessInventory(proc_base)
        protected = load_policy(
            self.config_dir / "protected_processes.yaml",
            {},
            policy_type="protected",
        )
        managed = load_policy(
            self.config_dir / "managed_processes.yaml",
            {},
            policy_type="managed",
        )
        self.policy = PolicyEngine(protected, managed)
        self.report_path = self.config_dir / "reports" / "process_inventory_latest.json"

    def observe(self):
        """Scan and atomically replace the latest snapshot; never takes process action."""
        records = self.inventory.scan()
        dependencies = DependencyAnalyzer().analyze(records)
        for record in records:
            self.policy.classify(record, dependencies)

        payload = {
            "timestamp": time.time(),
            "scan_status": self.inventory.scan_status,
            "scan_errors": list(self.inventory.scan_errors),
            "scan_races": self.inventory.scan_races,
            "process_count": len(records),
            "inaccessible_count": sum(not item.accessible for item in records),
            "categories": {
                category: sum(item.category == category for item in records)
                for category in sorted({item.category for item in records})
            },
            "processes": [item.to_dict() for item in records],
            "dependencies": [asdict(item) for item in dependencies],
            "execution_enabled": False,
            "actions_taken": [],
            "limitations": [
                "Android SELinux and /proc visibility may hide process details",
                "parent-child relationships are observational, not functional proof",
                "this observer never sends signals or changes process state",
            ],
        }
        self.report_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.report_path.with_name(self.report_path.name + ".tmp")
        temporary.write_text(
            json.dumps(payload, indent=2, sort_keys=True), encoding="utf8"
        )
        os.replace(temporary, self.report_path)
        return payload
