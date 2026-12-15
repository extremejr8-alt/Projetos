from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path


_SECRET = re.compile(r"(?i)(password|token|api[_-]?key|secret)(\s*[=:]\s*)([^\s&,;]+)")


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        original = record.msg
        original_args = record.args
        try:
            record.msg = redact(record.getMessage())
            record.args = ()
            return super().format(record)
        finally:
            record.msg = original
            record.args = original_args


def configure_logging(config_path: Path, log_path: Path, level: str = "INFO") -> None:
    options = {"max_bytes": 1_048_576, "backup_count": 3, "format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}
    if config_path.exists():
        import yaml

        try:
            loaded = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise ValueError(f"Configuração de logging inválida em {config_path}: {exc}") from exc
        if not isinstance(loaded, dict) or not isinstance(loaded.get("logging", {}), dict):
            raise ValueError(f"Configuração de logging deve ser um mapa: {config_path}")
        options.update(loaded.get("logging", {}))
    level = level or options.get("level", "INFO")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    numeric_level = getattr(logging, level.upper(), None)
    if not isinstance(numeric_level, int):
        raise ValueError(f"Nível de log inválido: {level}")
    formatter = RedactingFormatter(str(options["format"]))
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    file_handler = RotatingFileHandler(log_path, maxBytes=int(options["max_bytes"]), backupCount=int(options["backup_count"]), encoding="utf-8")
    file_handler.setFormatter(formatter)
    console.setLevel(numeric_level)
    file_handler.setLevel(numeric_level)
    root = logging.getLogger()
    for handler in root.handlers[:]:
        root.removeHandler(handler)
        handler.close()
    root.setLevel(numeric_level)
    root.addHandler(console)
    root.addHandler(file_handler)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def redact(value: object) -> str:
    return _SECRET.sub(r"\1\2[REDACTED]", str(value))
