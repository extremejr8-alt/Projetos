"""
Modelos de dados do Aether Host — Fase 3.1 + 3.2
Estruturas imutáveis, tipadas, sem lógica de negócio.
"""

from __future__ import annotations

import os
import re
import ntpath
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any


class ItemType(str, Enum):
    """Tipos de itens permitidos no catálogo."""
    TERMINAL = "terminal"
    WEB = "web"
    DESKTOP = "desktop"
    GAME = "game"


class SessionState(str, Enum):
    """Estados possíveis de uma sessão."""
    STARTING = "starting"
    RUNNING = "running"
    EXITED = "exited"
    ERROR = "error"


class HealthState(str, Enum):
    """Estados de saúde/readiness do Host (compatibilidade Fase 3.1)."""
    STARTING = "starting"
    READY = "ready"
    DEGRADED = "degraded"
    STOPPING = "stopping"
    STOPPED = "stopped"


class ReadinessState(str, Enum):
    """Estados granulares de readiness do Host local — Fase 3.3."""

    UNINITIALIZED = "uninitialized"
    INITIALIZING = "initializing"
    LOCAL_READY = "local_ready"
    GUI_SESSION_READY = "gui_session_ready"
    CORE_CONNECTED = "core_connected"
    DEGRADED = "degraded"
    STOPPING = "stopping"
    STOPPED = "stopped"
    CRITICAL_ERROR = "critical_error"


class ComponentStatus(str, Enum):
    """Status de componentes individuais."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    ERROR = "error"


@dataclass(frozen=True)
class CatalogItem:
    """Item do catálogo allowlisted — imutável após validação completa."""

    item_id: str
    item_type: ItemType
    display_name: str
    executable: str
    allowed_args: tuple[str, ...]
    working_dir: str
    requires_confirmation: bool
    persistence_policy: str

    def __post_init__(self) -> None:
        """Validação rigorosa de TODOS os campos na construção direta."""
        # item_id
        _validate_item_id(self.item_id, "item_id")

        # item_type
        if not isinstance(self.item_type, ItemType):
            raise ModelError("item_type deve ser instância de ItemType")

        # display_name
        if not isinstance(self.display_name, str) or not self.display_name.strip():
            raise ModelError("display_name deve ser string não vazia")
        if len(self.display_name) > 128:
            raise ModelError("display_name deve ter no máximo 128 caracteres")

        # executable - caminho absoluto Windows LOCAL
        _validate_executable_path(self.executable, "executable")

        # allowed_args - tupla imutável com limites
        _validate_allowed_args(self.allowed_args)

        # working_dir - caminho absoluto Windows LOCAL (pode ser vazio se usa default)
        if self.working_dir:
            _validate_executable_path(self.working_dir, "working_dir")

        # requires_confirmation - bool exato
        if type(self.requires_confirmation) is not bool:
            raise ModelError("requires_confirmation deve ser booleano exato (True/False)")

        # Terminal DEVE ter requires_confirmation=True
        if self.item_type == ItemType.TERMINAL and not self.requires_confirmation:
            raise ModelError("terminais exigem requires_confirmation=true")

        # persistence_policy - tipo exato str + valores permitidos
        if type(self.persistence_policy) is not str:
            raise ModelError("persistence_policy deve ser string")
        if self.persistence_policy not in ("persist", "ephemeral"):
            raise ModelError("persistence_policy deve ser 'persist' ou 'ephemeral'")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CatalogItem:
        """Cria CatalogItem a partir de dict validado estritamente."""
        if not isinstance(data, dict):
            raise ModelError("entrada deve ser um dicionário")

        # Campos obrigatórios
        required_fields = {"item_id", "type", "display_name", "executable"}
        missing = required_fields - data.keys()
        if missing:
            raise ModelError(f"campos obrigatórios ausentes: {sorted(missing)}")

        # Campos desconhecidos
        allowed_fields = {"item_id", "type", "display_name", "executable", "allowed_args", "working_dir", "requires_confirmation", "persistence_policy"}
        unknown = set(data.keys()) - allowed_fields
        if unknown:
            raise ModelError(f"campos desconhecidos: {sorted(unknown)}")

        # requires_confirmation é OBRIGATÓRIO (sem default)
        if "requires_confirmation" not in data:
            raise ModelError("requires_confirmation é campo obrigatório")

        item_id = _validate_item_id(data["item_id"])
        item_type = _validate_item_type(data["type"])
        display_name = _validate_display_name(data["display_name"])
        executable = _validate_executable(data["executable"])
        allowed_args = _validate_allowed_args(data.get("allowed_args", []))
        working_dir = _validate_working_dir(data.get("working_dir", ""))
        requires_confirmation = _validate_bool(data["requires_confirmation"])
        persistence_policy = _validate_persistence_policy(data.get("persistence_policy", "ephemeral"))

        return cls(
            item_id=item_id,
            item_type=item_type,
            display_name=display_name,
            executable=executable,
            allowed_args=allowed_args,
            working_dir=working_dir,
            requires_confirmation=requires_confirmation,
            persistence_policy=persistence_policy,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serializa para dict."""
        return {
            "item_id": self.item_id,
            "type": self.item_type.value,
            "display_name": self.display_name,
            "executable": self.executable,
            "allowed_args": list(self.allowed_args),
            "working_dir": self.working_dir,
            "requires_confirmation": self.requires_confirmation,
            "persistence_policy": self.persistence_policy,
        }


