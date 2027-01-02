"""
Configuração do RAM Guardian.
Carrega e valida guardian.yaml com valores padrão seguros.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Erro de configuração inválida."""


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
        "process_observation": {"enabled": False},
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
        "classification": {
            "high_memory_kb": 262144,
            "significant_share_percent": 20.0,
            "growth_absolute_kb": 65536,
            "growth_percent": 25.0,
            "stable_variation_percent": 10.0,
            "min_samples": 3,
            "persistence_ratio": 0.75,
            "page_size_bytes": 4096,
        },
        "anomaly_detection": {
            "min_samples": 3,
            "high_ram_used_percent": 90.0,
            "high_ram_available_percent": 10.0,
            "pressure_available_percent": 8.0,
            "pressure_ram_used_percent": 90.0,
            "pressure_swap_used_percent": 50.0,
            "growth_absolute_kb": 262144,
            "growth_percent": 15.0,
            "growth_persistence_ratio": 0.75,
            "growth_current_used_percent": 80.0,
            "high_swap_used_percent": 70.0,
            "high_swap_absolute_kb": 262144,
            "swap_growth_absolute_kb": 131072,
            "swap_growth_percent": 20.0,
            "swap_growth_persistence_ratio": 0.75,
            "swap_growth_current_used_percent": 25.0,
            "degradation_available_drop_kb": 131072,
            "degradation_available_drop_percent": 20.0,
            "degradation_persistence_ratio": 0.75,
            "degradation_current_available_percent": 20.0,
            "process_rss_share_percent": 5.0,
            "process_min_rss_kb": 65536,
        },
    }

    # Validações de tipo e range
    VALIDATORS = {
        "monitoring.interval_seconds": (int, lambda v: v >= 1, "deve ser >= 1"),
        "process_observation.enabled": (bool, lambda v: True, "deve ser booleano"),
        "monitoring.max_processes": (int, lambda v: v >= 1, "deve ser >= 1"),
        "storage.max_age_days": (int, lambda v: v >= 0, "deve ser >= 0"),
        "storage.connection_timeout": (int, lambda v: v >= 1, "deve ser >= 1"),
        "logging.level": (
            str,
            lambda v: v.upper() in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
            "nível inválido",
        ),
        "logging.max_size_mb": (int, lambda v: v >= 1, "deve ser >= 1"),
        "logging.backup_count": (int, lambda v: v >= 0, "deve ser >= 0"),
        "logging.format": (str, lambda v: v in ("simple", "json"), "formato inválido"),
        "advanced.collection_timeout": (int, lambda v: v >= 1, "deve ser >= 1"),
        "advanced.db_retry_attempts": (int, lambda v: v >= 0, "deve ser >= 0"),
        "advanced.db_retry_backoff": (float, lambda v: v >= 0, "deve ser >= 0"),
        "classification.high_memory_kb": (int, lambda v: v > 0, "deve ser > 0"),
        "classification.significant_share_percent": (
            float,
            lambda v: 0 < v <= 100,
            "deve estar entre 0 e 100",
        ),
        "classification.growth_absolute_kb": (int, lambda v: v > 0, "deve ser > 0"),
        "classification.growth_percent": (float, lambda v: v > 0, "deve ser > 0"),
        "classification.stable_variation_percent": (
            float,
            lambda v: v >= 0,
            "deve ser >= 0",
        ),
        "classification.min_samples": (int, lambda v: v >= 2, "deve ser >= 2"),
        "classification.persistence_ratio": (
            float,
            lambda v: 0 < v <= 1,
            "deve estar entre 0 e 1",
        ),
        "classification.page_size_bytes": (int, lambda v: v > 0, "deve ser > 0"),
        "anomaly_detection.min_samples": (int, lambda v: v >= 2, "deve ser >= 2"),
        "anomaly_detection.high_ram_used_percent": (
            float,
            lambda v: 0 < v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.high_ram_available_percent": (
            float,
            lambda v: 0 <= v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.pressure_available_percent": (
            float,
            lambda v: 0 <= v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.pressure_ram_used_percent": (
            float,
            lambda v: 0 < v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.pressure_swap_used_percent": (
            float,
            lambda v: 0 <= v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.growth_absolute_kb": (int, lambda v: v > 0, "deve ser > 0"),
        "anomaly_detection.growth_percent": (float, lambda v: v > 0, "deve ser > 0"),
        "anomaly_detection.growth_persistence_ratio": (
            float,
            lambda v: 0 < v <= 1,
            "deve estar entre 0 e 1",
        ),
        "anomaly_detection.growth_current_used_percent": (
            float,
            lambda v: 0 <= v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.high_swap_used_percent": (
            float,
            lambda v: 0 <= v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.high_swap_absolute_kb": (
            int,
            lambda v: v > 0,
            "deve ser > 0",
        ),
        "anomaly_detection.swap_growth_absolute_kb": (
            int,
            lambda v: v > 0,
            "deve ser > 0",
        ),
        "anomaly_detection.swap_growth_percent": (
            float,
            lambda v: v > 0,
            "deve ser > 0",
        ),
        "anomaly_detection.swap_growth_persistence_ratio": (
            float,
            lambda v: 0 < v <= 1,
            "deve estar entre 0 e 1",
        ),
        "anomaly_detection.swap_growth_current_used_percent": (
            float,
            lambda v: 0 <= v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.degradation_available_drop_kb": (
            int,
            lambda v: v > 0,
            "deve ser > 0",
        ),
        "anomaly_detection.degradation_available_drop_percent": (
            float,
            lambda v: v > 0,
            "deve ser > 0",
        ),
        "anomaly_detection.degradation_persistence_ratio": (
            float,
            lambda v: 0 < v <= 1,
            "deve estar entre 0 e 1",
        ),
        "anomaly_detection.degradation_current_available_percent": (
            float,
            lambda v: 0 <= v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.process_rss_share_percent": (
            float,
            lambda v: 0 < v <= 100,
            "deve estar entre 0 e 100",
        ),
        "anomaly_detection.process_min_rss_kb": (int, lambda v: v > 0, "deve ser > 0"),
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
            raise ConfigError(
                f"Arquivo de configuração não encontrado: {self._config_path}"
            )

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
            if (
                key in result
                and isinstance(result[key], dict)
                and isinstance(value, dict)
            ):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    def _validate(self) -> None:
        """Valida tipos, ranges e caminhos."""
        for path, (expected_type, validator, msg) in self.VALIDATORS.items():
            value = self._get_nested(self._validated, path)
            if not isinstance(value, expected_type):
                raise ConfigError(
                    f"{path}: tipo inválido, esperado {expected_type.__name__}, got {type(value).__name__}"
                )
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

    @property
    def classification_high_memory_kb(self) -> int:
        return self._validated["classification"]["high_memory_kb"]

    @property
    def classification_significant_share_percent(self) -> float:
        return self._validated["classification"]["significant_share_percent"]

    @property
    def classification_growth_absolute_kb(self) -> int:
        return self._validated["classification"]["growth_absolute_kb"]

    @property
    def classification_growth_percent(self) -> float:
        return self._validated["classification"]["growth_percent"]

    @property
    def classification_stable_variation_percent(self) -> float:
        return self._validated["classification"]["stable_variation_percent"]

    @property
    def classification_min_samples(self) -> int:
        return self._validated["classification"]["min_samples"]

    @property
    def classification_persistence_ratio(self) -> float:
        return self._validated["classification"]["persistence_ratio"]

    @property
    def classification_page_size_bytes(self) -> int:
        return self._validated["classification"]["page_size_bytes"]

    @property
    def anomaly_detection(self) -> dict[str, Any]:
        return dict(self._validated["anomaly_detection"])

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
