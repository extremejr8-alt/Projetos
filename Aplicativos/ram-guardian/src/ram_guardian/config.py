"""
Configuração do RAM Guardian.
Carrega e valida guardian.yaml com valores padrão seguros.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Erro de configuração inválida."""
    pass


class Config:
    """Configuração validada do RAM Guardian."""
    
    # Valores padrão seguros
    DEFAULTS = {
        "read_only": True,
        "monitoring": {
            "interval_seconds": 30,
            "collect_processes": True,
            "max_processes": 50,
            "include_threads": False,
        },
        "storage": {
            "path": "data/ram_guardian.db",
            "max_age_days": 30,
            "wal_mode": True,
            "connection_timeout": 10,
        },
        "logging": {
            "level": "INFO",
            "path": "logs/ram_guardian.log",
            "max_size_mb": 10,
            "backup_count": 5,
            "format": "simple",
            "iso_timestamps": True,
        },
        "advanced": {
            "collection_timeout": 5,
            "db_retry_attempts": 3,
            "db_retry_backoff": 0.5,
        },
    }
    
    # Validações de tipo e range
    VALIDATORS = {
        "monitoring.interval_seconds": (int, lambda v: v >= 1, "deve ser >= 1"),
        "monitoring.max_processes": (int, lambda v: v >= 1, "deve ser >= 1"),
        "storage.max_age_days": (int, lambda v: v >= 0, "deve ser >= 0"),
        "storage.connection_timeout": (int, lambda v: v >= 1, "deve ser >= 1"),
        "logging.level": (str, lambda v: v.upper() in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"), "nível inválido"),
        "logging.max_size_mb": (int, lambda v: v >= 1, "deve ser >= 1"),
        "logging.backup_count": (int, lambda v: v >= 0, "deve ser >= 0"),
        "logging.format": (str, lambda v: v in ("simple", "json"), "formato inválido"),
        "advanced.collection_timeout": (int, lambda v: v >= 1, "deve ser >= 1"),
        "advanced.db_retry_attempts": (int, lambda v: v >= 0, "deve ser >= 0"),
        "advanced.db_retry_backoff": (float, lambda v: v >= 0, "deve ser >= 0"),
    }
    
    def __init__(self, config_path: str | Path | None = None):
        self._config_path = Path(config_path) if config_path else self._find_config()
        self._raw: dict[str, Any] = {}
        self._validated: dict[str, Any] = {}
        self._load()
    
    def _find_config(self) -> Path:
        """Localiza guardian.yaml no diretório do projeto."""
        # Tenta diretório do arquivo atual
        base = Path(__file__).parent.parent.parent
        candidates = [
            base / "config" / "guardian.yaml",
            Path.cwd() / "config" / "guardian.yaml",
            Path("/etc/ram_guardian/guardian.yaml"),
        ]
        for c in candidates:
            if c.exists():
                return c
        # Retorna padrão mesmo se não existir (erro será em _load)
        return base / "config" / "guardian.yaml"
    
    def _load(self) -> None:
        """Carrega e valida YAML."""
        if not self._config_path.exists():
            raise ConfigError(f"Arquivo de configuração não encontrado: {self._config_path}")
        
        with open(self._config_path, "r", encoding="utf-8") as f:
            self._raw = yaml.safe_load(f) or {}
        
        if not isinstance(self._raw, dict):
            raise ConfigError("Configuração YAML deve ser um objeto/dicionário")
        
        # Mescla com defaults
        self._validated = self._deep_merge(self.DEFAULTS.copy(), self._raw)
        
        # Validações
        self._validate()
        
        # Verifica read_only: deve ser true no YAML original
        raw_read_only = self._raw.get("read_only")
        if raw_read_only is not True:
            raise ConfigError("Configuração deve ter 'read_only: true'")
    
    def _deep_merge(self, base: dict, override: dict) -> dict:
        """Merge recursivo de dicionários."""
        result = base.copy()
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result
    
    def _validate(self) -> None:
        """Valida tipos, ranges e caminhos."""
        for path, (expected_type, validator, msg) in self.VALIDATORS.items():
            value = self._get_nested(self._validated, path)
            if not isinstance(value, expected_type):
                raise ConfigError(f"{path}: tipo inválido, esperado {expected_type.__name__}, got {type(value).__name__}")
            if not validator(value):
                raise ConfigError(f"{path}: {msg} (valor: {value})")
        
        # Valida caminhos (resolve relativos ao diretório do arquivo de config)
        config_dir = self._config_path.parent
        storage_path = Path(self._validated["storage"]["path"])
        if not storage_path.is_absolute():
            storage_path = config_dir / storage_path
        self._validated["storage"]["_resolved_path"] = storage_path.resolve()
        
        log_path = Path(self._validated["logging"]["path"])
        if not log_path.is_absolute():
            log_path = config_dir / log_path
        self._validated["logging"]["_resolved_path"] = log_path.resolve()
    
    def _get_nested(self, d: dict, path: str) -> Any:
        """Acessa chave aninhada com notação de ponto."""
        keys = path.split(".")
        for k in keys:
            d = d[k]
        return d
    
    def _clean_dict(self, d: dict) -> dict:
        """Remove chaves internas (prefixo _) recursivamente."""
        result = {}
        for k, v in d.items():
            if k.startswith("_"):
                continue
            if isinstance(v, dict):
                result[k] = self._clean_dict(v)
            else:
                result[k] = v
        return result
    
    # Propriedades tipadas para acesso conveniente
    
    @property
    def read_only(self) -> bool:
        return self._validated["read_only"]
    
    @property
    def monitoring_interval(self) -> int:
        return self._validated["monitoring"]["interval_seconds"]
    
    @property
    def collect_processes(self) -> bool:
        return self._validated["monitoring"]["collect_processes"]
    
    @property
    def max_processes(self) -> int:
        return self._validated["monitoring"]["max_processes"]
    
    @property
    def include_threads(self) -> bool:
        return self._validated["monitoring"]["include_threads"]
    
    @property
    def storage_path(self) -> Path:
        return self._validated["storage"]["_resolved_path"]
    
    @property
    def max_age_days(self) -> int:
        return self._validated["storage"]["max_age_days"]
    
    @property
    def wal_mode(self) -> bool:
        return self._validated["storage"]["wal_mode"]
    
    @property
    def connection_timeout(self) -> int:
        return self._validated["storage"]["connection_timeout"]
    
    @property
    def log_level(self) -> str:
        return self._validated["logging"]["level"].upper()
    
    @property
    def log_path(self) -> Path:
        return self._validated["logging"]["_resolved_path"]
    
    @property
    def log_max_size_mb(self) -> int:
        return self._validated["logging"]["max_size_mb"]
    
    @property
    def log_backup_count(self) -> int:
        return self._validated["logging"]["backup_count"]
    
    @property
    def log_format(self) -> str:
        return self._validated["logging"]["format"]
    
    @property
    def log_iso_timestamps(self) -> bool:
        return self._validated["logging"]["iso_timestamps"]
    
    @property
    def collection_timeout(self) -> int:
        return self._validated["advanced"]["collection_timeout"]
    
    @property
    def db_retry_attempts(self) -> int:
        return self._validated["advanced"]["db_retry_attempts"]
    
    @property
    def db_retry_backoff(self) -> float:
        return self._validated["advanced"]["db_retry_backoff"]
    
    def to_dict(self) -> dict[str, Any]:
        """Retorna configuração validada (sem chaves internas)."""
        return self._clean_dict(self._validated)


# Instância global singleton
_config_instance: Config | None = None


def get_config(config_path: str | Path | None = None) -> Config:
    """Obtém instância singleton de configuração."""
    global _config_instance
    if _config_instance is None:
        _config_instance = Config(config_path)
    return _config_instance


def reset_config() -> None:
    """Reseta singleton (útil para testes)."""
    global _config_instance
    _config_instance = None
