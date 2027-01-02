import json
from typing import ClassVar

from ram_guardian.process_management import *


def record(pid=10, start=20, **kw):
    return ProcessRecord(ProcessIdentity(pid, start), **kw)


def test_inventory_and_identity(tmp_path):
    p = tmp_path / "10"
    p.mkdir()
    fields = [
        "S",
        "1",
        "1",
        "1",
        "1",
        "1",
        "1",
        "1",
        "1",
        "1",
        "1",
        "3",
        "4",
        "0",
        "0",
        "1",
        "0",
        "1",
        "0",
        "20",
        "100",
        "2",
    ]
    (p / "stat").write_text("10 (worker) " + " ".join(fields))
    r = ProcessInventory(tmp_path, page_size=4096).scan()[0]
    assert r.identity == ProcessIdentity(10, 20) and r.rss_bytes == 8192


def test_inaccessible_is_insufficient(tmp_path):
    p = tmp_path / "11"
    p.mkdir()
    (p / "stat").write_text("bad")
    r = ProcessInventory(tmp_path).scan()[0]
    assert not r.accessible
    assert PolicyEngine({}, {}).decide(r)["result"] == "INSUFFICIENT_EVIDENCE"


def test_pid_reuse_denied(tmp_path):
    target = record(7, 1, name="x")
    inv = type("I", (), {"scan": lambda s: [record(7, 2, name="x")]})()
    d = ProcessExecutor(PolicyEngine({}, {}), AuditLog(tmp_path / "a")).terminate(
        target, inv
    )
    assert d["result"] == "DENY" and "identity" in d["reason"]


def test_categories_and_decisions():
    p = PolicyEngine(
        {"processes": ["safe"], "system_critical": ["init"]},
        {
            "processes": [
                {"pid": 3, "name": "ok", "starttime_jiffies": 3, "actions": ["SIGTERM"]}
            ]
        },
        own_pid=99,
    )
    assert p.classify(record(99, 1, name="self")).category == "RAM_GUARDIAN"
    assert p.classify(record(name="safe")).category == "PROTECTED"
    assert p.classify(record(name="init")).category == "SYSTEM_CRITICAL"
    # A visible PPID is observational and must not imply a functional dependency.
    assert (
        p.classify(
            record(name="child"),
            [
                Dependency(
                    ProcessIdentity(10, 20),
                    ProcessIdentity(1, 1),
                    "parent-child",
                    "UNRESOLVED",
                    ("x",),
                )
            ],
        ).category
        == "CANDIDATE"
    )
    assert (
        p.classify(
            record(name="child"),
            [
                Dependency(
                    ProcessIdentity(10, 20),
                    ProcessIdentity(1, 1),
                    "functional",
                    "UNRESOLVED",
                    ("explicit evidence",),
                )
            ],
        ).category
        == "DEPENDENCY"
    )
    assert p.decide(p.classify(record(name="unknown")), ())["result"] == "DENY"
    ok = p.classify(record(3, 3, name="ok"))
    assert ok.category == "AUTHORIZED"
    assert p.decide(ok)["result"] == "ALLOW"


