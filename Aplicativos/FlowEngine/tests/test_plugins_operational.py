"""
Tests for Phase 1.8.4: Operational management of plugins in PluginManager.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
import yaml

from flowengine.core import Application, LifecycleState
from flowengine.nodes import register_core_nodes
from flowengine.nodes.interface import (
    NodeConfig,
    NodeExecutionResult,
    NodeInput,
    NodeInterface,
    NodeMetadata,
    NodeOutput,
)
from flowengine.nodes.registry import NodeRegistry, reset_node_registry
from flowengine.plugins import (
    PluginActivationResponse,
    PluginDeactivationResponse,
    PluginManager,
    PluginQueryResponse,
    PluginStatus,
)
from flowengine.runtime.engine import WorkflowEngine
from flowengine.workflow import load_workflow_from_content


@pytest.fixture(autouse=True)
def _isolated_registry():
    reset_node_registry()
    yield
    reset_node_registry()


def _create_plugin(
    plugin_root: Path,
    folder: str,
    *,
    plugin_id: str,
    version: str = "1.0.0",
    min_engine_version: str = "1.0.0",
    node_types: list[str] | None = None,
    dependencies: list[tuple[str, str | None]] | None = None,
    order_log: Path | None = None,
    bad_import: bool = False,
    fail_register_after_first: bool = False,
    fail_shutdown: bool = False,
    slow_register_sec: float = 0.0,
) -> Path:
    pdir = plugin_root / folder
    pdir.mkdir(parents=True, exist_ok=True)

    deps_yaml = []
    deps_py_parts = []
    for dep_id, min_v in dependencies or []:
        entry: dict[str, Any] = {"plugin_id": dep_id}
        if min_v is not None:
            entry["min_version"] = min_v
            deps_py_parts.append(f'PluginDependency(plugin_id="{dep_id}", min_version="{min_v}")')
        else:
            deps_py_parts.append(f'PluginDependency(plugin_id="{dep_id}")')
        deps_yaml.append(entry)

    manifest: dict[str, Any] = {
        "id": plugin_id,
        "name": f"Plugin {folder}",
        "version": version,
        "min_engine_version": min_engine_version,
    }
    if deps_yaml:
        manifest["dependencies"] = deps_yaml
    (pdir / "plugin.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")

    if bad_import:
        (pdir / "plugin.py").write_text("raise ImportError('broken import')\n", encoding="utf-8")
        return pdir

    nts = node_types if node_types is not None else [f"plugin.{folder}"]
    reg_lines = []
    if slow_register_sec > 0:
        reg_lines.append(f"        time.sleep({slow_register_sec})")
    for idx, nt in enumerate(nts):
        reg_lines.append(f'        registry.register(_OpTestNode("{nt}"))')
        if fail_register_after_first and idx == 0:
            reg_lines.append('        raise RuntimeError("partial register failure")')
    if order_log is not None:
        reg_lines.append(
            f'        with open("{order_log}", "a", encoding="utf-8") as f: f.write("start:{plugin_id}\\n")'
        )
    if not reg_lines:
        reg_lines.append("        pass")

    sd_lines = []
    if fail_shutdown:
        sd_lines.append('        raise RuntimeError("shutdown boom")')
    elif order_log is not None:
        sd_lines.append(
            f'        with open("{order_log}", "a", encoding="utf-8") as f: f.write("stop:{plugin_id}\\n")'
        )
    else:
        sd_lines.append("        pass")

    plugin_py = f"""
import time
from typing import Any
from flowengine.plugins import PluginDependency, PluginInterface, PluginMetadata
from flowengine.nodes.interface import (
    NodeConfig, NodeExecutionResult, NodeInput, NodeInterface, NodeMetadata, NodeOutput,
)

class _OpTestNode(NodeInterface):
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
        return NodeExecutionResult(status="completed", output_data={{"node": self._nt}})

