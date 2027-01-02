"""
Configuração de logging do RAM Guardian.
"""

from __future__ import annotations

import logging
import logging.config
import logging.handlers

from .config import get_config


def setup_logging(
    config=None,
    level_override: str | None = None,
    console_stream: str = "stdout",
) -> logging.Logger:
    """
    Configura logging baseado no guardian.yaml.

    Args:
        config: Instância de Config (opcional, usa singleton se None)
        level_override: Sobrescreve nível (ex: "DEBUG" para CLI verbose)

    Returns:
        Logger raiz configurado.
    """
    config = config or get_config()

    log_path = config.log_path
    log_path.parent.mkdir(parents=True, exist_ok=True)

    level = (level_override or config.log_level).upper()

    # Formato
    if config.log_format == "json":
        fmt = '{"time": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "message": "%(message)s"}'
        datefmt = (
            "%Y-%m-%dT%H:%M:%S%z" if config.log_iso_timestamps else "%Y-%m-%d %H:%M:%S"
        )
    else:
        fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        datefmt = (
            "%Y-%m-%dT%H:%M:%S%z" if config.log_iso_timestamps else "%Y-%m-%d %H:%M:%S"
        )

    # Configuração via dictConfig
    logging_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "format": fmt,
                "datefmt": datefmt,
            },
        },
        "handlers": {
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "formatter": "default",
                "filename": str(log_path),
                "maxBytes": config.log_max_size_mb * 1024 * 1024,
                "backupCount": config.log_backup_count,
                "encoding": "utf-8",
            },
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "default",
                "stream": f"ext://sys.{console_stream}",
            },
        },
        "root": {
            "level": level,
            "handlers": ["file", "console"],
        },
        "loggers": {
            "ram_guardian": {
                "level": level,
                "handlers": ["file", "console"],
                "propagate": False,
            },
        },
    }

    logging.config.dictConfig(logging_config)

    logger = logging.getLogger("ram_guardian")
    logger.info(
        "Logging configurado",
        extra={
            "level": level,
            "path": str(log_path),
            "max_size_mb": config.log_max_size_mb,
            "backup_count": config.log_backup_count,
        },
    )

    return logger


def get_logger(name: str) -> logging.Logger:
    """Obtém logger filho do ram_guardian."""
    return logging.getLogger(f"ram_guardian.{name}")


# Context manager para logging de operações
class LoggedOperation:
    """Context manager que loga início/fim/falha de uma operação."""

    def __init__(self, logger: logging.Logger, operation: str, **extra):
        self.logger = logger
        self.operation = operation
        self.extra = extra
        self.start_time = None

    def __enter__(self):
        import time

        self.start_time = time.time()
        self.logger.info(f"Iniciando: {self.operation}", extra=self.extra)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        import time

        duration = time.time() - self.start_time
        if exc_type is None:
            self.logger.info(
                f"Concluído: {self.operation}",
                extra={**self.extra, "duration_ms": round(duration * 1000, 2)},
            )
        else:
            self.logger.error(
                f"Falhou: {self.operation} - {exc_val}",
                extra={
                    **self.extra,
                    "duration_ms": round(duration * 1000, 2),
                    "error": str(exc_val),
                },
            )
        return False  # Não suprime exceção
