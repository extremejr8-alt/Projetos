"""
Tests for Phase 1.8.3: Integration of PluginManager with Application lifecycle.
"""

from __future__ import annotations

import logging
import signal
import sys
from pathlib import Path

import pytest
import yaml

from flowengine.config import Settings
from flowengine.core import Application, LifecycleState
from flowengine.nodes.registry import get_node_registry, reset_node_registry
from flowengine.plugins import PluginStatus


@pytest.fixture(autouse=True)
def _isolated_registry():
    reset_node_registry()
    yield
    reset_node_registry()


def _write_app_config(
    base_dir: Path,
    *,
    plugins_cfg: dict | None = None,
    execution_enabled: bool = False,
) -> Path:
    cfg_dir = base_dir / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    log_cfg = {
        "version": 1,
        "handlers": {"console": {"class": "logging.NullHandler"}},
        "root": {"level": "INFO", "handlers": ["console"]},
    }
    (cfg_dir / "logging.yaml").write_text(yaml.safe_dump(log_cfg), encoding="utf-8")

    settings: dict = {
        "project": {"name": "FlowEngine", "version": "0.1.0"},
        "api": {"host": "127.0.0.1", "port": 8000},
        "storage": {"sqlite_path": "data/test.db", "timeout_seconds": 5, "wal_enabled": True},
        "logging": {"config_path": "config/logging.yaml", "file_path": "logs/test.log", "level": "INFO"},
        "execution": {"enabled": execution_enabled},
    }
    if plugins_cfg is not None:
        settings["plugins"] = plugins_cfg

    cfg_path = cfg_dir / "settings.yaml"
    cfg_path.write_text(yaml.safe_dump(settings), encoding="utf-8")
    return cfg_path


def _create_plugin(
    plugin_root: Path,
    folder: str,
    *,
    plugin_id: str,
    node_type: str,
    dependencies: list[str] | None = None,
    order_log: Path | None = None,
    import_marker: Path | None = None,
    fail_register: bool = False,
    fail_shutdown: bool = False,
) -> Path:
    pdir = plugin_root / folder
    pdir.mkdir(parents=True, exist_ok=True)

    manifest: dict = {
        "id": plugin_id,
        "name": f"Plugin {folder}",
        "version": "1.0.0",
        "min_engine_version": "1.0.0",
    }
    if dependencies:
        manifest["dependencies"] = [{"plugin_id": d} for d in dependencies]
    (pdir / "plugin.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")

    deps_py = ", ".join(f'PluginDependency(plugin_id="{d}")' for d in (dependencies or []))
    marker_code = (
        f'Path("{import_marker}").write_text("imported", encoding="utf-8")\n'
        if import_marker is not None
        else ""
    )
    init_log = (
        f'        with open("{order_log}", "a", encoding="utf-8") as f: f.write("start:{plugin_id}\\n")\n'
        if order_log is not None
        else ""
    )
    stop_log = (
        f'        with open("{order_log}", "a", encoding="utf-8") as f: f.write("stop:{plugin_id}\\n")\n'
        if order_log is not None
        else ""
    )
    reg_code = (
        '        raise RuntimeError("register failure")'
        if fail_register
        else f'        registry.register(_AppTestNode("{node_type}"))\n{init_log}'
    )
    sd_code = (
        '        raise RuntimeError("shutdown failure")'
        if fail_shutdown
        else (stop_log if stop_log else "        pass")
    )

    plugin_py = f"""
from pathlib import Path
from typing import Any
from flowengine.plugins import PluginDependency, PluginInterface, PluginMetadata
from flowengine.nodes.interface import (
    NodeConfig, NodeExecutionResult, NodeInput, NodeInterface, NodeMetadata, NodeOutput,
)

{marker_code}

class _AppTestNode(NodeInterface):
    def __init__(self, nt: str) -> None:
        self._nt = nt
    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(type=self._nt, name=self._nt, version="1")
    @property
    def config_schema(self) -> type[NodeConfig]:
        return NodeConfig
    @property
    def inputs(self) -> list[NodeInput]:
        return []
    @property
    def outputs(self) -> list[NodeOutput]:
        return []
    def validate_config(self, config: dict[str, Any]) -> NodeConfig:
        return NodeConfig(**config)
    def execute_sync(self, config, inputs, context) -> NodeExecutionResult:
        return NodeExecutionResult(status="completed", output_data={{}})

class TestAppPlugin(PluginInterface):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            id="{plugin_id}",
            name="Plugin {folder}",
            version="1.0.0",
            dependencies=[{deps_py}],
        )
    def register(self, registry) -> None:
{reg_code}
    def shutdown(self) -> None:
{sd_code}
"""
    (pdir / "plugin.py").write_text(plugin_py, encoding="utf-8")
    return pdir


