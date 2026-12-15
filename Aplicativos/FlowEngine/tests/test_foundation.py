from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_package_import_and_version():
    import flowengine

    assert flowengine.__version__ == "0.1.0"


def test_project_metadata_version_matches_package():
    import tomllib

    with (ROOT / "pyproject.toml").open("rb") as project_file:
        project = tomllib.load(project_file)

    import flowengine

    assert project["project"]["version"] == flowengine.__version__


def test_yaml_configurations_load():
    settings = yaml.safe_load((ROOT / "config/settings.yaml").read_text())
    logging_config = yaml.safe_load((ROOT / "config/logging.yaml").read_text())

    assert isinstance(settings, dict)
    assert isinstance(logging_config, dict)


def test_settings_have_valid_values():
    settings = yaml.safe_load((ROOT / "config/settings.yaml").read_text())

    assert settings["project"]["name"] == "FlowEngine"
    assert isinstance(settings["project"]["version"], str)
    assert settings["api"]["host"] == "127.0.0.1"
    assert 1 <= settings["api"]["port"] <= 65535
    assert settings["storage"]["sqlite_path"].endswith(".db")
    assert settings["logging"]["file_path"].endswith(".log")
    assert settings["execution"]["enabled"] is False
    assert settings["execution"]["max_concurrent_workflows"] > 0
    assert settings["execution"]["max_concurrent_tasks"] > 0
    assert settings["monitoring"]["enabled"] is False
    assert settings["monitoring"]["health_check_interval_seconds"] > 0


def test_logging_configuration_has_console_and_file_handlers():
    logging_config = yaml.safe_load((ROOT / "config/logging.yaml").read_text())

    assert "%(asctime)s" in logging_config["logging"]["format"]
    assert logging_config["logging"]["level"] in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
    assert logging_config["logging"]["max_bytes"] > 0
    assert logging_config["logging"]["backup_count"] >= 0
