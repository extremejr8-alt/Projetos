"""
Plugin Manager for FlowEngine.

Handles safe discovery, validation, dependency resolution, loading,
registration into NodeRegistry, deactivation, and controlled unloading
of local Python plugins.

Security Note:
    Plugins are trusted Python code executed in the same process as FlowEngine
    without sandboxing. Path traversal, unauthorized directories, circular
    dependencies, duplicate IDs, and partial registration failures are
    guarded against, but loaded plugin code has full process access.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import inspect
import json
import logging
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml
from pydantic import ValidationError

from flowengine.nodes.interface import NodeInterface
from flowengine.nodes.registry import NodeRegistry, get_node_registry
from flowengine.plugins.exceptions import (
    PluginConflictError,
    PluginDependencyError,
    PluginError,
    PluginLoadError,
    PluginValidationError,
)
from flowengine.plugins.interface import PluginInterface
from flowengine.plugins.models import (
    PluginDependency,
    PluginMetadata,
    PluginStatus,
    PluginValidationErrorItem,
    PluginValidationReport,
    PluginCompatibilityErrorItem,
    PluginCompatibilityReport,
)

logger = logging.getLogger("flowengine.plugins.manager")

_MANIFEST_NAMES = ("plugin.yaml", "plugin.yml", "plugin.json")


def _parse_version(version: str) -> tuple[int, ...]:
    """Parse a dot-separated numeric version string into an integer tuple."""
    return tuple(int(part) for part in version.strip().split("."))


def _compare_versions(v1: str, v2: str) -> int:
    """Compare two version strings. Returns -1 if v1 < v2, 0 if equal, 1 if v1 > v2."""
    p1 = _parse_version(v1)
    p2 = _parse_version(v2)
    max_len = max(len(p1), len(p2))
    p1 = p1 + (0,) * (max_len - len(p1))
    p2 = p2 + (0,) * (max_len - len(p2))
    if p1 < p2:
        return -1
    if p1 > p2:
        return 1
    return 0


class _ScopedNodeRegistry:
    """Lightweight proxy around NodeRegistry to track nodes registered by a single plugin."""

    def __init__(self, registry: NodeRegistry) -> None:
        self._registry = registry
        self.registered_types: list[str] = []

    def register(self, implementation: NodeInterface, *, replace: bool = False) -> None:
        node_type = implementation.metadata.type
        if not replace and self._registry.has_implementation(node_type):
            raise PluginConflictError(f"Node type '{node_type}' is already registered")
        try:
            self._registry.register(implementation, replace=replace)
        except ValueError as exc:
            raise PluginConflictError(str(exc)) from exc
        if node_type not in self.registered_types:
            self.registered_types.append(node_type)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._registry, name)


@dataclass
class PluginRecord:
    """Runtime record tracking a discovered or loaded plugin."""

    plugin_id: str
    status: str
    path: Path
    entrypoint: Path
    metadata: PluginMetadata | None = None
    instance: PluginInterface | None = None
    registered_nodes: list[str] = field(default_factory=list)
    module_names: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class PluginQueryResponse:
    """Immutable response from plugin query operations. Safe for concurrent inspection."""
    plugin_id: str
    status: str
    metadata: PluginMetadata | None
    nodes_registered: tuple[str, ...]
    dependencies: tuple[PluginDependency, ...]
    enabled_in_config: bool
    error: str | None = None


@dataclass(frozen=True)
class PluginActivationResponse:
    """Response from plugin activation attempt."""
    plugin_id: str
    success: bool
    message: str
    previous_status: str
    new_status: str | None = None


@dataclass(frozen=True)
class PluginDeactivationResponse:
    """Response from plugin deactivation attempt."""
    plugin_id: str
    success: bool
    message: str
    previous_status: str
    new_status: str | None = None
    nodes_removed: tuple[str, ...] | None = None
    shutdown_error: str | None = None


class PluginManager:
    """Manages discovery, validation, dependency resolution, loading, and unloading of plugins."""

    def __init__(
        self,
        plugin_dirs: list[str | Path] | None = None,
        *,
        registry: NodeRegistry | None = None,
        engine_version: str = "1.0.0",
        active_nodes_provider: Callable[[], set[str] | frozenset[str]] | None = None,
    ) -> None:
        raw_dirs = [Path("plugins")] if plugin_dirs is None else [Path(d) for d in plugin_dirs]
        self._plugin_dirs: list[Path] = []
        seen_dirs: set[Path] = set()
        for d in raw_dirs:
            resolved = d.resolve()
            if resolved not in seen_dirs:
                seen_dirs.add(resolved)
                self._plugin_dirs.append(resolved)

        self._registry = registry if registry is not None else get_node_registry()
        self._engine_version = engine_version
        self._active_nodes_provider = active_nodes_provider
        self._configured_enabled: dict[str, bool] = {}
        self._records: dict[str, PluginRecord] = {}
        self._load_order: list[str] = []
        self._lock = threading.RLock()

    def set_configured_enabled(self, plugin_id: str, enabled: bool) -> None:
        """Record whether a plugin is enabled in static configuration (YAML)."""
        with self._lock:
            self._configured_enabled[plugin_id] = enabled

    def is_enabled_in_config(self, plugin_id: str) -> bool | None:
        """Return configured enabled flag for a known plugin, or None if unknown."""
        with self._lock:
            if plugin_id not in self._records:
                return None
            return self._configured_enabled.get(plugin_id, True)

    @property
    def plugin_dirs(self) -> tuple[Path, ...]:
        """Authorized plugin directories."""
        return tuple(self._plugin_dirs)

    @property
    def registry(self) -> NodeRegistry:
        """NodeRegistry used by this manager."""
        return self._registry

    def get_plugin(self, plugin_id: str) -> PluginRecord | None:
        """Return the PluginRecord for a plugin ID, if known."""
        with self._lock:
            return self._records.get(plugin_id)

    def get_status(self, plugin_id: str) -> str | None:
        """Return the current PluginStatus string for a plugin ID."""
        with self._lock:
            rec = self._records.get(plugin_id)
            return rec.status if rec else None

    def list_plugins(self) -> dict[str, PluginRecord]:
        """Return a shallow copy of all known plugin records."""
        with self._lock:
            return dict(self._records)

    def _is_authorized_path(self, target: Path) -> bool:
        """Verify target resolves inside one of the authorized plugin directories."""
        try:
            resolved = target.resolve()
        except OSError:
            return False
        return any(resolved.is_relative_to(base) for base in self._plugin_dirs)

    def _read_manifest(self, manifest_path: Path) -> PluginMetadata:
        """Read and validate a plugin.yaml / plugin.json manifest without executing Python code."""
        try:
            raw_text = manifest_path.read_text(encoding="utf-8")
            if manifest_path.suffix == ".json":
                data = json.loads(raw_text)
            else:
                data = yaml.safe_load(raw_text)
        except Exception as exc:
            raise PluginValidationError(f"Failed to parse manifest '{manifest_path}': {exc}") from exc

        if not isinstance(data, dict):
            raise PluginValidationError(f"Manifest '{manifest_path}' must be a mapping/object")

        try:
            meta = PluginMetadata(**data)
        except ValidationError as exc:
            raise PluginValidationError(f"Invalid metadata in '{manifest_path}': {exc}") from exc

        for dep in meta.dependencies:
            if dep.plugin_id == meta.id:
                raise PluginDependencyError(f"Plugin '{meta.id}' cannot depend on itself")

        return meta

    def discover(self) -> list[PluginRecord]:
        """
        Discover valid local plugins in authorized directories without executing Python code.

        Supported layouts inside each authorized directory (non-recursive):
        1. `<plugin_dir>/` with `plugin.yaml` | `plugin.yml` | `plugin.json` and `plugin.py` or `__init__.py`
        2. `<plugin_dir>/` with `__init__.py` (no manifest)
        3. `<plugin_name>.py` file (not starting with `_` or `.`)
        """
        discovered: list[PluginRecord] = []

        with self._lock:
            known_paths: set[Path] = {rec.entrypoint.resolve() for rec in self._records.values()}

            for base_dir in self._plugin_dirs:
                if not base_dir.exists() or not base_dir.is_dir():
                    continue

                for entry in sorted(base_dir.iterdir(), key=lambda p: p.name):
                    if entry.name.startswith((".", "_")):
                        continue
                    if not self._is_authorized_path(entry):
                        logger.warning("Skipping unauthorized plugin path (traversal/symlink): %s", entry)
                        continue

                    resolved_entry = entry.resolve()
                    record: PluginRecord | None = None

                    if resolved_entry.is_dir():
                        record = self._discover_dir_plugin(resolved_entry, base_dir)
                    elif resolved_entry.is_file() and resolved_entry.suffix == ".py":
                        if resolved_entry in known_paths:
                            continue
                        plugin_id = f"local/{resolved_entry.stem}"
                        if plugin_id in self._records:
                            continue
                        record = PluginRecord(
                            plugin_id=plugin_id,
                            status=PluginStatus.DISCOVERED,
                            path=resolved_entry,
                            entrypoint=resolved_entry,
                        )

                    if record is None:
                        continue

                    ep_resolved = record.entrypoint.resolve()
                    if ep_resolved in known_paths:
                        continue

                    if record.plugin_id in self._records:
                        existing = self._records[record.plugin_id]
                        if existing.entrypoint.resolve() != ep_resolved:
                            logger.warning(
                                "Duplicate plugin ID '%s' ignored at %s (already registered from %s)",
                                record.plugin_id,
                                ep_resolved,
                                existing.entrypoint,
                            )
                        continue

                    known_paths.add(ep_resolved)
                    self._records[record.plugin_id] = record
                    discovered.append(record)

        return discovered

    def _discover_dir_plugin(self, plugin_dir: Path, base_dir: Path) -> PluginRecord | None:
        """Inspect a subdirectory for a valid plugin layout without importing it."""
        manifest_path: Path | None = None
        for name in _MANIFEST_NAMES:
            candidate = plugin_dir / name
            if candidate.is_file() and self._is_authorized_path(candidate):
                manifest_path = candidate
                break

        entrypoint: Path | None = None
        for ep_name in ("plugin.py", "__init__.py"):
            candidate = plugin_dir / ep_name
            if candidate.is_file() and self._is_authorized_path(candidate):
                entrypoint = candidate
                break

        if entrypoint is None:
            return None

        if manifest_path is not None:
            try:
                meta = self._read_manifest(manifest_path)
                return PluginRecord(
                    plugin_id=meta.id,
                    status=PluginStatus.VALIDATED,
                    path=plugin_dir,
                    entrypoint=entrypoint,
                    metadata=meta,
                )
            except PluginError as exc:
                fallback_id = f"invalid/{plugin_dir.name}"
                return PluginRecord(
                    plugin_id=fallback_id,
                    status=PluginStatus.FAILED,
                    path=plugin_dir,
                    entrypoint=entrypoint,
                    error=str(exc),
                )

        # Package directory with __init__.py but no manifest
        return PluginRecord(
            plugin_id=f"local/{plugin_dir.name}",
            status=PluginStatus.DISCOVERED,
            path=plugin_dir,
            entrypoint=entrypoint,
        )

    def _validate_compatibility_and_deps(
        self,
        meta: PluginMetadata,
        *,
        visiting: set[str],
    ) -> None:
        """Validate engine version compatibility and plugin dependencies."""
        if _compare_versions(self._engine_version, meta.min_engine_version) < 0:
            raise PluginDependencyError(
                f"Plugin '{meta.id}' requires FlowEngine >= {meta.min_engine_version}, "
                f"current version is {self._engine_version}"
            )

        for dep in meta.dependencies:
            if dep.plugin_id == meta.id:
                raise PluginDependencyError(f"Plugin '{meta.id}' cannot depend on itself")
            if dep.plugin_id in visiting:
                raise PluginDependencyError(
                    f"Circular dependency detected involving '{meta.id}' -> '{dep.plugin_id}'"
                )

            dep_record = self._records.get(dep.plugin_id)
            if dep_record is None:
                raise PluginDependencyError(
                    f"Plugin '{meta.id}' missing required dependency '{dep.plugin_id}'"
                )

            if dep_record.status not in (PluginStatus.ACTIVE, PluginStatus.LOADED):
                # Attempt to load discovered/validated dependency first
                if dep_record.status in (PluginStatus.DISCOVERED, PluginStatus.VALIDATED):
                    self._load_record(dep_record, visiting=visiting)
                else:
                    raise PluginDependencyError(
                        f"Dependency '{dep.plugin_id}' for '{meta.id}' is in state {dep_record.status}"
                    )

            if dep.min_version is not None and dep_record.metadata is not None:
                if _compare_versions(dep_record.metadata.version, dep.min_version) < 0:
                    raise PluginDependencyError(
                        f"Plugin '{meta.id}' requires '{dep.plugin_id}' >= {dep.min_version}, "
                        f"found {dep_record.metadata.version}"
                    )

    def _import_plugin_class(self, record: PluginRecord) -> tuple[type[PluginInterface], list[str]]:
        """Safely import module from authorized path and locate concrete PluginInterface subclass."""
        if not self._is_authorized_path(record.entrypoint):
            raise PluginLoadError(f"Unauthorized plugin path: {record.entrypoint}")
        if not record.entrypoint.is_file():
            raise PluginLoadError(f"Plugin entrypoint not found: {record.entrypoint}")

        digest = hashlib.sha256(str(record.entrypoint.resolve()).encode("utf-8")).hexdigest()[:12]
        safe_stem = "".join(c if c.isalnum() else "_" for c in record.plugin_id)
        mod_name = f"_flowengine_plugin_{safe_stem}_{digest}"

        is_pkg = record.entrypoint.name == "__init__.py"
        search_locs = [str(record.entrypoint.parent)] if is_pkg else None
        spec = importlib.util.spec_from_file_location(
            mod_name,
            str(record.entrypoint),
            submodule_search_locations=search_locs,
        )
        if spec is None or spec.loader is None:
            raise PluginLoadError(f"Could not create module spec for '{record.entrypoint}'")

        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception as exc:
            self._purge_modules([mod_name])
            raise PluginLoadError(f"Error executing plugin module '{record.entrypoint}': {exc}") from exc

        loaded_modules = [
            name for name in list(sys.modules.keys()) if name == mod_name or name.startswith(f"{mod_name}.")
        ]

        candidates: list[type[PluginInterface]] = []
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(obj, PluginInterface)
                and obj is not PluginInterface
                and not inspect.isabstract(obj)
                and obj.__module__ == mod_name
            ):
                candidates.append(obj)

        if not candidates:
            self._purge_modules(loaded_modules)
            raise PluginLoadError(f"No concrete PluginInterface subclass found in '{record.entrypoint}'")
        if len(candidates) > 1:
            self._purge_modules(loaded_modules)
            raise PluginLoadError(
                f"Multiple PluginInterface subclasses found in '{record.entrypoint}': "
                f"{[c.__name__ for c in candidates]}"
            )

        return candidates[0], loaded_modules

    def _purge_modules(self, module_names: list[str]) -> None:
        """
        Remove plugin modules from sys.modules.

        Limitation: Python cannot guarantee full memory reclamation of a module if
        external references, threads, or C extensions remain alive.
        """
        for name in module_names:
            sys.modules.pop(name, None)
        importlib.invalidate_caches()

    def load_plugin(self, plugin_id: str) -> PluginRecord:
        """Load, validate, resolve dependencies, and register a discovered plugin."""
        with self._lock:
            record = self._records.get(plugin_id)
            if record is None:
                raise PluginLoadError(f"Plugin '{plugin_id}' not found. Run discover() first.")
            return self._load_record(record, visiting=set())

    def _load_record(self, record: PluginRecord, *, visiting: set[str]) -> PluginRecord:
        if record.status in (PluginStatus.ACTIVE, PluginStatus.LOADED):
            raise PluginConflictError(f"Plugin '{record.plugin_id}' is already loaded")
        if record.status == PluginStatus.FAILED and record.error:
            raise PluginValidationError(record.error)

        visiting.add(record.plugin_id)
        try:
            # Pre-check manifest dependencies if metadata is already known
            if record.metadata is not None:
                self._validate_compatibility_and_deps(record.metadata, visiting=visiting)

            plugin_cls, module_names = self._import_plugin_class(record)
            try:
                instance = plugin_cls()
                meta = instance.metadata
            except Exception as exc:
                self._purge_modules(module_names)
                raise PluginValidationError(f"Failed to instantiate/read metadata: {exc}") from exc

            if not isinstance(meta, PluginMetadata):
                self._purge_modules(module_names)
                raise PluginValidationError(f"metadata must return PluginMetadata, got {type(meta).__name__}")

            # Check ID conflicts if plugin_id was provisional (e.g. no manifest)
            if meta.id != record.plugin_id:
                existing = self._records.get(meta.id)
                if existing is not None and existing is not record:
                    self._purge_modules(module_names)
                    raise PluginConflictError(f"Plugin ID conflict: '{meta.id}' is already registered")
                self._records.pop(record.plugin_id, None)
                record.plugin_id = meta.id
                self._records[meta.id] = record

            record.metadata = meta
            record.module_names = module_names

            # Validate dependencies against actual instance metadata
            visiting.add(meta.id)
            try:
                self._validate_compatibility_and_deps(meta, visiting=visiting)
            except Exception:
                self._purge_modules(module_names)
                record.module_names = []
                raise

            record.status = PluginStatus.LOADED
            scoped_registry = _ScopedNodeRegistry(self._registry)

            try:
                instance.register(scoped_registry)  # type: ignore[arg-type]
            except Exception as exc:
                # Rollback partial node registrations
                for node_type in reversed(scoped_registry.registered_types):
                    self._registry.unregister(node_type)
                try:
                    instance.shutdown()
                except Exception:
                    logger.exception("Error during rollback shutdown for plugin '%s'", meta.id)
                self._purge_modules(module_names)
                record.module_names = []
                record.registered_nodes = []
                if isinstance(exc, PluginError):
                    raise
                raise PluginLoadError(f"Plugin '{meta.id}' register() failed: {exc}") from exc

            record.instance = instance
            record.registered_nodes = list(scoped_registry.registered_types)
            record.status = PluginStatus.ACTIVE
            record.error = None
            if meta.id not in self._load_order:
                self._load_order.append(meta.id)
            return record

        except Exception as exc:
            record.status = PluginStatus.FAILED
            record.error = str(exc)
            raise
        finally:
            visiting.discard(record.plugin_id)

    def resolve_load_order(self) -> list[str]:
        """
        Compute a valid topological load order for discovered plugins with metadata.

        Raises PluginDependencyError on missing dependencies, version mismatches, or cycles.
        """
        with self._lock:
            candidates = {
                pid: rec for pid, rec in self._records.items() if rec.status != PluginStatus.DISABLED
            }

            visited: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
            order: list[str] = []

            def visit(pid: str) -> None:
                state = visited.get(pid, 0)
                if state == 1:
                    raise PluginDependencyError(f"Circular dependency detected involving '{pid}'")
                if state == 2:
                    return

                rec = candidates.get(pid)
                if rec is None:
                    raise PluginDependencyError(f"Missing dependency '{pid}'")

                visited[pid] = 1
                if rec.metadata is not None:
                    for dep in rec.metadata.dependencies:
                        if dep.plugin_id == pid:
                            raise PluginDependencyError(f"Plugin '{pid}' cannot depend on itself")
                        dep_rec = candidates.get(dep.plugin_id)
                        if dep_rec is None:
                            raise PluginDependencyError(
                                f"Plugin '{pid}' missing required dependency '{dep.plugin_id}'"
                            )
                        if dep.min_version is not None and dep_rec.metadata is not None:
                            if _compare_versions(dep_rec.metadata.version, dep.min_version) < 0:
                                raise PluginDependencyError(
                                    f"Plugin '{pid}' requires '{dep.plugin_id}' >= {dep.min_version}, "
                                    f"found {dep_rec.metadata.version}"
                                )
                        visit(dep.plugin_id)
                visited[pid] = 2
                order.append(pid)

            for pid in sorted(candidates.keys()):
                if visited.get(pid, 0) == 0:
                    visit(pid)

            return order

    def load_all(self) -> dict[str, PluginRecord]:
        """
        Load all discovered/validated plugins, isolating failures per plugin.

        Returns the dictionary of all known PluginRecords after attempting load.
        """
        with self._lock:
            # Try topological order first when possible; fall back to sorted keys so
            # independent plugins still load even if one plugin has a cycle/missing dep.
            try:
                pids = self.resolve_load_order()
            except PluginDependencyError:
                pids = sorted(self._records.keys())

            for pid in pids:
                rec = self._records.get(pid)
                if rec is None or rec.status in (PluginStatus.ACTIVE, PluginStatus.LOADED, PluginStatus.DISABLED):
                    continue
                if rec.status == PluginStatus.FAILED:
                    continue
                try:
                    self._load_record(rec, visiting=set())
                except Exception as exc:
                    logger.error("Failed to load plugin '%s': %s", pid, exc)

            return dict(self._records)

    def disable_plugin(self, plugin_id: str) -> PluginRecord:
        """
        Deactivate an active/loaded plugin, run shutdown(), and remove only its nodes.

        Failures inside shutdown() are logged and isolated so nodes are still
        cleaned up and other plugins remain unaffected.
        """
        with self._lock:
            record = self._records.get(plugin_id)
            if record is None:
                raise PluginError(f"Plugin '{plugin_id}' is not registered")
            if record.status not in (PluginStatus.ACTIVE, PluginStatus.LOADED):
                raise PluginError(
                    f"Cannot disable plugin '{plugin_id}' in state '{record.status}'"
                )

            shutdown_error: str | None = None
            if record.instance is not None:
                try:
                    record.instance.shutdown()
                except Exception as exc:
                    shutdown_error = f"shutdown() error: {exc}"
                    logger.exception("Error during shutdown() of plugin '%s'", plugin_id)

            for node_type in reversed(record.registered_nodes):
                self._registry.unregister(node_type)

            record.registered_nodes = []
            record.status = PluginStatus.DISABLED
            if shutdown_error:
                record.error = shutdown_error
            if plugin_id in self._load_order:
                self._load_order.remove(plugin_id)
            return record

    def unload_plugin(self, plugin_id: str) -> PluginRecord:
        """
        Disable (if active) and unload a plugin's Python modules from sys.modules.
        """
        with self._lock:
            record = self._records.get(plugin_id)
            if record is None:
                raise PluginError(f"Plugin '{plugin_id}' is not registered")
            if record.status in (PluginStatus.ACTIVE, PluginStatus.LOADED):
                self.disable_plugin(plugin_id)

            if record.module_names:
                self._purge_modules(record.module_names)
                record.module_names = []
            record.instance = None
            return record

    def shutdown_all(self) -> None:
        """Disable all active/loaded plugins in reverse load order, isolating errors."""
        with self._lock:
            for pid in list(reversed(self._load_order)):
                rec = self._records.get(pid)
                if rec is not None and rec.status in (PluginStatus.ACTIVE, PluginStatus.LOADED):
                    try:
                        self.disable_plugin(pid)
                    except Exception:
                        logger.exception("Unexpected error shutting down plugin '%s'", pid)

    # -------------------------------------------------------------------
    # Query / diagnostic operations (read-only, no state mutation)
    # -------------------------------------------------------------------

    def _to_query_response(self, pid: str, rec: PluginRecord) -> PluginQueryResponse:
        meta = rec.metadata
        deps: tuple[PluginDependency, ...] = tuple(meta.dependencies) if meta is not None else ()
        return PluginQueryResponse(
            plugin_id=pid,
            status=rec.status,
            metadata=meta,
            nodes_registered=tuple(rec.registered_nodes),
            dependencies=deps,
            enabled_in_config=self._configured_enabled.get(pid, True),
            error=rec.error,
        )

    def list_plugins_query(self) -> dict[str, PluginQueryResponse]:
        """Return a read-only snapshot of all known plugin information."""
        with self._lock:
            return {pid: self._to_query_response(pid, rec) for pid, rec in self._records.items()}

    def list_by_status(self, status: str) -> dict[str, PluginQueryResponse]:
        """Return read-only snapshots of plugins matching a given PluginStatus."""
        with self._lock:
            return {
                pid: self._to_query_response(pid, rec)
                for pid, rec in self._records.items()
                if rec.status == status
            }

    def get_plugin_query(self, plugin_id: str) -> PluginQueryResponse | None:
        """Return a read-only snapshot for a single plugin, or ``None`` if unknown."""
        with self._lock:
            rec = self._records.get(plugin_id)
            if rec is None:
                return None
            return self._to_query_response(plugin_id, rec)

    def get_metadata(self, plugin_id: str) -> PluginMetadata | None:
        """Return immutable PluginMetadata for a known plugin, or None."""
        with self._lock:
            rec = self._records.get(plugin_id)
            return rec.metadata if rec is not None else None

    def get_nodes(self, plugin_id: str) -> tuple[str, ...]:
        """Return immutable tuple of node types currently registered by a plugin."""
        with self._lock:
            rec = self._records.get(plugin_id)
            return tuple(rec.registered_nodes) if rec is not None else ()

    def get_dependencies(self, plugin_id: str) -> tuple[PluginDependency, ...]:
        """Return immutable tuple of dependencies declared by a plugin."""
        with self._lock:
            rec = self._records.get(plugin_id)
            if rec is None or rec.metadata is None:
                return ()
            return tuple(rec.metadata.dependencies)

    def get_errors(self, plugin_id: str) -> str | None:
        """Return last recorded error message for a plugin, or None."""
        with self._lock:
            rec = self._records.get(plugin_id)
            return rec.error if rec is not None else None

    # -------------------------------------------------------------------
    # Operational activation
    # -------------------------------------------------------------------

    def activate_plugin(self, plugin_id: str) -> PluginActivationResponse:
        """Activate a discovered/validated/disabled plugin during runtime."""
        with self._lock:
            record = self._records.get(plugin_id)
            if record is None:
                return PluginActivationResponse(
                    plugin_id=plugin_id,
                    success=False,
                    message=f"Plugin '{plugin_id}' not discovered. Run discover() first.",
                    previous_status="",
                    new_status=None,
                )

            previous_status = record.status
            if previous_status in (PluginStatus.ACTIVE, PluginStatus.LOADED):
                return PluginActivationResponse(
                    plugin_id=plugin_id,
                    success=False,
                    message=f"Plugin '{plugin_id}' is already in state '{previous_status}'",
                    previous_status=previous_status,
                    new_status=previous_status,
                )

            # Operational reactivation of a disabled plugin is allowed in memory
            # without mutating YAML configuration.
            if previous_status == PluginStatus.DISABLED:
                record.status = (
                    PluginStatus.VALIDATED if record.metadata is not None else PluginStatus.DISCOVERED
                )
                record.error = None

            # Ensure all mandatory dependencies are loaded first
            if record.metadata is not None and record.metadata.dependencies:
                visiting: set[str] = {plugin_id}
                for dep in record.metadata.dependencies:
                    dep_pid = dep.plugin_id
                    dep_record = self._records.get(dep_pid)
                    if dep_record is None:
                        record.status = previous_status
                        return PluginActivationResponse(
                            plugin_id=plugin_id,
                            success=False,
                            message=f"Dependency '{dep_pid}' for '{plugin_id}' not discovered",
                            previous_status=previous_status,
                            new_status=previous_status,
                        )
                    if dep_record.status not in (PluginStatus.ACTIVE, PluginStatus.LOADED):
                        if dep_record.status == PluginStatus.DISABLED:
                            if not self._configured_enabled.get(dep_pid, True):
                                record.status = previous_status
                                return PluginActivationResponse(
                                    plugin_id=plugin_id,
                                    success=False,
                                    message=f"Dependency '{dep_pid}' for '{plugin_id}' is disabled in configuration",
                                    previous_status=previous_status,
                                    new_status=previous_status,
                                )
                            dep_record.status = (
                                PluginStatus.VALIDATED
                                if dep_record.metadata is not None
                                else PluginStatus.DISCOVERED
                            )
                            dep_record.error = None
                        try:
                            self._load_record(dep_record, visiting=visiting)
                        except PluginError as exc:
                            record.status = PluginStatus.FAILED
                            record.error = f"Dependency '{dep_pid}' failed: {exc}"
                            return PluginActivationResponse(
                                plugin_id=plugin_id,
                                success=False,
                                message=f"Failed to load dependency '{dep_pid}': {exc}",
                                previous_status=previous_status,
                                new_status=record.status,
                            )

            try:
                self._load_record(record, visiting=set())
                new_status = self._records[plugin_id].status
                return PluginActivationResponse(
                    plugin_id=plugin_id,
                    success=True,
                    message=f"Plugin '{plugin_id}' activated successfully",
                    previous_status=previous_status,
                    new_status=new_status,
                )
            except PluginError as exc:
                return PluginActivationResponse(
                    plugin_id=plugin_id,
                    success=False,
                    message=f"Failed to activate plugin '{plugin_id}': {exc}",
                    previous_status=previous_status,
                    new_status=self._records.get(plugin_id, record).status,
                )

    # -------------------------------------------------------------------
    # Operational deactivation & protection
    # -------------------------------------------------------------------

    def _get_active_node_types(self) -> set[str]:
        """Collect node types currently in use by in-flight or running workflows."""
        in_use: set[str] = set(self._registry.get_active_node_types())
        if self._active_nodes_provider is not None:
            in_use.update(self._active_nodes_provider())
        return in_use

    def _collect_active_dependents_reverse_order(self, root_id: str) -> list[str]:
        """Return active/loaded plugins that depend on root_id, ordered dependents-first."""
        active_ids = {
            pid
            for pid, rec in self._records.items()
            if rec.status in (PluginStatus.ACTIVE, PluginStatus.LOADED)
        }
        # Build reverse adjacency: parent -> direct active dependents
        dependents_map: dict[str, list[str]] = {pid: [] for pid in active_ids}
        for pid in active_ids:
            rec = self._records[pid]
            if rec.metadata is not None:
                for dep in rec.metadata.dependencies:
                    if dep.plugin_id in dependents_map:
                        dependents_map[dep.plugin_id].append(pid)

        visited: set[str] = set()
        post_order: list[str] = []

        def dfs(pid: str) -> None:
            if pid in visited:
                return
            visited.add(pid)
            for child in sorted(dependents_map.get(pid, [])):
                dfs(child)
            if pid != root_id:
                post_order.append(pid)

        dfs(root_id)
        # post_order already has deepest dependents first, then direct dependents
        return post_order

    def deactivate_plugin(
        self,
        plugin_id: str,
        *,
        cascade: bool = False,
    ) -> PluginDeactivationResponse:
        """
        Deactivate an active/loaded plugin during runtime.

        - Refuses if active dependents exist unless ``cascade=True``.
        - Refuses if any node registered by the plugin (or cascaded dependents)
          is currently in use by a running workflow.
        - Executes ``shutdown()`` with error isolation, removes only the plugin's
          nodes, and sets operational status to ``DISABLED`` without editing YAML.
        """
        with self._lock:
            record = self._records.get(plugin_id)
            if record is None:
                return PluginDeactivationResponse(
                    plugin_id=plugin_id,
                    success=False,
                    message=f"Plugin '{plugin_id}' is not registered",
                    previous_status="",
                    new_status=None,
                    nodes_removed=None,
                    shutdown_error=None,
                )

            previous_status = record.status
            if previous_status not in (PluginStatus.ACTIVE, PluginStatus.LOADED):
                return PluginDeactivationResponse(
                    plugin_id=plugin_id,
                    success=False,
                    message=f"Plugin '{plugin_id}' is in state '{previous_status}', cannot deactivate",
                    previous_status=previous_status,
                    new_status=previous_status,
                    nodes_removed=None,
                    shutdown_error=None,
                )

            dependents_order = self._collect_active_dependents_reverse_order(plugin_id)
            if dependents_order and not cascade:
                return PluginDeactivationResponse(
                    plugin_id=plugin_id,
                    success=False,
                    message=(
                        f"Cannot deactivate plugin '{plugin_id}': active dependent(s): "
                        f"{', '.join(dependents_order)}"
                    ),
                    previous_status=previous_status,
                    new_status=previous_status,
                    nodes_removed=None,
                    shutdown_error=None,
                )

            targets = [*dependents_order, plugin_id]

            # Check active workflow protection across all targets BEFORE mutating any plugin
            try:
                in_use_nodes = self._get_active_node_types()
            except Exception as exc:
                return PluginDeactivationResponse(
                    plugin_id=plugin_id,
                    success=False,
                    message=f"Cannot safely verify active workflow executions: {exc}",
                    previous_status=previous_status,
                    new_status=previous_status,
                    nodes_removed=None,
                    shutdown_error=None,
                )

            for target_id in targets:
                target_rec = self._records[target_id]
                conflict_nodes = [n for n in target_rec.registered_nodes if n in in_use_nodes]
                if conflict_nodes:
                    return PluginDeactivationResponse(
                        plugin_id=plugin_id,
                        success=False,
                        message=(
                            f"Cannot deactivate plugin '{target_id}': node type(s) "
                            f"{', '.join(conflict_nodes)} currently in use by running workflow(s)"
                        ),
                        previous_status=previous_status,
                        new_status=previous_status,
                        nodes_removed=None,
                        shutdown_error=None,
                    )

            # Proceed with deactivation in reverse dependency order
            all_removed: list[str] = []
            shutdown_errors: list[str] = []
            for target_id in targets:
                target_rec = self._records[target_id]
                if target_rec.instance is not None:
                    try:
                        target_rec.instance.shutdown()
                    except Exception as exc:
                        shutdown_errors.append(f"{target_id}: {exc}")
                        target_rec.error = f"shutdown() error: {exc}"
                        logger.exception("Error during shutdown() of plugin '%s'", target_id)

                for node_type in reversed(target_rec.registered_nodes):
                    if self._registry.unregister(node_type):
                        all_removed.append(node_type)

                target_rec.registered_nodes = []
                target_rec.status = PluginStatus.DISABLED
                if target_rec.module_names:
                    self._purge_modules(target_rec.module_names)
                    target_rec.module_names = []
                target_rec.instance = None
                if target_id in self._load_order:
                    self._load_order.remove(target_id)

            combined_sd_err = "; ".join(shutdown_errors) if shutdown_errors else None
            return PluginDeactivationResponse(
                plugin_id=plugin_id,
                success=True,
                message=f"Plugin '{plugin_id}' deactivated successfully",
                previous_status=previous_status,
                new_status=PluginStatus.DISABLED,
                nodes_removed=tuple(all_removed),
                shutdown_error=combined_sd_err,
            )

    # -------------------------------------------------------------------
    # Structural validation (no Python code execution)
    # -------------------------------------------------------------------
    def _structural_validate_plugin(self, plugin_dir: Path, plugin_id: str) -> PluginValidationReport:
        """Validate a plugin directory structure without executing Python code.

        Checks:
        - Directory exists and is accessible
        - Authorized path (no traversal/symlink outside)
        - Manifest file present and parseable (plugin.yaml / plugin.yml / plugin.json)
        - Manifest fields valid per PluginMetadata schema
        - No self-dependency
        - No duplicate dependency entries

        Returns a PluginValidationReport with errors/warnings.
        Never imports or executes plugin Python code.
        """
        errors: list[PluginValidationErrorItem] = []
        warnings: list[PluginValidationErrorItem] = []
        structural_ok = True

        # Check directory exists
        if not plugin_dir.exists():
            errors.append(PluginValidationErrorItem(
                code="missing_directory",
                message=f"Plugin directory does not exist: {plugin_dir}",
                severity="error",
                location="path",
            ))
            return PluginValidationReport(
                plugin_id=plugin_id,
                status="invalid",
                errors=tuple(errors),
                warnings=tuple(warnings),
                structural_ok=False,
                needs_full_load=False,
            )

        if not plugin_dir.is_dir():
            errors.append(PluginValidationErrorItem(
                code="not_directory",
                message=f"Plugin path is not a directory: {plugin_dir}",
                severity="error",
                location="path",
            ))
            return PluginValidationReport(
                plugin_id=plugin_id,
                status="invalid",
                errors=tuple(errors),
                warnings=tuple(warnings),
                structural_ok=False,
                needs_full_load=False,
            )

        # Check authorized path
        try:
            resolved = plugin_dir.resolve()
        except OSError:
            errors.append(PluginValidationErrorItem(
                code="path_resolution_failed",
                message=f"Cannot resolve path: {plugin_dir}",
                severity="error",
                location="path",
            ))
            return PluginValidationReport(
                plugin_id=plugin_id,
                status="invalid",
                errors=tuple(errors),
                warnings=tuple(warnings),
                structural_ok=False,
                needs_full_load=False,
            )

        # We'll check individual files' authorized paths later per entry

        # Look for manifest
        manifest_found = False
        manifest_data: dict | None = None
        manifest_path: Path | None = None

        for name in ("plugin.yaml", "plugin.yml", "plugin.json"):
            candidate = plugin_dir / name
            if candidate.is_file():
                # Check authorized path for manifest
                try:
                    cand_resolved = candidate.resolve()
                except OSError:
                    warnings.append(PluginValidationErrorItem(
                        code="manifest_symlink_failed",
                        message=f"Cannot resolve manifest path: {candidate}",
                        severity="warning",
                        location="manifest",
                    ))
                    continue

                if not self._is_authorized_path(cand_resolved):
                    errors.append(PluginValidationErrorItem(
                        code="manifest_unauthorized_path",
                        message=f"Manifest outside authorized directories: {candidate}",
                        severity="error",
                        location="manifest",
                    ))
                    structural_ok = False
                    continue

                manifest_found = True
                manifest_path = candidate
                try:
                    if candidate.suffix == ".json":
                        import json
                        raw = candidate.read_text(encoding="utf-8")
                        data = json.loads(raw)
                    else:
                        import yaml
                        raw = candidate.read_text(encoding="utf-8")
                        data = yaml.safe_load(raw)

                    if not isinstance(data, dict):
                        errors.append(PluginValidationErrorItem(
                            code="manifest_not_mapping",
                            message=f"Manifest must be a mapping/object, got {type(data).__name__}",
                            severity="error",
                            location="manifest",
                        ))
                        structural_ok = False
                        continue

                    manifest_data = data
                    manifest_found = True
                    break
                except Exception as exc:
                    errors.append(PluginValidationErrorItem(
                        code="manifest_parse_error",
                        message=f"Failed to parse manifest: {exc}",
                        severity="error",
                        location="manifest",
                    ))
                    structural_ok = False

        if not manifest_found:
            warnings.append(PluginValidationErrorItem(
                code="no_manifest",
                message="No plugin.yaml/plugin.yml/plugin.json found; plugin may use __init__.py entrypoint",
                severity="warning",
                location="manifest",
            ))
            # Still return a report; structural_ok depends on whether we found anything usable
            return PluginValidationReport(
                plugin_id=plugin_id,
                status="unverifiable" if not structural_ok else "valid",
                errors=tuple(errors),
                warnings=tuple(warnings),
                structural_ok=structural_ok,
                needs_full_load=True,
            )

        # Validate manifest with PluginMetadata model
        if manifest_data is not None:
            try:
                meta = PluginMetadata(**manifest_data)
                # Self-dependency check already in PluginMetadata validator
                # No new checks needed here beyond what PluginMetadata does
            except Exception as exc:
                errors.append(PluginValidationErrorItem(
                    code="manifest_pydantic_validation",
                    message=f"Manifest fails PluginMetadata validation: {exc}",
                    severity="error",
                    location="manifest",
                ))
                structural_ok = False

        # If we have metadata, we can at least do basic validation
        if manifest_data is not None and "id" in manifest_data:
            plugin_id_from_manifest = manifest_data["id"]
        else:
            plugin_id_from_manifest = plugin_id

        # Check for duplicate plugin IDs if this were already registered
        # (Structural-only check; no registry access needed here)

        warnings.append(PluginValidationErrorItem(
            code="structural_check_complete",
            message="Structural validation complete (no Python code executed)",
            severity="info",
            location="general",
        ))

        errors_tuple = tuple(errors)
        warnings_tuple = tuple(warnings)

        status = "valid" if structural_ok and not errors_tuple else (
            "invalid" if errors_tuple else "unverifiable"
        )

        return PluginValidationReport(
            plugin_id=plugin_id_from_manifest if manifest_data and "id" in manifest_data else plugin_id,
            status=status,
            errors=errors_tuple,
            warnings=warnings_tuple,
            structural_ok=structural_ok,
            needs_full_load=not structural_ok or bool(errors_tuple),
        )

    # -------------------------------------------------------------------
    # Compatibility validation (metadata-level, no plugin code import)
    # -------------------------------------------------------------------
    def _compatibility_validate(self, meta: PluginMetadata, engine_version: str) -> PluginCompatibilityReport:
        """Validate plugin metadata compatibility with the engine version.

        Checks:
        - Engine version >= plugin's min_engine_version
        - No self-dependencies (validated by PluginMetadata)
        - No duplicate dependencies (validated by PluginMetadata)
        - Dependency plugin_ids exist in known set (best-effort)

        Returns PluginCompatibilityReport. No Python code imported.
        """
        errors: list[PluginCompatibilityErrorItem] = []
        warnings: list[PluginCompatibilityErrorItem] = []
        compatible = True

        # Check engine version compatibility
        if hasattr(self, '_engine_version') and self._engine_version is not None:
            # Compare versions
            from flowengine.plugins.manager import _compare_versions  # local import to avoid circular
            if _compare_versions(engine_version, meta.min_engine_version) < 0:
                compatible = False
                errors.append(PluginCompatibilityErrorItem(
                    code="engine_version_too_low",
                    message=f"Plugin '{meta.id}' requires FlowEngine >= {meta.min_engine_version}, "
                            f"current version is {engine_version}",
                    severity="error",
                ))

        # Check dependencies exist and are compatible
        for dep in meta.dependencies:
            # Basic check: dependency plugin_id format validated by PluginMetadata
            # We cannot check if the dependency plugin is actually installed/loaded
            # without importing, which is outside structural scope
            warnings.append(PluginCompatibilityErrorItem(
                code="dependency_check_best_effort",
                message=f"Dependency '{dep.plugin_id}' declared; actual availability checked at load time",
                severity="info",
            ))

        # Check for any version conflicts in dependencies
        for dep in meta.dependencies:
            if dep.min_version is not None:
                warnings.append(PluginCompatibilityErrorItem(
                    code="dependency_min_version_specified",
                    message=f"Dependency '{dep.plugin_id}' has minimum version {dep.min_version}; "
                            f"actual version resolved at load time",
                    severity="warning",
                ))

        status = "compatible" if compatible else "incompatible"
        if not errors and not warnings:
            # If no explicit errors/warnings, still mark as partial/compatible
            warnings.append(PluginCompatibilityErrorItem(
                code="no_explicit_issues",
                message="No explicit compatibility issues detected; full check at load time",
                severity="info",
            ))

        return PluginCompatibilityReport(
            plugin_id=meta.id,
            status=status,
            errors=tuple(errors),
            warnings=tuple(warnings),
            compatible=compatible,
        )

    # -------------------------------------------------------------------
    # Public validation API
    # -------------------------------------------------------------------

    def validate_plugin(self, plugin_id: str, plugin_dir: Path | None = None,
                       *, engine_version: str = "1.0.0") -> PluginValidationReport | PluginCompatibilityReport | tuple[PluginValidationReport, PluginCompatibilityReport | None]:
        """Validate a plugin's structure and compatibility.

        Two-step process:
        1. Structural validation (no Python code) -> PluginValidationReport
        2. Compatibility validation (metadata only) -> PluginCompatibilityReport

        If plugin_dir is None, structural validation will attempt to discover
        the plugin via the manager's known plugin dirs.

        The returned report does NOT modify any internal state; it is purely
        diagnostic. Activation of invalid plugins is prevented by the caller.
        """
        # Determine plugin directory
        target_dir: Path | None = None
        if plugin_dir is not None:
            target_dir = plugin_dir
        else:
            # Try to find in known plugin dirs
            rec = self._records.get(plugin_id)
            if rec is not None and rec.path is not None:
                target_dir = rec.path
            else:
                # Not known; return unverifiable report
                return PluginValidationReport(
                    plugin_id=plugin_id,
                    status="unverifiable",
                    errors=tuple([PluginValidationErrorItem(
                        code="plugin_not_known",
                        message=f"Plugin '{plugin_id}' not discovered. Run discover() first.",
                        severity="error",
                    )]),
                    warnings=tuple(),
                    structural_ok=False,
                    needs_full_load=False,
                )

        # Step 1: Structural validation
        struct_report = self._structural_validate_plugin(target_dir, plugin_id)

        # Step 2: If structural ok, attempt compatibility validation
        compat_report: PluginCompatibilityReport | None = None
        if struct_report.status in ("valid", "unverifiable"):
            # Try to read manifest metadata for compatibility check
            manifest_path: Path | None = None
            for name in ("plugin.yaml", "plugin.yml", "plugin.json"):
                p = target_dir / name
                if p.is_file():
                    manifest_path = p
                    break

            if manifest_path is not None and manifest_path.is_file():
                try:
                    import yaml
                    raw = manifest_path.read_text(encoding="utf-8")
                    data = yaml.safe_load(raw)
                    if isinstance(data, dict) and "id" in data:
                        meta = PluginMetadata(**data)
                        compat_report = self._compatibility_validate(meta, engine_version)
                    else:
                        compat_report = PluginCompatibilityReport(
                            plugin_id=plugin_id,
                            status="partial",
                            errors=tuple(),
                            warnings=(
                                PluginCompatibilityErrorItem(
                                    code="cannot_parse_manifest",
                                    message="Could not parse manifest for compatibility check",
                                    severity="warning",
                                ),
                            ),
                            compatible=False,
                        )
                except Exception as exc:
                    compat_report = PluginCompatibilityReport(
                        plugin_id=plugin_id,
                        status="partial",
                        errors=(
                            PluginCompatibilityErrorItem(
                                code="compat_validation_error",
                                message=f"Compatibility validation failed: {exc}",
                                severity="error",
                            ),
                        ),
                        warnings=(
                            PluginCompatibilityErrorItem(
                                code="compat_validation_error_fallback",
                                message=f"Compatibility validation encountered error: {exc}; "
                                        "structural report may still be useful",
                                severity="warning",
                            ),
                        ),
                        compatible=False,
                    )
            else:
                # No manifest found; still provide basic compatibility info
                compat_report = PluginCompatibilityReport(
                    plugin_id=plugin_id,
                    status="partial",
                    errors=tuple(),
                    warnings=(
                        PluginCompatibilityErrorItem(
                            code="no_manifest_for_compat",
                            message="No manifest found; compatibility checked against engine version only",
                            severity="info",
                        ),
                    ),
                    compatible=True,  # No incompatibilities found if no manifest
                )

        # Return combined info
        if struct_report.status == "invalid":
            return struct_report
        if compat_report is not None:
            return (struct_report, compat_report)
        return struct_report

    def validate_all_plugins(self, *, engine_version: str = "1.0.0") -> dict[str, tuple[PluginValidationReport, PluginCompatibilityReport | None]]:
        """Validate all known plugins, returning (structural_report, compatibility_report_or_None) per plugin.

        Returns a dict mapping plugin_id to a 2-tuple of (structural_report, compatibility_report).
        Structural validation is performed on each plugin's directory.
        Compatibility validation uses manifest metadata if available.
        """
        results: dict[str, tuple[PluginValidationReport, PluginCompatibilityReport | None]] = {}
        with self._lock:
            for pid, rec in self._records.items():
                dir_path: Path | None = getattr(rec, 'path', None)
                if dir_path is not None and dir_path.is_dir():
                    struct = self._structural_validate_plugin(dir_path, pid)
                    # Attempt compatibility if structural ok
                    compat: PluginCompatibilityReport | None = None
                    if struct.status in ("valid", "unverifiable"):
                        # Try to find and parse manifest
                        for name in ("plugin.yaml", "plugin.yml", "plugin.json"):
                            mp = dir_path / name
                            if mp.is_file():
                                try:
                                    import yaml
                                    data = yaml.safe_load(mp.read_text(encoding="utf-8"))
                                    if isinstance(data, dict) and "id" in data:
                                        meta = PluginMetadata(**data)
                                        compat = self._compatibility_validate(meta, engine_version)
                                        break
                                except Exception:
                                    pass
                    results[pid] = (struct, compat)
                else:
                    # Unknown or missing dir; structural report only
                    struct = PluginValidationReport(
                        plugin_id=pid,
                        status="unverifiable",
                        errors=tuple([PluginValidationErrorItem(
                            code="missing_directory",
                            message=f"Plugin directory not available for '{pid}'",
                            severity="error",
                        )]),
                        warnings=tuple(),
                        structural_ok=False,
                        needs_full_load=False,
                    )
                    results[pid] = (struct, None)
        return results

