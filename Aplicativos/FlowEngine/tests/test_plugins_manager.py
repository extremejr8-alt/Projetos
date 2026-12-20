"""
Tests for Phase 1.8.2: Plugin Manager and discovery.

Covers all mandatory scenarios:
- Valid plugin discovery, non-existent/empty dirs, invalid plugins/manifests
- Loading, duplicate loading, missing/incompatible/circular dependencies, load order
- Node registration, identifier conflicts, failure during load, partial rollback
- Deactivation, shutdown execution, failure during shutdown, selective node removal
- Isolated failures across independent plugins, path security (traversal/symlink),
  and compatibility with Phase 1.8.1 contracts.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from flowengine.nodes.core_nodes import register_core_nodes
from flowengine.nodes.registry import NodeRegistry
from flowengine.plugins import (
    PluginConflictError,
    PluginDependencyError,
    PluginError,
    PluginLoadError,
    PluginManager,
    PluginStatus,
    PluginValidationError,
)

_DUMMY_NODE_SRC = '''
from typing import Any
from flowengine.nodes.interface import (
    NodeConfig,
    NodeExecutionResult,
    NodeInput,
    NodeInterface,
    NodeMetadata,
    NodeOutput,
)

class _PluginNode(NodeInterface):
    def __init__(self, node_type: str = "{node_type}"):
        self._node_type = node_type

    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(type=self._node_type, name="Plugin Node", version="1")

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
'''


def _write_plugin(
    base_dir: Path,
    folder_name: str,
    *,
    plugin_id: str,
    version: str = "1.0.0",
    min_engine_version: str = "1.0.0",
    dependencies: list[tuple[str, str | None]] | None = None,
    node_types: list[str] | None = None,
    fail_on_register: bool = False,
    fail_on_shutdown: bool = False,
    entrypoint_name: str = "plugin.py",
    write_manifest: bool = True,
) -> Path:
    pdir = base_dir / folder_name
    pdir.mkdir(parents=True, exist_ok=True)

    if write_manifest:
        lines = [
            f'id: "{plugin_id}"',
            f'name: "Plugin {folder_name}"',
            f'version: "{version}"',
            f'min_engine_version: "{min_engine_version}"',
        ]
        if dependencies:
            lines.append("dependencies:")
            for dep_id, min_v in dependencies:
                lines.append(f'  - plugin_id: "{dep_id}"')
                if min_v is not None:
                    lines.append(f'    min_version: "{min_v}"')
        (pdir / "plugin.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    types_list = node_types if node_types is not None else [f"plugin.{folder_name}"]
    reg_lines = [f'        registry.register(_PluginNode("{nt}"))' for nt in types_list]
    if fail_on_register:
        reg_lines.append('        raise RuntimeError("boom during register")')
    if not reg_lines:
        reg_lines.append("        pass")

    shutdown_body = '        raise RuntimeError("boom during shutdown")' if fail_on_shutdown else "        self.shutdown_called = True"
    deps_py = ", ".join(
        f'PluginDependency(plugin_id="{d}", min_version={repr(mv)})' for d, mv in (dependencies or [])
    )

    code = (
        "from flowengine.plugins import PluginDependency, PluginInterface, PluginMetadata\n"
        + _DUMMY_NODE_SRC.format(node_type=types_list[0] if types_list else "plugin.default")
        + f"""
