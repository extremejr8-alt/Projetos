"""
RAM Guardian - Monitor de recursos para Android/Termux.
"""

__version__ = "1.1.0"
__phase__ = "1.1"
__description__ = (
    "Monitoramento periódico de RAM, CPU e processos com persistência SQLite"
)

from .config import Config, ConfigError, get_config
from .cpu import (
    CPUCollector,
    CPUSample,
    ProcessCPUSample,
    collect_cpu_global,
    collect_cpu_processes,
)
from .logging_config import LoggedOperation, get_logger, setup_logging
from .memory import MemoryCollector, MemorySample, collect_memory
from .monitor import Monitor, MonitorStats, run_monitor
from .storage import Storage, StorageError, get_storage

__all__ = [
    # Config
    "Config",
    "get_config",
    "ConfigError",
    # Memory
    "MemoryCollector",
    "MemorySample",
    "collect_memory",
    # CPU
    "CPUCollector",
    "CPUSample",
    "ProcessCPUSample",
    "collect_cpu_global",
    "collect_cpu_processes",
    # Storage
    "Storage",
    "get_storage",
    "StorageError",
    # Monitor
    "Monitor",
    "run_monitor",
    "MonitorStats",
    # Logging
    "setup_logging",
    "get_logger",
    "LoggedOperation",
    "ClassificationConfig",
    "ProcessClassifier",
    "ProcessObservation",
    "ProcessClassification",
    "ProcessMemoryMetrics",
    "ProcessIdentityKey",
    "AnomalyConfig",
    "AnomalyDetector",
    "Anomaly",
    "AnomalyDetectionResult",
    "MemoryObservation",
    "AnalysisResult",
    "AnalysisService",
    "render_json",
    "render_terminal",
    "to_dict",
]

from .analysis_presenter import render_json, render_terminal, to_dict
from .analysis_service import AnalysisResult, AnalysisService
from .anomaly_detector import (
    Anomaly,
    AnomalyConfig,
    AnomalyDetectionResult,
    AnomalyDetector,
    MemoryObservation,
)
from .process_classifier import (
    ClassificationConfig,
    ProcessClassification,
    ProcessClassifier,
    ProcessIdentityKey,
    ProcessMemoryMetrics,
    ProcessObservation,
)
