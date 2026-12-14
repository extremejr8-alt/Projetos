"""
Configuração do Aether Host — Fase 3.1 + 3.2
Validação estrita, sem execução arbitrária, apenas stdlib.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aether_host.catalog import CatalogManager, load_allowlist, CatalogError


@dataclass(frozen=True)
class HostConfig:
    """Configuração imutável do Host após validação."""

    pipe_name: str
    max_sessions: int
    session_buffer_bytes: int
    log_level: str
    log_max_bytes: int
    log_backup_count: int
    allowlist_path: str
    # Fase 3.3: métricas e readiness
    metrics_enabled: bool
    metrics_max_history: int
    metrics_sample_interval: float
    readiness_check_interval: float
    catalog: CatalogManager = field(repr=False, hash=False, compare=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HostConfig:
        """Cria HostConfig a partir de dict validado."""
        # Validações estritas
        pipe_name = _validate_pipe_name(data.get("pipe_name"))
        max_sessions = _validate_int(data.get("max_sessions"), 1, 64, "max_sessions")
        session_buffer_bytes = _validate_int(
            data.get("session_buffer_bytes"), 1024, 10 * 1024 * 1024, "session_buffer_bytes"
        )
        log_level = _validate_log_level(data.get("log_level"))
        log_max_bytes = _validate_int(
            data.get("log_max_bytes"), 1024, 100 * 1024 * 1024, "log_max_bytes"
        )
        log_backup_count = _validate_int(
            data.get("log_backup_count"), 0, 100, "log_backup_count"
        )
        allowlist_path = _validate_path(data.get("allowlist_path"), "allowlist_path")

        # Fase 3.3: métricas e readiness
        metrics_enabled = _validate_bool(data.get("metrics_enabled"))
        metrics_max_history = _validate_int(
            data.get("metrics_max_history"), 10, 10000, "metrics_max_history"
        )
        metrics_sample_interval = _validate_float(
            data.get("metrics_sample_interval"), 0.1, 300.0, "metrics_sample_interval"
        )
        readiness_check_interval = _validate_float(
            data.get("readiness_check_interval"), 0.1, 300.0, "readiness_check_interval"
        )

        # Carregar catálogo
        catalog = load_allowlist(allowlist_path)

        return cls(
            pipe_name=pipe_name,
            max_sessions=max_sessions,
            session_buffer_bytes=session_buffer_bytes,
            log_level=log_level,
            log_max_bytes=log_max_bytes,
            log_backup_count=log_backup_count,
            allowlist_path=allowlist_path,
            metrics_enabled=metrics_enabled,
            metrics_max_history=metrics_max_history,
            metrics_sample_interval=metrics_sample_interval,
            readiness_check_interval=readiness_check_interval,
            catalog=catalog,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serializa para dict (exclui catálogo que não é serializável simples)."""
        return {
            "pipe_name": self.pipe_name,
            "max_sessions": self.max_sessions,
            "session_buffer_bytes": self.session_buffer_bytes,
            "log_level": self.log_level,
            "log_max_bytes": self.log_max_bytes,
            "log_backup_count": self.log_backup_count,
            "allowlist_path": self.allowlist_path,
        }


def _validate_pipe_name(value: Any) -> str:
    """Valida nome do pipe Named Pipe Windows."""
    if not isinstance(value, str):
        raise ConfigError("pipe_name deve ser string")
    PIPE_PREFIX = r"\\.\pipe"
    suffix = PIPE_PREFIX + "\\"
    if not value.startswith(suffix):
        raise ConfigError("pipe_name deve começar com \\\\.\\pipe\\")
    # Validar caracteres permitidos no nome do pipe
    name_part = value[len(PIPE_PREFIX) + 1:]
    if not name_part or len(name_part) > 256:
        raise ConfigError("parte do nome do pipe deve ter 1-256 caracteres")
    # Permitir apenas alfanumérico, hífen, underscore
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name_part):
        raise ConfigError("nome do pipe deve conter apenas [A-Za-z0-9_-]")
    return value