class TestPlugin(PluginInterface):
    def __init__(self) -> None:
        self.shutdown_called = False

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            id="{plugin_id}",
            name="Plugin {folder_name}",
            version="{version}",
            min_engine_version="{min_engine_version}",
            dependencies=[{deps_py}],
        )

    def register(self, registry) -> None:
{chr(10).join(reg_lines)}

    def shutdown(self) -> None:
{shutdown_body}
"""
    )
    (pdir / entrypoint_name).write_text(code, encoding="utf-8")
    return pdir


class TestDiscovery:
    def test_discover_valid_plugins_without_executing_code(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "alpha", plugin_id="acme/alpha", node_types=["acme.alpha"])
        # Append side-effect marker to ensure discover() does not import/execute plugin.py
        marker = tmp_path / "executed.flag"
        with (pdir / "alpha" / "plugin.py").open("a", encoding="utf-8") as fh:
            fh.write(f'\nfrom pathlib import Path\nPath("{marker}").write_text("ran")\n')

        manager = PluginManager([pdir], registry=NodeRegistry())
        found = manager.discover()

        assert len(found) == 1
        assert found[0].plugin_id == "acme/alpha"
        assert found[0].status == PluginStatus.VALIDATED
        assert not marker.exists()

    def test_discover_nonexistent_and_empty_dirs(self, tmp_path: Path):
        empty = tmp_path / "empty"
        empty.mkdir()
        manager = PluginManager([tmp_path / "missing", empty], registry=NodeRegistry())
        assert manager.discover() == []

    def test_discover_ignores_invalid_entries_and_hidden(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        pdir.mkdir()
        (pdir / ".hidden").mkdir()
        (pdir / "__pycache__").mkdir()
        (pdir / "not_a_plugin").mkdir()
        (pdir / "notes.txt").write_text("ignore", encoding="utf-8")

        manager = PluginManager([pdir], registry=NodeRegistry())
        assert manager.discover() == []

    def test_discover_invalid_manifest_marks_failed_without_crashing(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        bad = pdir / "bad"
        bad.mkdir(parents=True)
        (bad / "plugin.yaml").write_text("id: invalid_no_namespace\nname: Bad\nversion: 1.0.0\n", encoding="utf-8")
        (bad / "plugin.py").write_text("", encoding="utf-8")
        _write_plugin(pdir, "good", plugin_id="acme/good", node_types=["acme.good"])

        manager = PluginManager([pdir], registry=NodeRegistry())
        found = manager.discover()
        assert len(found) == 2
        assert manager.get_status("invalid/bad") == PluginStatus.FAILED
        assert manager.get_status("acme/good") == PluginStatus.VALIDATED

    def test_discover_avoids_duplicate_paths_and_duplicate_ids(self, tmp_path: Path):
        d1 = tmp_path / "d1"
        d2 = tmp_path / "d2"
        _write_plugin(d1, "p1", plugin_id="acme/dup", version="1.0.0")
        _write_plugin(d2, "p1_copy", plugin_id="acme/dup", version="2.0.0")

        manager = PluginManager([d1, d1, d2], registry=NodeRegistry())
        found = manager.discover()
        assert len(found) == 1
        assert found[0].metadata is not None
        assert found[0].metadata.version == "1.0.0"

    def test_discover_path_traversal_and_symlink_outside_blocked(self, tmp_path: Path):
        authorized = tmp_path / "authorized"
        outside = tmp_path / "outside"
        authorized.mkdir()
        _write_plugin(outside, "evil", plugin_id="evil/plugin")

        link_path = authorized / "evil_link"
        try:
            os.symlink(outside / "evil", link_path)
        except OSError:
            pytest.skip("Symlinks not supported in this environment")

        manager = PluginManager([authorized], registry=NodeRegistry())
        found = manager.discover()
        assert found == []


class TestLoadingAndDependencies:
    def test_load_plugin_registers_nodes(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "alpha", plugin_id="acme/alpha", node_types=["acme.alpha"])
        reg = NodeRegistry()
        manager = PluginManager([pdir], registry=reg)
        manager.discover()

        rec = manager.load_plugin("acme/alpha")
        assert rec.status == PluginStatus.ACTIVE
        assert reg.has_implementation("acme.alpha")
        assert rec.registered_nodes == ["acme.alpha"]

    def test_load_plugin_without_manifest_uses_instance_metadata(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(
            pdir,
            "nomanifest",
            plugin_id="acme/nomanifest",
            node_types=["acme.nomanifest"],
            entrypoint_name="__init__.py",
            write_manifest=False,
        )
        reg = NodeRegistry()
        manager = PluginManager([pdir], registry=reg)
        manager.discover()

        rec = manager.load_plugin("local/nomanifest")
        assert rec.plugin_id == "acme/nomanifest"
        assert rec.status == PluginStatus.ACTIVE
        assert reg.has_implementation("acme.nomanifest")

    def test_duplicate_load_rejected(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "alpha", plugin_id="acme/alpha")
        manager = PluginManager([pdir], registry=NodeRegistry())
        manager.discover()
        manager.load_plugin("acme/alpha")

        with pytest.raises(PluginConflictError):
            manager.load_plugin("acme/alpha")

    def test_missing_dependency_rejected(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(
            pdir,
            "app",
            plugin_id="acme/app",
            dependencies=[("acme/missing", "1.0.0")],
        )
        manager = PluginManager([pdir], registry=NodeRegistry())
        manager.discover()

        with pytest.raises(PluginDependencyError, match="missing required dependency"):
            manager.load_plugin("acme/app")
        assert manager.get_status("acme/app") == PluginStatus.FAILED

    def test_incompatible_dependency_and_engine_version_rejected(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "base", plugin_id="acme/base", version="1.0.0", node_types=["acme.base"])
        _write_plugin(
            pdir,
            "app",
            plugin_id="acme/app",
            dependencies=[("acme/base", "2.0.0")],
            node_types=["acme.app"],
        )
        _write_plugin(
            pdir,
            "future",
            plugin_id="acme/future",
            min_engine_version="9.0.0",
            node_types=["acme.future"],
        )
        manager = PluginManager([pdir], registry=NodeRegistry(), engine_version="1.0.0")
        manager.discover()

        with pytest.raises(PluginDependencyError, match=">= 2.0.0"):
            manager.load_plugin("acme/app")
        with pytest.raises(PluginDependencyError, match="FlowEngine >= 9.0.0"):
            manager.load_plugin("acme/future")

    def test_circular_dependency_detected(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "a", plugin_id="acme/a", dependencies=[("acme/b", None)], node_types=["acme.a"])
        _write_plugin(pdir, "b", plugin_id="acme/b", dependencies=[("acme/a", None)], node_types=["acme.b"])
        manager = PluginManager([pdir], registry=NodeRegistry())
        manager.discover()

        with pytest.raises(PluginDependencyError, match="Circular dependency"):
            manager.resolve_load_order()
        with pytest.raises(PluginDependencyError, match="Circular dependency"):
            manager.load_plugin("acme/a")

    def test_dependency_load_order_and_load_all(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(
            pdir,
            "z_child",
            plugin_id="acme/child",
            dependencies=[("acme/base", "1.0.0")],
            node_types=["acme.child"],
        )
        _write_plugin(pdir, "a_base", plugin_id="acme/base", version="1.2.0", node_types=["acme.base"])

        reg = NodeRegistry()
        manager = PluginManager([pdir], registry=reg)
        manager.discover()
        order = manager.resolve_load_order()
        assert order.index("acme/base") < order.index("acme/child")

        records = manager.load_all()
        assert records["acme/base"].status == PluginStatus.ACTIVE
        assert records["acme/child"].status == PluginStatus.ACTIVE
        assert reg.has_implementation("acme.base")
        assert reg.has_implementation("acme.child")

    def test_node_conflict_and_partial_registration_rollback(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(
            pdir,
            "partial",
            plugin_id="acme/partial",
            node_types=["acme.first", "acme.second"],
            fail_on_register=True,
        )
        reg = NodeRegistry()
        manager = PluginManager([pdir], registry=reg)
        manager.discover()

        with pytest.raises(PluginLoadError, match="boom during register"):
            manager.load_plugin("acme/partial")

        assert manager.get_status("acme/partial") == PluginStatus.FAILED
        assert not reg.has_implementation("acme.first")
        assert not reg.has_implementation("acme.second")

    def test_node_type_conflict_with_existing_plugin_rolled_back(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "p1", plugin_id="acme/p1", node_types=["acme.shared"])
        _write_plugin(pdir, "p2", plugin_id="acme/p2", node_types=["acme.unique", "acme.shared"])
        reg = NodeRegistry()
        manager = PluginManager([pdir], registry=reg)
        manager.discover()
        manager.load_plugin("acme/p1")

        with pytest.raises(PluginConflictError):
            manager.load_plugin("acme/p2")

        assert reg.has_implementation("acme.shared")
        assert not reg.has_implementation("acme.unique")

    def test_independent_plugins_isolated_on_failure(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "bad", plugin_id="acme/bad", fail_on_register=True, node_types=["acme.bad"])
        _write_plugin(pdir, "good", plugin_id="acme/good", node_types=["acme.good"])
        reg = NodeRegistry()
        manager = PluginManager([pdir], registry=reg)
        manager.discover()

        records = manager.load_all()
        assert records["acme/bad"].status == PluginStatus.FAILED
        assert records["acme/good"].status == PluginStatus.ACTIVE
        assert reg.has_implementation("acme.good")
        assert not reg.has_implementation("acme.bad")


class TestDeactivationAndUnloading:
    def test_disable_runs_shutdown_and_selectively_removes_nodes(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "p1", plugin_id="acme/p1", node_types=["acme.p1_a", "acme.p1_b"])
        _write_plugin(pdir, "p2", plugin_id="acme/p2", node_types=["acme.p2"])

        reg = NodeRegistry()
        register_core_nodes(reg)
        manager = PluginManager([pdir], registry=reg)
        manager.discover()
        manager.load_all()

        instance_p1 = manager.get_plugin("acme/p1").instance
        rec = manager.disable_plugin("acme/p1")

        assert rec.status == PluginStatus.DISABLED
        assert instance_p1.shutdown_called is True
        assert not reg.has_implementation("acme.p1_a")
        assert not reg.has_implementation("acme.p1_b")
        assert reg.has_implementation("acme.p2")
        assert reg.has_implementation("core.start")

    def test_shutdown_failure_isolated_still_removes_nodes(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "bad_sd", plugin_id="acme/bad_sd", fail_on_shutdown=True, node_types=["acme.bad_sd"])
        _write_plugin(pdir, "good", plugin_id="acme/good", node_types=["acme.good"])

        reg = NodeRegistry()
        manager = PluginManager([pdir], registry=reg)
        manager.discover()
        manager.load_all()

        rec = manager.disable_plugin("acme/bad_sd")
        assert rec.status == PluginStatus.DISABLED
        assert rec.error is not None and "boom during shutdown" in rec.error
        assert not reg.has_implementation("acme.bad_sd")
        assert reg.has_implementation("acme.good")

        manager.shutdown_all()
        assert manager.get_status("acme/good") == PluginStatus.DISABLED

    def test_unload_purges_sys_modules_and_invalid_state_rejected(self, tmp_path: Path):
        pdir = tmp_path / "plugins"
        _write_plugin(pdir, "p1", plugin_id="acme/p1", node_types=["acme.p1"])
        reg = NodeRegistry()
        manager = PluginManager([pdir], registry=reg)
        manager.discover()

        with pytest.raises(PluginError, match="Cannot disable"):
            manager.disable_plugin("acme/p1")

        rec = manager.load_plugin("acme/p1")
        mod_names = list(rec.module_names)
        assert mod_names and all(m in sys.modules for m in mod_names)

        manager.unload_plugin("acme/p1")
        assert rec.status == PluginStatus.DISABLED
        assert rec.instance is None
        assert all(m not in sys.modules for m in mod_names)
        assert not reg.has_implementation("acme.p1")

    def test_unauthorized_path_load_blocked(self, tmp_path: Path):
        auth = tmp_path / "auth"
        auth.mkdir()
        outside = tmp_path / "outside"
        _write_plugin(outside, "evil", plugin_id="evil/p")

        manager = PluginManager([auth], registry=NodeRegistry())
        # Inject an unauthorized record directly to verify load-time guard
        from flowengine.plugins.manager import PluginRecord

        manager._records["evil/p"] = PluginRecord(
            plugin_id="evil/p",
            status=PluginStatus.DISCOVERED,
            path=outside / "evil",
            entrypoint=outside / "evil" / "plugin.py",
        )
        with pytest.raises(PluginLoadError, match="Unauthorized plugin path"):
            manager.load_plugin("evil/p")