def test_audit_report_and_dry_run(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    r = record(name="x", category="CANDIDATE")
    inv = type("I", (), {"scan": lambda s: [r]})()
    d = ProcessExecutor(PolicyEngine({}, {}), audit).terminate(r, inv)
    assert d["result"] == "REQUIRE_REVIEW"
    events = [
        json.loads(x) for x in (tmp_path / "audit.jsonl").read_text().splitlines()
    ]
    assert [e["event"] for e in events] == ["policy_decision", "action_result"]
    jp, tp = ReportWriter(tmp_path / "reports").write([r], [], "test")
    assert jp.exists() and tp.exists()
    assert json.loads(jp.read_text())["counts"]["total"] == 1


def test_authorization_requires_pid():
    p = PolicyEngine(
        {},
        {
            "processes": [
                {"pid": 2, "name": "x", "starttime_jiffies": 3, "actions": ["SIGTERM"]}
            ]
        },
    )
    assert (
        p.decide(p.classify(ProcessRecord(ProcessIdentity(1, 3), name="x")))["result"]
        == "REQUIRE_REVIEW"
    )


def test_partial_inventory_blocks_executor(tmp_path):
    r = ProcessRecord(ProcessIdentity(1, 2), name="x", category="AUTHORIZED")

    class I:
        scan_status = "partial"
        scan_errors: ClassVar[list[str]] = ["permission"]

        def scan(self):
            return [r]

    d = ProcessExecutor(PolicyEngine({}, {}), AuditLog(tmp_path / "a")).terminate(
        r, I()
    )
    assert d["result"] == "INSUFFICIENT_EVIDENCE"


def test_invalid_policy_fails_closed():
    policy = PolicyEngine(
        {"schema_version": 1, "processes": [], "invalid": True},
        {"schema_version": 1, "processes": []},
    )
    candidate = policy.classify(record(name="worker"))
    assert candidate.category == "POLICY_INVALID"
    assert policy.decide(candidate)["result"] == "DENY"


def test_protected_policy_uses_name_schema(tmp_path):
    path = tmp_path / "protected.yaml"
    path.write_text(
        "schema_version: 1\nprocesses: [worker]\n"
        "system_critical: [init]\nrules: {deny_unknown: true}\n",
        encoding="utf8",
    )
    loaded = load_policy(path, {}, policy_type="protected")
    assert loaded["processes"] == ["worker"]
    assert loaded["system_critical"] == ["init"]
    assert "invalid" not in loaded


def test_invalid_protected_policy_fails_closed(tmp_path):
    path = tmp_path / "protected.yaml"
    path.write_text("schema_version: 1\nprocesses: [{pid: 1}]\n", encoding="utf8")
    loaded = load_policy(path, {}, policy_type="protected")
    assert loaded["invalid"] is True
    policy = PolicyEngine(loaded, {"schema_version": 1, "processes": []})
    assert policy.decide(policy.classify(record(name="worker")))["result"] == "DENY"


def test_execution_failure_is_not_reported_as_allow(tmp_path, monkeypatch):
    target = record(3, 9, name="worker")

    class Inventory:
        scan_status = "complete"
        scan_errors: ClassVar[list[str]] = []
        scan_races = 0
        proc_base = tmp_path

        def scan(self):
            return [record(3, 9, name="worker")]

        def _one(self, path):
            return record(3, 9, name="worker")

    policy = PolicyEngine(
        {},
        {
            "processes": [
                {
                    "pid": 3,
                    "name": "worker",
                    "starttime_jiffies": 9,
                    "actions": ["SIGTERM"],
                }
            ]
        },
        own_pid=999,
    )
    monkeypatch.setattr(os, "pidfd_open", lambda pid: 77, raising=False)
    monkeypatch.setattr(
        signal,
        "pidfd_send_signal",
        lambda fd, sig: (_ for _ in ()).throw(OSError("denied")),
        raising=False,
    )
    monkeypatch.setattr(os, "close", lambda fd: None)
    result = ProcessExecutor(
        policy, AuditLog(tmp_path / "audit.jsonl"), dry_run=False
    ).terminate(target, Inventory())
    assert result["policy_result"] == "ALLOW"
    assert result["result"] == "EXECUTION_FAILED"
    assert result["execution"]["status"] == "failed"


def test_pidfd_identity_is_revalidated_after_open(tmp_path, monkeypatch):
    target = record(3, 9, name="worker")
    signals = []

    class Inventory:
        scan_status = "complete"
        scan_errors: ClassVar[list[str]] = []
        scan_races = 0
        proc_base = tmp_path

        def scan(self):
            return [record(3, 9, name="worker")]

        def _one(self, path):
            # Simulate PID reuse after pidfd_open.
            return record(3, 10, name="replacement")

    policy = PolicyEngine(
        {},
        {
            "processes": [
                {
                    "pid": 3,
                    "name": "worker",
                    "starttime_jiffies": 9,
                    "actions": ["SIGTERM"],
                }
            ]
        },
        own_pid=999,
    )
    monkeypatch.setattr(os, "pidfd_open", lambda pid: 77, raising=False)
    monkeypatch.setattr(
        signal,
        "pidfd_send_signal",
        lambda fd, sig: signals.append((fd, sig)),
        raising=False,
    )
    monkeypatch.setattr(os, "close", lambda fd: None)
    result = ProcessExecutor(
        policy, AuditLog(tmp_path / "audit.jsonl"), dry_run=False
    ).terminate(target, Inventory())
    assert result["result"] == "EXECUTION_FAILED"
    assert result["execution"]["status"] == "failed"
    assert signals == []


def test_inventory_marks_vanished_process_as_partial(tmp_path, monkeypatch):
    proc = tmp_path / "123"
    proc.mkdir()
    (proc / "stat").write_text(
        "123 (worker) S 1 1 1 1 1 1 1 1 1 1 3 4 0 0 1 0 1 0 20 100 2"
    )
    inventory = ProcessInventory(tmp_path)
    original = proc.stat
    calls = {"count": 0}

    def vanish_on_stat(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise FileNotFoundError("process vanished")
        return original(*args, **kwargs)

    monkeypatch.setattr(
        type(proc),
        "stat",
        lambda self, *a, **k: (
            vanish_on_stat(*a, **k) if self == proc else original(*a, **k)
        ),
    )
    assert inventory.scan() == []
    assert inventory.scan_status == "partial"
    assert inventory.scan_races == 1


def test_process_observer_writes_bounded_latest_snapshot(tmp_path):
    (tmp_path / "protected_processes.yaml").write_text(
        "schema_version: 1\nprocesses: []\nsystem_critical: [init]\n",
        encoding="utf8",
    )
    (tmp_path / "managed_processes.yaml").write_text(
        "schema_version: 1\nprocesses: []\n", encoding="utf8"
    )
    proc = tmp_path / "proc"
    proc.mkdir()
    item = proc / "123"
    item.mkdir()
    fields = [
        "S", "1", "1", "1", "1", "1", "1", "1", "1", "1", "1",
        "3", "4", "0", "0", "1", "0", "1", "0", "20", "100", "2",
    ]
    (item / "stat").write_text("123 (worker) " + " ".join(fields), encoding="utf8")

    observer = ProcessObserver(tmp_path, proc_base=proc)
    first = observer.observe()
    second = observer.observe()

    assert first["scan_status"] == "complete"
    assert second["process_count"] == 1
    assert second["execution_enabled"] is False
    assert second["actions_taken"] == []
    assert observer.report_path.exists()
    assert json.loads(observer.report_path.read_text())["process_count"] == 1
    assert list(observer.report_path.parent.iterdir()) == [observer.report_path]
