from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from ram_guardian.analysis_presenter import render_json, render_terminal, to_dict
from ram_guardian.analysis_service import AnalysisService
from ram_guardian.config import Config
from ram_guardian.main import main
from ram_guardian.read_repository import (
    DatabaseNotFoundError,
    MemoryRecord,
    ProcessIdentity,
    ProcessRecord,
    SchemaCompatibilityError,
)

SCHEMA = """
CREATE TABLE schema_info (version INTEGER PRIMARY KEY, applied_at REAL NOT NULL);
INSERT INTO schema_info VALUES (2, 1.0);
CREATE TABLE memory_samples (
 id INTEGER PRIMARY KEY, timestamp REAL NOT NULL, total_kb INTEGER NOT NULL,
 free_kb INTEGER NOT NULL, available_kb INTEGER NOT NULL, buffers_kb INTEGER NOT NULL,
 cached_kb INTEGER NOT NULL, swap_total_kb INTEGER NOT NULL, swap_free_kb INTEGER NOT NULL,
 ram_used_percent REAL NOT NULL, swap_used_percent REAL
);
CREATE TABLE cpu_global_samples (
 id INTEGER PRIMARY KEY, timestamp REAL NOT NULL,
 user_jiffies INTEGER, nice_jiffies INTEGER, system_jiffies INTEGER,
 idle_jiffies INTEGER, iowait_jiffies INTEGER, irq_jiffies INTEGER,
 softirq_jiffies INTEGER, steal_jiffies INTEGER, guest_jiffies INTEGER,
 guest_nice_jiffies INTEGER, usage_percent REAL, num_cpus INTEGER NOT NULL,
 source TEXT NOT NULL
);
CREATE TABLE process_samples (
 id INTEGER PRIMARY KEY, timestamp REAL NOT NULL, pid INTEGER NOT NULL,
 name TEXT NOT NULL, utime_jiffies INTEGER NOT NULL, stime_jiffies INTEGER NOT NULL,
 cutime_jiffies INTEGER NOT NULL, cstime_jiffies INTEGER NOT NULL,
 starttime_jiffies INTEGER NOT NULL, num_threads INTEGER NOT NULL,
 rss_pages INTEGER NOT NULL, cpu_percent REAL
);
"""


def make_config(tmp_path: Path, db: Path) -> Config:
    path = tmp_path / "guardian.yaml"
    path.write_text(
        f"read_only: true\nstorage:\n  path: \"{db}\"\nlogging:\n  path: \"{tmp_path / 'ram.log'}\"\n"
    )
    return Config(path)


def make_db(path: Path, empty: bool = False) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    if not empty:
        conn.executemany(
            "INSERT INTO memory_samples VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    1,
                    10.0,
                    1_000_000,
                    100_000,
                    900_000,
                    0,
                    0,
                    1_000_000,
                    1_000_000,
                    10.0,
                    0.0,
                ),
                (
                    2,
                    20.0,
                    1_000_000,
                    100_000,
                    800_000,
                    0,
                    0,
                    1_000_000,
                    900_000,
                    20.0,
                    10.0,
                ),
                (
                    3,
                    30.0,
                    1_000_000,
                    100_000,
                    700_000,
                    0,
                    0,
                    1_000_000,
                    800_000,
                    30.0,
                    20.0,
                ),
            ],
        )
        conn.executemany(
            "INSERT INTO process_samples VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (1, 10.0, 7, "old", 1, 1, 0, 0, 100, 1, 10_000, None),
                (2, 20.0, 7, "old", 1, 1, 0, 0, 100, 1, 11_000, None),
                (3, 30.0, 7, "new", 1, 1, 0, 0, 200, 1, 12_000, None),
            ],
        )
    conn.commit()
    conn.close()


def test_analysis_integrates_repository_classifier_and_detector(tmp_path):
    db = tmp_path / "history.db"
    make_db(db)
    result = AnalysisService(make_config(tmp_path, db)).analyze(10, 30, limit=2)
    assert result.requested_start == 10.0
    assert result.requested_end == 30.0
    assert result.memory_sample_count == 2
    assert result.process_sample_count == 2
    assert result.process_identity_count == 2
    assert len(result.process_classifications) == 2
    assert result.status == "insufficient_history"


def test_analysis_preserves_pid_reuse_identity(tmp_path):
    db = tmp_path / "history.db"
    make_db(db)
    result = AnalysisService(make_config(tmp_path, db)).analyze(10, 30)
    assert [
        (item.identity.pid, item.identity.starttime_jiffies)
        for item in result.process_classifications
    ] == [(7, 100), (7, 200)]


def test_analysis_empty_history_is_structured(tmp_path):
    db = tmp_path / "empty.db"
    make_db(db, empty=True)
    result = AnalysisService(make_config(tmp_path, db)).analyze(10, 30)
    assert result.status == "insufficient_data"
    assert result.memory_sample_count == 0
    assert result.process_classifications == ()
    assert result.memory_latest is None
    assert not result.history_sufficient