class OpTestPlugin(PluginInterface):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            id="{plugin_id}",
            name="Plugin {folder}",
            version="{version}",
            min_engine_version="{min_engine_version}",
            dependencies=[{", ".join(deps_py_parts)}],
        )
    def register(self, registry) -> None:
{chr(10).join(reg_lines)}
    def shutdown(self) -> None:
{chr(10).join(sd_lines)}
"""
    (pdir / "plugin.py").write_text(plugin_py, encoding="utf-8")
    return pdir


class TestQueries:
    def test_queries_and_immutability_without_state_mutation(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _create_plugin(pdir, "base", plugin_id="acme/base", node_types=["acme.base"])
        _create_plugin(
            pdir,
            "child",
            plugin_id="acme/child",
            node_types=["acme.child"],
            dependencies=[("acme/base", "1.0.0")],
        )
        (pdir / "broken").mkdir()
        (pdir / "broken" / "plugin.yaml").write_text("id: invalid_no_slash\n", encoding="utf-8")
        (pdir / "broken" / "plugin.py").write_text("", encoding="utf-8")

        reg = NodeRegistry()
        pm = PluginManager([pdir], registry=reg)
        pm.discover()
        pm.set_configured_enabled("acme/child", False)

        # Query before activation
        all_q = pm.list_plugins_query()
        assert set(all_q.keys()) == {"acme/base", "acme/child", "invalid/broken"}
        assert all(isinstance(v, PluginQueryResponse) for v in all_q.values())

        # State unchanged by queries
        assert pm.get_status("acme/base") == PluginStatus.VALIDATED
        assert pm.get_status("invalid/broken") == PluginStatus.FAILED
        assert pm.get_plugin_query("nonexistent/plugin") is None

        # Metadata, nodes, dependencies, errors, config
        assert pm.get_metadata("acme/child") is not None
        assert pm.get_metadata("acme/child").id == "acme/child"
        assert pm.get_nodes("acme/base") == ()
        assert len(pm.get_dependencies("acme/child")) == 1
        assert pm.get_dependencies("acme/child")[0].plugin_id == "acme/base"
        assert pm.get_errors("invalid/broken") is not None
        assert pm.get_errors("acme/base") is None
        assert pm.is_enabled_in_config("acme/child") is False
        assert pm.is_enabled_in_config("acme/base") is True
        assert pm.is_enabled_in_config("nonexistent/plugin") is None

        # Activate base and verify query reflects ACTIVE & nodes
        resp = pm.activate_plugin("acme/base")
        assert resp.success is True
        q_base = pm.get_plugin_query("acme/base")
        assert q_base is not None
        assert q_base.status == PluginStatus.ACTIVE
        assert q_base.nodes_registered == ("acme.base",)
        assert pm.get_nodes("acme/base") == ("acme.base",)
        assert len(pm.list_by_status(PluginStatus.ACTIVE)) == 1
        assert len(pm.list_by_status(PluginStatus.FAILED)) == 1

        # Immutable response cannot be mutated
        with pytest.raises(Exception):
            q_base.status = PluginStatus.DISABLED  # type: ignore[misc]


class TestOperationalActivation:
    def test_activate_discovered_and_dependency_without_unrelated(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _create_plugin(pdir, "base", plugin_id="acme/base", node_types=["acme.base"])
        _create_plugin(
            pdir,
            "child",
            plugin_id="acme/child",
            node_types=["acme.child"],
            dependencies=[("acme/base", "1.0.0")],
        )
        _create_plugin(pdir, "other", plugin_id="acme/other", node_types=["acme.other"])

        reg = NodeRegistry()
        pm = PluginManager([pdir], registry=reg)
        pm.discover()

        res = pm.activate_plugin("acme/child")
        assert isinstance(res, PluginActivationResponse)
        assert res.success is True
        assert res.previous_status == PluginStatus.VALIDATED
        assert res.new_status == PluginStatus.ACTIVE
        assert pm.get_status("acme/base") == PluginStatus.ACTIVE
        assert pm.get_status("acme/child") == PluginStatus.ACTIVE
        # Unrelated plugin stays unactivated
        assert pm.get_status("acme/other") == PluginStatus.VALIDATED
        assert not reg.has_implementation("acme.other")

        # Duplicate activation refused
        dup = pm.activate_plugin("acme/child")
        assert dup.success is False
        assert "already" in dup.message

    def test_activation_failures_and_rollback(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _create_plugin(
            pdir,
            "missing_dep",
            plugin_id="acme/missing_dep",
            dependencies=[("acme/ghost", None)],
        )
        _create_plugin(pdir, "old_base", plugin_id="acme/old_base", version="1.0.0")
        _create_plugin(
            pdir,
            "incompat",
            plugin_id="acme/incompat",
            dependencies=[("acme/old_base", "2.0.0")],
        )
        _create_plugin(pdir, "bad_imp", plugin_id="acme/bad_imp", bad_import=True)
        _create_plugin(
            pdir,
            "partial",
            plugin_id="acme/partial",
            node_types=["acme.p1", "acme.p2"],
            fail_register_after_first=True,
        )

        reg = NodeRegistry()
        pm = PluginManager([pdir], registry=reg)
        pm.discover()

        r_missing = pm.activate_plugin("acme/missing_dep")
        assert r_missing.success is False
        assert "not discovered" in r_missing.message

        r_incompat = pm.activate_plugin("acme/incompat")
        assert r_incompat.success is False
        assert pm.get_status("acme/incompat") == PluginStatus.FAILED

        r_imp = pm.activate_plugin("acme/bad_imp")
        assert r_imp.success is False
        assert pm.get_status("acme/bad_imp") == PluginStatus.FAILED
        assert pm.get_errors("acme/bad_imp") is not None

        r_part = pm.activate_plugin("acme/partial")
        assert r_part.success is False
        assert pm.get_status("acme/partial") == PluginStatus.FAILED
        # Partial registration rolled back
        assert not reg.has_implementation("acme.p1")
        assert not reg.has_implementation("acme.p2")


class TestOperationalDeactivation:
    def test_deactivate_selective_and_core_preserved(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _create_plugin(pdir, "p1", plugin_id="acme/p1", node_types=["acme.p1"])
        _create_plugin(pdir, "p2", plugin_id="acme/p2", node_types=["acme.p2"])

        reg = NodeRegistry()
        register_core_nodes(reg)
        pm = PluginManager([pdir], registry=reg)
        pm.discover()
        pm.load_all()

        res = pm.deactivate_plugin("acme/p1")
        assert isinstance(res, PluginDeactivationResponse)
        assert res.success is True
        assert res.previous_status == PluginStatus.ACTIVE
        assert res.new_status == PluginStatus.DISABLED
        assert res.nodes_removed == ("acme.p1",)
        assert not reg.has_implementation("acme.p1")
        assert reg.has_implementation("acme.p2")
        assert reg.has_implementation("core.start")

        # Already disabled
        res_again = pm.deactivate_plugin("acme/p1")
        assert res_again.success is False

        # Nonexistent
        res_none = pm.deactivate_plugin("acme/unknown")
        assert res_none.success is False

        # Can reactivate operationally
        re_act = pm.activate_plugin("acme/p1")
        assert re_act.success is True
        assert reg.has_implementation("acme.p1")

    def test_reverse_dependency_refused_by_default_and_cascade_supported(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        order_log = tmp_path / "cascade.log"
        _create_plugin(pdir, "base", plugin_id="acme/base", node_types=["acme.base"], order_log=order_log)
        _create_plugin(
            pdir,
            "mid",
            plugin_id="acme/mid",
            node_types=["acme.mid"],
            dependencies=[("acme/base", None)],
            order_log=order_log,
        )
        _create_plugin(
            pdir,
            "top",
            plugin_id="acme/top",
            node_types=["acme.top"],
            dependencies=[("acme/mid", None)],
            order_log=order_log,
        )
        _create_plugin(pdir, "indep", plugin_id="acme/indep", node_types=["acme.indep"], order_log=order_log)

        reg = NodeRegistry()
        pm = PluginManager([pdir], registry=reg)
        pm.discover()
        pm.load_all()

        # Refused by default when active dependents exist
        refused = pm.deactivate_plugin("acme/base")
        assert refused.success is False
        assert "active dependent" in refused.message
        assert pm.get_status("acme/base") == PluginStatus.ACTIVE
        assert reg.has_implementation("acme.base")

        # Cascade deactivates in reverse dependency order, preserving independent plugin
        casc = pm.deactivate_plugin("acme/base", cascade=True)
        assert casc.success is True
        assert pm.get_status("acme/top") == PluginStatus.DISABLED
        assert pm.get_status("acme/mid") == PluginStatus.DISABLED
        assert pm.get_status("acme/base") == PluginStatus.DISABLED
        assert pm.get_status("acme/indep") == PluginStatus.ACTIVE
        assert reg.has_implementation("acme.indep")

        stop_lines = [l for l in order_log.read_text(encoding="utf-8").splitlines() if l.startswith("stop:")]
        assert stop_lines == ["stop:acme/top", "stop:acme/mid", "stop:acme/base"]

    def test_shutdown_error_isolated(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _create_plugin(pdir, "bad_sd", plugin_id="acme/bad_sd", node_types=["acme.bad_sd"], fail_shutdown=True)

        reg = NodeRegistry()
        pm = PluginManager([pdir], registry=reg)
        pm.discover()
        pm.activate_plugin("acme/bad_sd")

        res = pm.deactivate_plugin("acme/bad_sd")
        assert res.success is True
        assert res.shutdown_error is not None
        assert res.new_status == PluginStatus.DISABLED
        assert not reg.has_implementation("acme.bad_sd")


class TestOperationalSafetyAndConcurrency:
    def test_refuse_deactivation_while_workflow_uses_plugin_node(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _create_plugin(pdir, "p1", plugin_id="acme/p1", node_types=["acme.p1"])

        reg = NodeRegistry()
        register_core_nodes(reg)
        pm = PluginManager([pdir], registry=reg)
        pm.discover()
        pm.activate_plugin("acme/p1")

        started = threading.Event()
        release = threading.Event()

        class BlockingNode(NodeInterface):
            @property
            def metadata(self) -> NodeMetadata:
                return NodeMetadata(type="acme.p1", name="Blocking", version="1")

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
                started.set()
                release.wait(timeout=5.0)
                return NodeExecutionResult(status="completed", output_data={"ok": True})

        reg.register(BlockingNode(), replace=True)

        wf_yaml = """