@dataclass(frozen=True)
class SessionInfo:
    """Informações de uma sessão ativa ou histórica."""

    session_id: str
    item_id: str
    state: SessionState
    pid: int | None
    exit_code: int | None
    created_at: datetime
    started_at: datetime | None
    exited_at: datetime | None
    cols: int
    rows: int
    buffer_bytes: int
    client_attached: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serializa para dict."""
        return {
            "session_id": self.session_id,
            "item_id": self.item_id,
            "state": self.state.value,
            "pid": self.pid,
            "exit_code": self.exit_code,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "exited_at": self.exited_at.isoformat() if self.exited_at else None,
            "cols": self.cols,
            "rows": self.rows,
            "buffer_bytes": self.buffer_bytes,
            "client_attached": self.client_attached,
        }


@dataclass(frozen=True)
class HealthInfo:
    """Informação de saúde/readiness do Host."""

    state: HealthState
    host_version: str
    uptime_seconds: float
    active_sessions: int
    max_sessions: int
    local_time: str
    components: tuple[tuple[str, str], ...]  # componente -> estado (imutável)

    def to_dict(self) -> dict[str, Any]:
        """Serializa para dict."""
        return {
            "state": self.state.value,
            "host_version": self.host_version,
            "uptime_seconds": self.uptime_seconds,
            "active_sessions": self.active_sessions,
            "max_sessions": self.max_sessions,
            "local_time": self.local_time,
            "components": dict(self.components),
        }


# Validadores privados - importados do módulo validators centralizado
from aether_host.validators import (
    validate_item_id as _catalog_validate_item_id,
    validate_allowed_args as _catalog_validate_allowed_args,
    validate_windows_path as _catalog_validate_windows_path,
    ValidationError,
)

def _validate_item_id(value: Any, field_name: str = "item_id") -> str:
    """Valida item_id usando a validação centralizada do catálogo."""
    try:
        return _catalog_validate_item_id(str(value), field_name)
    except ValidationError as e:
        raise ModelError(str(e))


def _validate_item_type(value: Any) -> ItemType:
    if not isinstance(value, str):
        raise ModelError("type deve ser string")
    try:
        return ItemType(value)
    except ValueError:
        raise ModelError(f"type deve ser um de {[t.value for t in ItemType]}")


def _validate_display_name(value: Any) -> str:
    if not isinstance(value, str):
        raise ModelError("display_name deve ser string")
    if not value or len(value) > 128:
        raise ModelError("display_name deve ter 1-128 caracteres")
    return value


def _validate_executable(value: Any) -> str:
    """Valida executable usando validação estrita de caminhos Windows."""
    try:
        return _catalog_validate_windows_path(value, "executable", allow_empty=False)
    except ValidationError as e:
        raise ModelError(str(e))


def _validate_executable_path(value: str, field_name: str) -> str:
    """Valida caminho executável/diretório usando validação estrita."""
    try:
        return _catalog_validate_windows_path(value, field_name, allow_empty=(field_name == "working_dir"))
    except ValidationError as e:
        raise ModelError(str(e))


def _validate_allowed_args(value: Any) -> tuple[str, ...]:
    """Valida allowed_args usando validação estrita do catálogo."""
    if not isinstance(value, (list, tuple)):
        raise ModelError("allowed_args deve ser lista ou tupla")
    try:
        args_tuple = tuple(value) if isinstance(value, list) else value
        _catalog_validate_allowed_args(args_tuple)
        return args_tuple
    except ValidationError as e:
        raise ModelError(str(e))


def _validate_working_dir(value: Any) -> str:
    """Valida working_dir usando validação estrita de caminhos."""
    if not isinstance(value, str):
        raise ModelError("working_dir deve ser string")
    if not value:
        return ""
    try:
        return _catalog_validate_windows_path(value, "working_dir", allow_empty=True)
    except ValidationError as e:
        raise ModelError(str(e))


def _validate_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    raise ModelError("valor deve ser booleano")


def _validate_persistence_policy(value: Any) -> str:
    valid = {"persist", "ephemeral"}
    if not isinstance(value, str):
        raise ModelError("persistence_policy deve ser string")
    if value not in valid:
        raise ModelError(f"persistence_policy deve ser um de {sorted(valid)}")
    return value


class ModelError(Exception):
    """Erro de modelo/dados inválidos."""
    pass