def test_missing_and_incompatible_database_are_controlled(tmp_path):
    missing = tmp_path / "missing.db"
    with pytest.raises(DatabaseNotFoundError):
        AnalysisService(make_config(tmp_path, missing)).analyze(1, 2)
    incompatible = tmp_path / "incompatible.db"
    sqlite3.connect(incompatible).close()
    with pytest.raises(SchemaCompatibilityError):
        AnalysisService(make_config(tmp_path, incompatible)).analyze(1, 2)


def test_analysis_does_not_modify_database(tmp_path):
    db = tmp_path / "history.db"
    make_db(db)
    before = hashlib.sha256(db.read_bytes()).digest()
    AnalysisService(make_config(tmp_path, db)).analyze(10, 30)
    assert hashlib.sha256(db.read_bytes()).digest() == before


def test_invalid_process_rows_are_ignored_and_duplicates_consolidated(tmp_path):
    memory = MemoryRecord(1, 10.0, 1_000_000, 100_000, 900_000, 0, 0, 0, 0, 90.0, None)
    valid = ProcessRecord(1, 10.0, 7, "app", 0, 0, 0, 0, 100, 1, 1000, None)
    duplicate = ProcessRecord(2, 10.0, 7, "app-new", 0, 0, 0, 0, 100, 1, 2000, None)
    invalid = SimpleNamespace(
        id=3,
        timestamp=float("nan"),
        pid=7,
        name="bad",
        starttime_jiffies=100,
        rss_pages=-1,
    )

    class Repo:
        def __init__(self, config):
            self.calls = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get_memory_samples(self, start, end, limit):
            self.calls.append(("memory", start, end, limit))
            return [memory]

        def get_process_samples(self, start, end, pid=None, limit=1000):
            self.calls.append(("process", start, end, limit))
            return [valid, duplicate, invalid]

        def get_process_identities(self, start, end, limit=1000):
            return [ProcessIdentity(7, 100, 10.0, 10.0)]

    result = AnalysisService(
        make_config(tmp_path, tmp_path / "unused.db"), Repo
    ).analyze(10, 20, 9)
    assert result.process_sample_count == 1
    assert any("inválida" in item for item in result.limitations)
    assert any("duplicada" in item for item in result.limitations)


def test_json_and_terminal_presentations_are_usable(tmp_path, capsys):
    db = tmp_path / "history.db"
    make_db(db)
    result = AnalysisService(make_config(tmp_path, db)).analyze(10, 30)
    payload = json.loads(render_json(result))
    assert payload["period"]["requested_start"] == 10.0
    assert "process_classifications" in payload
    assert "anomalies" in payload
    assert "recommendations" in payload
    assert "recommendation_limitations" in payload
    text = render_terminal(result)
    assert "Análise histórica" in text
    assert "Processos:" in text
    assert "Anomalias:" in text
    assert "Recomendações:" in text


def test_cli_analyze_json_and_missing_database_exit_codes(tmp_path, capsys):
    db = tmp_path / "history.db"
    make_db(db)
    config = make_config(tmp_path, db)
    assert (
        main(["-c", str(config._config_path), "analyze", "--hours", "1", "--json"]) == 0
    )
    output = json.loads(capsys.readouterr().out)
    assert output["counts"]["memory_samples"] == 0
    missing_config = make_config(tmp_path, tmp_path / "absent.db")
    assert (
        main(
            [
                "-c",
                str(missing_config._config_path),
                "analyze",
                "--hours",
                "1",
                "--json",
            ]
        )
        == 2
    )
    assert "Erro de histórico" in capsys.readouterr().err


def test_cli_analyze_rejects_invalid_hours(tmp_path, capsys):
    db = tmp_path / "history.db"
    make_db(db)
    config = make_config(tmp_path, db)
    assert main(["-c", str(config._config_path), "analyze", "--hours", "-1"]) == 2
    assert "hours" in capsys.readouterr().err


def test_partial_temporal_span_is_explicit_even_when_sample_count_is_sufficient(
    tmp_path,
):
    db = tmp_path / "history.db"
    make_db(db)
    result = AnalysisService(make_config(tmp_path, db)).analyze(0, 3600)

    assert result.history_sufficient
    assert result.observed_span_coverage_percent == pytest.approx((20 / 3600) * 100)

    payload = to_dict(result)
    assert payload["period"]["observed_span_coverage_percent"] == pytest.approx(
        (20 / 3600) * 100
    )
    assert payload["period"]["coverage_method"] == (
        "span_between_first_and_last_valid_memory_sample"
    )
    assert any("cobertura temporal parcial" in item for item in payload["limitations"])

    terminal = render_terminal(result)
    assert "Cobertura do intervalo observado:" in terminal