class TestApplicationPluginConfig:
    def test_missing_plugins_section_preserves_compatibility(self, tmp_path: Path):
        cfg_path = _write_app_config(tmp_path, plugins_cfg=None)
        app = Application(cfg_path, base_dir=tmp_path)
        app.start()
        try:
            assert app.state is LifecycleState.RUNNING
            assert app.settings is not None
            assert app.settings.execution.enabled is False
            assert app.settings.plugins.enabled is True
            assert app.plugin_manager is not None
        finally:
            app.stop()

    def test_invalid_plugins_config_rejected(self, tmp_path: Path):
        cfg_path = _write_app_config(tmp_path, plugins_cfg={"enabled": True, "unknown_key": 123})
        with pytest.raises(ValueError, match="Configuração inválida"):
            Settings.load(cfg_path, base_dir=tmp_path)

        cfg_path2 = _write_app_config(
            tmp_path,
            plugins_cfg={"enabled": True, "items": {"invalid_no_slash": {"enabled": False}}},
        )
        with pytest.raises(ValueError, match="Configuração inválida"):
            Settings.load(cfg_path2, base_dir=tmp_path)


class TestApplicationPluginLifecycle:
    def test_global_plugins_disabled_does_not_import(self, tmp_path: Path):
        marker = tmp_path / "should_not_import.flag"
        _create_plugin(tmp_path / "plugins", "p1", plugin_id="acme/p1", node_type="acme.p1", import_marker=marker)
        cfg_path = _write_app_config(tmp_path, plugins_cfg={"enabled": False})

        app = Application(cfg_path, base_dir=tmp_path)
        app.start()
        try:
            assert app.state is LifecycleState.RUNNING
            assert not marker.exists()
            assert not get_node_registry().has_implementation("acme.p1")
        finally:
            app.stop()

    def test_individual_disabled_plugin_not_imported(self, tmp_path: Path):
        disabled_marker = tmp_path / "disabled.flag"
        _create_plugin(
            tmp_path / "plugins",
            "disabled_p",
            plugin_id="acme/disabled",
            node_type="acme.disabled",
            import_marker=disabled_marker,
        )
        _create_plugin(tmp_path / "plugins", "enabled_p", plugin_id="acme/enabled", node_type="acme.enabled")

        cfg_path = _write_app_config(
            tmp_path,
            plugins_cfg={
                "enabled": True,
                "items": {
                    "acme/disabled": {"enabled": False},
                    "acme/unknown": {"enabled": True},
                },
            },
        )
        app = Application(cfg_path, base_dir=tmp_path)
        app.start()
        try:
            assert app.state is LifecycleState.RUNNING
            assert not disabled_marker.exists()
            assert app.plugin_manager is not None
            assert app.plugin_manager.get_status("acme/disabled") == PluginStatus.DISABLED
            assert app.plugin_manager.get_status("acme/enabled") == PluginStatus.ACTIVE
            assert get_node_registry().has_implementation("acme.enabled")
            assert not get_node_registry().has_implementation("acme.disabled")
        finally:
            app.stop()
            assert not get_node_registry().has_implementation("acme.enabled")

    def test_additional_directories_and_dependency_order_and_reverse_shutdown(self, tmp_path: Path):
        order_log = tmp_path / "order.log"
        extra_dir = tmp_path / "extra_plugins"
        _create_plugin(
            tmp_path / "plugins",
            "child",
            plugin_id="acme/child",
            node_type="acme.child",
            dependencies=["acme/base"],
            order_log=order_log,
        )
        _create_plugin(
            extra_dir,
            "base",
            plugin_id="acme/base",
            node_type="acme.base",
            order_log=order_log,
        )

        cfg_path = _write_app_config(
            tmp_path,
            plugins_cfg={"enabled": True, "directories": ["plugins", str(extra_dir)]},
        )
        app = Application(cfg_path, base_dir=tmp_path)
        app.start()
        assert get_node_registry().has_implementation("acme.base")
        assert get_node_registry().has_implementation("acme.child")
        app.stop()

        lines = order_log.read_text(encoding="utf-8").strip().splitlines()
        assert lines == [
            "start:acme/base",
            "start:acme/child",
            "stop:acme/child",
            "stop:acme/base",
        ]

    def test_plugin_failure_does_not_block_app_or_other_plugins(self, tmp_path: Path):
        _create_plugin(tmp_path / "plugins", "bad", plugin_id="acme/bad", node_type="acme.bad", fail_register=True)
        _create_plugin(tmp_path / "plugins", "good", plugin_id="acme/good", node_type="acme.good")

        cfg_path = _write_app_config(tmp_path, plugins_cfg={"enabled": True})
        app = Application(cfg_path, base_dir=tmp_path)
        app.start()
        try:
            assert app.state is LifecycleState.RUNNING
            assert app.plugin_manager is not None
            assert app.plugin_manager.get_status("acme/bad") == PluginStatus.FAILED
            assert app.plugin_manager.get_status("acme/good") == PluginStatus.ACTIVE
            assert get_node_registry().has_implementation("acme.good")
            assert not get_node_registry().has_implementation("acme.bad")
        finally:
            app.stop()

    def test_shutdown_failure_isolated_and_idempotent(self, tmp_path: Path):
        order_log = tmp_path / "sd.log"
        _create_plugin(tmp_path / "plugins", "good", plugin_id="acme/good", node_type="acme.good", order_log=order_log)
        _create_plugin(
            tmp_path / "plugins",
            "bad_sd",
            plugin_id="acme/bad_sd",
            node_type="acme.bad_sd",
            fail_shutdown=True,
        )

        cfg_path = _write_app_config(tmp_path, plugins_cfg={"enabled": True})
        app = Application(cfg_path, base_dir=tmp_path)
        app.start()
        app.stop()
        # Idempotent second stop
        app.stop()

        assert app.state is LifecycleState.STOPPED
        assert not get_node_registry().has_implementation("acme.good")
        assert not get_node_registry().has_implementation("acme.bad_sd")
        assert get_node_registry().has_implementation("core.start")
        assert order_log.read_text(encoding="utf-8").count("stop:acme/good") == 1

    def test_repeated_start_and_no_duplicate_nodes(self, tmp_path: Path):
        _create_plugin(tmp_path / "plugins", "p1", plugin_id="acme/p1", node_type="acme.p1")
        cfg_path = _write_app_config(tmp_path, plugins_cfg={"enabled": True})
        app = Application(cfg_path, base_dir=tmp_path)

        app.start()
        app.start()  # No-op while RUNNING
        reg = get_node_registry()
        assert reg.list_registered().count("acme.p1") == 1
        app.stop()

        # Restart cycle
        app.start()
        assert reg.list_registered().count("acme.p1") == 1
        app.stop()

    def test_sigterm_sigint_triggers_clean_plugin_shutdown(self, tmp_path: Path):
        order_log = tmp_path / "sig.log"
        _create_plugin(tmp_path / "plugins", "p1", plugin_id="acme/p1", node_type="acme.p1", order_log=order_log)
        cfg_path = _write_app_config(tmp_path, plugins_cfg={"enabled": True})
        app = Application(cfg_path, base_dir=tmp_path)
        app.start()

        prev_term = signal.getsignal(signal.SIGTERM)
        prev_int = signal.getsignal(signal.SIGINT)
        try:
            def _handler(_signum, _frame):
                app.stop()

            signal.signal(signal.SIGTERM, _handler)
            signal.signal(signal.SIGINT, _handler)
            signal.raise_signal(signal.SIGTERM)
            assert app.state is LifecycleState.STOPPED
            assert not get_node_registry().has_implementation("acme.p1")
            assert "stop:acme/p1" in order_log.read_text(encoding="utf-8")
        finally:
            signal.signal(signal.SIGTERM, prev_term)
            signal.signal(signal.SIGINT, prev_int)
