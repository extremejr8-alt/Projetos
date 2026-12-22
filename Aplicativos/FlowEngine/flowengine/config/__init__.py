from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class ProjectSettings(BaseModel):
    name: str = "FlowEngine"
    version: str = "0.1.0"


class APISettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    @classmethod
    def from_config(cls, values: dict[str, Any]) -> "APISettings":
        try:
            settings = cls(**values)
        except ValidationError as exc:
            raise ValueError(f"Configuração inválida na API: {exc}") from exc
        if settings.host not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Unauthenticated FlowEngine API must bind to loopback")
        return settings


class StorageSettings(BaseModel):
    sqlite_path: Path = Path("data/flowengine.db")
    timeout_seconds: float = Field(default=5.0, gt=0)
    wal_enabled: bool = True
    backup_enabled: bool = True


class LoggingSettings(BaseModel):
    config_path: Path = Path("config/logging.yaml")
    file_path: Path = Path("logs/flowengine.log")
    level: str = "INFO"


class RetrySettings(BaseModel):
    max_attempts: int = Field(default=5, ge=1)
    initial_delay_seconds: int = Field(default=2, ge=1)
    max_delay_seconds: int = Field(default=300, ge=1)


class ExecutionSettings(BaseModel):
    enabled: bool = False
    max_concurrent_workflows: int = Field(default=1, ge=1)
    max_concurrent_tasks: int = Field(default=2, ge=1)
    recovery_enabled: bool = True
    retry: RetrySettings = Field(default_factory=RetrySettings)
    idempotency_ttl_hours: int = Field(default=24, ge=1, le=168)


class PluginItemSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True


class PluginSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    directories: list[Path] = Field(default_factory=lambda: [Path("plugins")])
    auto_load: bool = True
    items: dict[str, PluginItemSettings] = Field(default_factory=dict)

    @field_validator("directories")
    @classmethod
    def _validate_directories(cls, dirs: list[Path]) -> list[Path]:
        for d in dirs:
            if not str(d).strip():
                raise ValueError("Plugin directory path cannot be empty")
        return dirs

    @field_validator("items")
    @classmethod
    def _validate_items(cls, items: dict[str, PluginItemSettings]) -> dict[str, PluginItemSettings]:
        for key in items:
            if not key.strip() or "/" not in key:
                raise ValueError(f"Invalid plugin item key '{key}': expected 'namespace/name'")
        return items


class MonitoringSettings(BaseModel):
    enabled: bool = False
    health_check_interval_seconds: int = Field(default=30, ge=1)


class CredentialsSettings(BaseModel):
    """Credentials provider settings."""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="sqlite", pattern="^(sqlite|env)$")
    master_key: str | None = Field(default=None, exclude=True)  # Not loaded from YAML, only env
    admin_token: str | None = Field(default=None, exclude=True)  # Not loaded from YAML, only env


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    project: ProjectSettings = Field(default_factory=ProjectSettings)
    api: APISettings = Field(default_factory=APISettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    execution: ExecutionSettings = Field(default_factory=ExecutionSettings)
    monitoring: MonitoringSettings = Field(default_factory=MonitoringSettings)
    plugins: PluginSettings = Field(default_factory=PluginSettings)
    credentials: CredentialsSettings = Field(default_factory=CredentialsSettings)
    base_dir: Path = Field(default_factory=Path.cwd, exclude=True)

    def resolve_path(self, value: Path) -> Path:
        return value if value.is_absolute() else (self.base_dir / value).resolve()

    @property
    def database_path(self) -> Path:
        return self.resolve_path(self.storage.sqlite_path)

    @property
    def log_path(self) -> Path:
        return self.resolve_path(self.logging.file_path)

    def resolve_plugin_directories(self) -> list[Path]:
        return [self.resolve_path(directory) for directory in self.plugins.directories]

    @classmethod
    def load(cls, config_path: str | Path | None = None, *, base_dir: str | Path | None = None) -> "Settings":
        path = Path(config_path).expanduser() if config_path is not None else Path("config/settings.yaml")
        root = Path(base_dir).expanduser().resolve() if base_dir is not None else (path.resolve().parent.parent if path.is_absolute() else Path.cwd())
        if not path.is_absolute():
            path = root / path
        raw: dict[str, Any] = {}
        if path.exists():
            try:
                loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError) as exc:
                raise ValueError(f"Não foi possível carregar configuração {path}: {exc}") from exc
            if loaded is not None and not isinstance(loaded, dict):
                raise ValueError(f"Configuração deve ser um mapa YAML: {path}")
            raw = loaded or {}

        env_fields = {
            "FLOWENGINE_PROJECT_NAME": ("project", "name"),
            "FLOWENGINE_PROJECT_VERSION": ("project", "version"),
            "FLOWENGINE_API_HOST": ("api", "host"),
            "FLOWENGINE_API_PORT": ("api", "port"),
            "FLOWENGINE_STORAGE_SQLITE_PATH": ("storage", "sqlite_path"),
            "FLOWENGINE_STORAGE_TIMEOUT_SECONDS": ("storage", "timeout_seconds"),
            "FLOWENGINE_STORAGE_WAL_ENABLED": ("storage", "wal_enabled"),
            "FLOWENGINE_STORAGE_BACKUP_ENABLED": ("storage", "backup_enabled"),
            "FLOWENGINE_LOGGING_FILE_PATH": ("logging", "file_path"),
            "FLOWENGINE_LOGGING_LEVEL": ("logging", "level"),
            "FLOWENGINE_EXECUTION_ENABLED": ("execution", "enabled"),
            "FLOWENGINE_PLUGINS_ENABLED": ("plugins", "enabled"),
            "FLOWENGINE_PLUGINS_AUTO_LOAD": ("plugins", "auto_load"),
            "FLOWENGINE_CREDENTIALS_MASTER_KEY": ("credentials", "master_key"),
            "FLOWENGINE_ADMIN_TOKEN": ("credentials", "admin_token"),
            "FLOWENGINE_CREDENTIALS_PROVIDER": ("credentials", "provider"),
        }
        for variable, (section, field) in env_fields.items():
            if variable in os.environ:
                if section in raw and not isinstance(raw[section], dict):
                    raise ValueError(f"Seção de configuração inválida: {section}")
                raw.setdefault(section, {})[field] = os.environ[variable]
        try:
            api = APISettings.from_config(raw.get("api", {}))
            return cls.model_validate({**raw, "api": api, "base_dir": root})
        except ValidationError as exc:
            raise ValueError(f"Configuração inválida em {path}: {exc}") from exc
