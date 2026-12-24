from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import pytest
from flowengine import __version__
from flowengine.api import create_app
from flowengine.config import Settings
from flowengine.core import Application, LifecycleState
from flowengine.monitoring import configure_logging, redact
from flowengine.storage import DatabaseManager


def make_config(tmp_path: Path, *, database: str = "data/test.db") -> Path:
    config = tmp_path / "config" / "settings.yaml"
    config.parent.mkdir(parents=True)
    database_yaml = str(database).replace("\\", "\\\\").replace("'", "''")
    config.write_text(
        "project:\n  name: TestFlow\n  version: 0.1.0\n"
        "api:\n  host: 127.0.0.1\n  port: 8000\n"
        f"storage:\n  sqlite_path: '{database_yaml}'\n  timeout_seconds: 2\n"
        "logging:\n  config_path: config/logging.yaml\n  file_path: logs/test.log\n  level: WARNING\n",
        encoding="utf-8",
    )
    (tmp_path / "config" / "logging.yaml").write_text(
        "version: 1\nroot:\n  level: WARNING\n", encoding="utf-8"
    )
    return config


def test_api_rejects_non_loopback_bind_without_authentication(tmp_path, monkeypatch):
    path = tmp_path / "settings.yaml"
    path.write_text("api:\n  host: 0.0.0.0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must bind to loopback"):
        Settings.load(path, base_dir=tmp_path)
    path.write_text("api:\n  host: 127.0.0.1\n", encoding="utf-8")
    monkeypatch.setenv("FLOWENGINE_API_HOST", "0.0.0.0")
    with pytest.raises(ValueError, match="must bind to loopback"):
        Settings.load(path, base_dir=tmp_path)


def test_config_defaults_and_environment(tmp_path, monkeypatch):
    path = tmp_path / "missing.yaml"
    monkeypatch.setenv("FLOWENGINE_API_PORT", "8123")
    settings = Settings.load(path, base_dir=tmp_path)
    assert settings.api.port == 8123
    assert settings.project.name == "FlowEngine"
    assert settings.database_path == (tmp_path / "data/flowengine.db").resolve()


def test_config_environment_override_rejects_malformed_section(tmp_path, monkeypatch):
    path = tmp_path / "bad-section.yaml"
    path.write_text("api: invalid\\n", encoding="utf-8")
    monkeypatch.setenv("FLOWENGINE_API_PORT", "8081")
    with pytest.raises(ValueError, match="Seção de configuração inválida"):
        Settings.load(path)


def test_config_rejects_invalid_yaml_and_values(tmp_path):
    invalid_yaml = tmp_path / "bad.yaml"
    invalid_yaml.write_text("api: [", encoding="utf-8")
    with pytest.raises(ValueError, match="carregar configuração"):
        Settings.load(invalid_yaml)
    invalid_values = tmp_path / "invalid.yaml"
    invalid_values.write_text("api:\n  port: 70000\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Configuração inválida"):
        Settings.load(invalid_values)


def test_config_paths_are_absolute_and_platform_independent(tmp_path):
    settings = Settings.load(make_config(tmp_path), base_dir=tmp_path)
    assert settings.database_path.is_absolute()
    assert settings.database_path == tmp_path / "data/test.db"
    assert settings.log_path == tmp_path / "logs/test.log"


def test_database_initialization_foreign_keys_persistence_and_transaction(tmp_path):
    path = tmp_path / "nested" / "db.sqlite"
    db = DatabaseManager(path)
    db.initialize()
    assert path.is_file()
    assert db.connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with db.transaction() as conn:
        conn.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT INTO sample(value) VALUES (?)", ("persisted",))
    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction() as conn:
            conn.execute("INSERT INTO sample(value) VALUES (?)", (None,))
    assert db.connection.execute("SELECT value FROM sample").fetchone()[0] == "persisted"
    db.close()
    assert db.connection is None
    with DatabaseManager(path) as reopened:
        assert reopened.connection.execute("SELECT value FROM sample").fetchone()[0] == "persisted"


def test_database_rolls_back_failed_transaction(tmp_path):
    with DatabaseManager(tmp_path / "db.sqlite") as db:
        with db.transaction() as conn:
            conn.execute("CREATE TABLE sample (value TEXT)")
        with pytest.raises(RuntimeError):
            with db.transaction() as conn:
                conn.execute("INSERT INTO sample VALUES ('rollback')")
                raise RuntimeError("abort")
        assert db.connection.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == 0


def test_logging_rotates_writes_and_redacts_credentials(tmp_path, caplog):
    target = tmp_path / "logs/app.log"
    configure_logging(tmp_path / "logging.yaml", target, "INFO")
    logger = logging.getLogger("flowengine.test")
    with caplog.at_level(logging.INFO):
        logger.info(redact("request token=REDACTED password=REDACTED"))
    assert "private" not in caplog.text
    assert "hunter2" not in caplog.text
    assert "flowengine.test" in target.read_text(encoding="utf-8")
    assert "[REDACTED]" in target.read_text(encoding="utf-8")
    logger.warning("api_key=%s", "do-not-leak")
    assert "do-not-leak" not in target.read_text(encoding="utf-8")
    for handler in logging.getLogger().handlers[:]:
        handler.close()
        logging.getLogger().removeHandler(handler)


def test_application_lifecycle_cleanup(tmp_path):
    app = Application(make_config(tmp_path), base_dir=tmp_path)
    app.start()
    assert app.state is LifecycleState.RUNNING
    db = app.database
    assert db is not None and db.check()
    app.stop()
    assert app.state is LifecycleState.STOPPED
    assert app.database is None and db.connection is None


def test_application_start_failure_sets_error_and_cleans_database(tmp_path):
    config = make_config(tmp_path)
    config.write_text(config.read_text().replace("level: WARNING", "level: INVALID"), encoding="utf-8")
    app = Application(config, base_dir=tmp_path)
    with pytest.raises(ValueError, match="Nível de log inválido"):
        app.start()
    assert app.state is LifecycleState.ERROR
    assert app.database is None


def test_database_resource_is_closed_if_startup_fails_after_db_init(tmp_path, monkeypatch):
    from flowengine.core import DatabaseManager

    opened = []
    original_init = DatabaseManager.initialize

    def initialize_then_fail(database):
        original_init(database)
        opened.append(database)
        raise RuntimeError("startup failure")

    monkeypatch.setattr(DatabaseManager, "initialize", initialize_then_fail)
    app = Application(make_config(tmp_path), base_dir=tmp_path)
    with pytest.raises(RuntimeError, match="startup failure"):
        app.start()
    assert app.state is LifecycleState.ERROR
    assert app.database is None
    assert opened[0].connection is None


def test_health_and_system_info_endpoints_use_application(tmp_path):
    from fastapi.testclient import TestClient

    app = Application(make_config(tmp_path), base_dir=tmp_path)
    with TestClient(create_app(app)) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "state": "RUNNING"}
        info = client.get("/api/v1/system/info")
        assert info.status_code == 200
        assert info.json() == {"name": "TestFlow", "version": "0.1.0", "state": "RUNNING", "schema_version": 6}
    assert app.state is LifecycleState.STOPPED
    assert app.database is None


def test_health_reports_unavailable_before_start():
    from fastapi.testclient import TestClient

    app = create_app(Application())
    response = TestClient(app, raise_server_exceptions=False).get("/health")
    assert response.status_code == 503


def test_package_version():
    assert __version__ == "0.1.0"