def _validate_int(value: Any, min_val: int, max_val: int, field_name: str) -> int:
    """Valida inteiro dentro de limites (rejeita bool, float)."""
    if isinstance(value, bool):
        raise ConfigError(f"{field_name} não pode ser booleano")
    if not isinstance(value, int):
        raise ConfigError(f"{field_name} deve ser inteiro")
    if not (min_val <= value <= max_val):
        raise ConfigError(f"{field_name} deve estar entre {min_val} e {max_val}")
    return value


def _validate_log_level(value: Any) -> str:
    """Valida nível de log."""
    valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
    if not isinstance(value, str):
        raise ConfigError("log_level deve ser string")
    upper = value.upper()
    if upper not in valid:
        raise ConfigError(f"log_level deve ser um de {sorted(valid)}")
    return upper


def _validate_path(value: Any, field_name: str) -> str:
    """Valida caminho de arquivo."""
    if not isinstance(value, str):
        raise ConfigError(f"{field_name} deve ser string")
    if not value:
        raise ConfigError(f"{field_name} não pode ser vazio")
    # Normalizar mas não resolver (pode não existir ainda)
    return os.path.normpath(value)


def _validate_bool(value: Any) -> bool:
    """Valida booleano exato (rejeita strings, ints, None)."""
    if isinstance(value, bool):
        return value
    raise ConfigError("valor deve ser booleano")


def _validate_float(value: Any, min_val: float, max_val: float, field_name: str) -> float:
    """Valida float dentro de limites (rejeita bool)."""
    if isinstance(value, bool):
        raise ConfigError(f"{field_name} não pode ser booleano")
    if not isinstance(value, (int, float)):
        raise ConfigError(f"{field_name} deve ser número")
    fval = float(value)
    if not (min_val <= fval <= max_val):
        raise ConfigError(f"{field_name} deve estar entre {min_val} e {max_val}")
    return fval


class ConfigError(Exception):
    """Erro de configuração inválida."""
    pass


DEFAULT_CONFIG = {
    "pipe_name": r"\\.\pipe\aether-host",
    "max_sessions": 16,
    "session_buffer_bytes": 65536,
    "log_level": "INFO",
    "log_max_bytes": 1048576,  # 1 MiB
    "log_backup_count": 5,
    "allowlist_path": "allowlist.json",
    # Fase 3.3: métricas e readiness
    "metrics_enabled": True,
    "metrics_max_history": 1000,
    "metrics_sample_interval": 5.0,
    "readiness_check_interval": 10.0,
}


def load_config(config_path: str | None = None) -> HostConfig:
    """
    Carrega configuração de arquivo JSON com validação estrita.
    Se config_path não fornecido, busca em locais padrão.
    """
    # Determinar caminho do arquivo de config
    if config_path is None:
        # Tentar variável de ambiente
        config_path = os.environ.get("AETHER_HOST_CONFIG")
    if config_path is None:
        # Locais padrão
        candidates = [
            Path.cwd() / "config.json",
            Path.cwd() / "host" / "config.json",
            Path(__file__).parent.parent / "config.json",
        ]
        for c in candidates:
            if c.exists():
                config_path = str(c)
                break
    if config_path is None:
        # Usar defaults se nenhum arquivo encontrado
        return HostConfig.from_dict(DEFAULT_CONFIG)

    # Carregar e validar
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ConfigError(f"JSON inválido em {config_path}: {e}") from e
    except OSError as e:
        raise ConfigError(f"Erro lendo {config_path}: {e}") from e

    if not isinstance(data, dict):
        raise ConfigError("configuração deve ser um objeto JSON")

    # Mesclar com defaults (permite configuração parcial)
    merged = {**DEFAULT_CONFIG, **data}
    return HostConfig.from_dict(merged)


def create_default_config_file(path: str) -> None:
    """Cria arquivo de configuração padrão."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)