id: wf-in-flight
name: In Flight Test
version: "1"
nodes:
  - id: n1
    type: core.start
    config: {}
  - id: n2
    type: acme.p1
    config: {}
  - id: n3
    type: core.end
    config: {}
connections:
  - from: n1
    to: n2
  - from: n2
    to: n3
"""
        wf = load_workflow_from_content(wf_yaml, validate_semantics=False)
        engine = WorkflowEngine(registry=reg)

        results: list[Any] = []

        def _run():
            results.append(engine.execute_sync(wf))

        t = threading.Thread(target=_run)
        t.start()
        assert started.wait(timeout=3.0)

        # While workflow is running, deactivation must be refused
        blocked = pm.deactivate_plugin("acme/p1")
        assert blocked.success is False
        assert "currently in use" in blocked.message
        assert pm.get_status("acme/p1") == PluginStatus.ACTIVE
        assert reg.has_implementation("acme.p1")

        # Let workflow finish cleanly
        release.set()
        t.join(timeout=5.0)
        assert len(results) == 1
        assert results[0].status == "completed"

        # Now deactivation succeeds
        after = pm.deactivate_plugin("acme/p1")
        assert after.success is True
        assert not reg.has_implementation("acme.p1")

    def test_concurrent_activations_deactivations_and_queries(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _create_plugin(
            pdir,
            "conc",
            plugin_id="acme/conc",
            node_types=["acme.conc"],
            slow_register_sec=0.05,
        )

        reg = NodeRegistry()
        pm = PluginManager([pdir], registry=reg)
        pm.discover()

        # Concurrent activations: only one succeeds, no duplicate registration
        with ThreadPoolExecutor(max_workers=4) as pool:
            act_results = list(pool.map(lambda _: pm.activate_plugin("acme/conc"), range(4)))
        assert sum(1 for r in act_results if r.success) == 1
        assert reg.list_registered().count("acme.conc") == 1

        # Concurrent deactivations: only one succeeds
        with ThreadPoolExecutor(max_workers=4) as pool:
            deact_results = list(pool.map(lambda _: pm.deactivate_plugin("acme/conc"), range(4)))
        assert sum(1 for r in deact_results if r.success) == 1
        assert not reg.has_implementation("acme.conc")

        # Concurrent activate + deactivate + query
        def _op(idx: int):
            if idx % 3 == 0:
                return pm.activate_plugin("acme/conc")
            if idx % 3 == 1:
                return pm.deactivate_plugin("acme/conc")
            return pm.get_plugin_query("acme/conc")

        with ThreadPoolExecutor(max_workers=6) as pool:
            mixed = list(pool.map(_op, range(12)))
        assert all(m is not None for m in mixed)
        assert reg.list_registered().count("acme.conc") <= 1


class TestRegressionWithApplication:
    def test_operational_changes_do_not_persist_to_yaml_on_restart(self, tmp_path: Path):
        cfg_dir = tmp_path / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "logging.yaml").write_text(
            yaml.safe_dump(
                {
                    "version": 1,
                    "handlers": {"c": {"class": "logging.NullHandler"}},
                    "root": {"level": "INFO", "handlers": ["c"]},
                }
            ),
            encoding="utf-8",
        )
        cfg_path = cfg_dir / "settings.yaml"
        initial_yaml = yaml.safe_dump(
            {
                "project": {"name": "FlowEngine", "version": "0.1.0"},
                "api": {"host": "127.0.0.1", "port": 8000},
                "storage": {"sqlite_path": "data/test.db"},
                "logging": {"config_path": "config/logging.yaml", "file_path": "logs/test.log"},
                "execution": {"enabled": False},
                "plugins": {"enabled": True, "auto_load": True},
            }
        )
        cfg_path.write_text(initial_yaml, encoding="utf-8")
        _create_plugin(tmp_path / "plugins", "p1", plugin_id="acme/p1", node_types=["acme.p1"])

        app = Application(cfg_path, base_dir=tmp_path)
        app.start()
        assert app.state is LifecycleState.RUNNING
        assert app.settings is not None
        assert app.settings.execution.enabled is False
        assert app.plugin_manager is not None
        assert app.plugin_manager.get_status("acme/p1") == PluginStatus.ACTIVE

        # Operationally deactivate
        deact = app.plugin_manager.deactivate_plugin("acme/p1")
        assert deact.success is True
        assert app.plugin_manager.get_status("acme/p1") == PluginStatus.DISABLED
        # YAML untouched
        assert cfg_path.read_text(encoding="utf-8") == initial_yaml
        app.stop()

        # Restart follows YAML again (acme/p1 becomes ACTIVE)
        app2 = Application(cfg_path, base_dir=tmp_path)
        app2.start()
        try:
            assert app2.plugin_manager is not None
            assert app2.plugin_manager.get_status("acme/p1") == PluginStatus.ACTIVE
        finally:
            app2.stop()

    def test_db_running_execution_blocks_plugin_deactivation(self, tmp_path: Path):
        cfg_dir = tmp_path / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "logging.yaml").write_text(
            yaml.safe_dump(
                {
                    "version": 1,
                    "handlers": {"c": {"class": "logging.NullHandler"}},
                    "root": {"level": "INFO", "handlers": ["c"]},
                }
            ),
            encoding="utf-8",
        )
        cfg_path = cfg_dir / "settings.yaml"
        cfg_path.write_text(
            yaml.safe_dump(
                {
                    "project": {"name": "FlowEngine", "version": "0.1.0"},
                    "api": {"host": "127.0.0.1", "port": 8000},
                    "storage": {"sqlite_path": "data/test.db"},
                    "logging": {"config_path": "config/logging.yaml", "file_path": "logs/test.log"},
                    "execution": {"enabled": False},
                    "plugins": {"enabled": True, "auto_load": True},
                }
            ),
            encoding="utf-8",
        )
        _create_plugin(tmp_path / "plugins", "p1", plugin_id="acme/p1", node_types=["acme.p1"])

        app = Application(cfg_path, base_dir=tmp_path)
        app.start()
        try:
            assert app.database is not None and app.database.repositories is not None
            assert app.plugin_manager is not None
            repo = app.database.repositories

            wf_yaml = yaml.safe_dump(
                {
                    "id": "wf-db-active",
                    "name": "DB Active",
                    "version": "1",
                    "nodes": [
                        {"id": "n1", "type": "core.start", "config": {}},
                        {"id": "n2", "type": "acme.p1", "config": {}},
                        {"id": "n3", "type": "core.end", "config": {}},
                    ],
                    "connections": [
                        {"from": "n1", "to": "n2"},
                        {"from": "n2", "to": "n3"},
                    ],
                }
            )
            wf = repo.create_workflow("wf-db-active", wf_yaml, validate=False)
            ex = repo.create_execution(wf["id"])
            repo.set_execution_status(ex["id"], "running")

            blocked = app.plugin_manager.deactivate_plugin("acme/p1")
            assert blocked.success is False
            assert "currently in use" in blocked.message
            assert app.plugin_manager.get_status("acme/p1") == PluginStatus.ACTIVE

            repo.set_execution_status(ex["id"], "completed")
            allowed = app.plugin_manager.deactivate_plugin("acme/p1")
            assert allowed.success is True
            assert app.plugin_manager.get_status("acme/p1") == PluginStatus.DISABLED
        finally:
            app.stop()
