"""
RAM Guardian - Monitor de recursos para Android/Termux.
"""

__version__ = "1.1.0"
__phase__ = "1.1"
__description__ = "Monitoramento periódico de RAM, CPU e processos com persistência SQLite"

from .config import Config, get_config, ConfigError
from .memory import MemoryCollector, MemorySample, collect_memory
from .cpu import CPUCollector, CPUSample, ProcessCPUSample, collect_cpu_global, collect_cpu_processes
from .storage import Storage, get_storage, StorageError
from .monitor import Monitor, run_monitor, MonitorStats
from .logging_config import setup_logging, get_logger, LoggedOperation

__all__ = [
    # Config
    "Config", "get_config", "ConfigError",
    # Memory
    "MemoryCollector", "MemorySample", "collect_memory",
    # CPU
    "CPUCollector", "CPUSample", "ProcessCPUSample", "collect_cpu_global", "collect_cpu_processes",
    # Storage
    "Storage", "get_storage", "StorageError",
    # Monitor
    "Monitor", "run_monitor", "MonitorStats",
    # Logging
    "setup_logging", "get_logger", "LoggedOperation",
    "ClassificationConfig", "ProcessClassifier", "ProcessObservation",
    "ProcessClassification", "ProcessMemoryMetrics", "ProcessIdentityKey",
    "AnomalyConfig", "AnomalyDetector", "Anomaly", "AnomalyDetectionResult",
    "MemoryObservation",
    "AnalysisResult", "AnalysisService", "render_json", "render_terminal", "to_dict",
]

from .process_classifier import (ClassificationConfig, ProcessClassifier, ProcessObservation, ProcessClassification, ProcessMemoryMetrics, ProcessIdentityKey)

from .anomaly_detector import AnomalyConfig, AnomalyDetector, Anomaly, AnomalyDetectionResult, MemoryObservation

from .analysis_service import AnalysisResult, AnalysisService
from .analysis_presenter import render_json, render_terminal, to_dict
