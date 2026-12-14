"""
Aether Host — Fundação da Fase 3.1 + Catálogo Allowlisted Fase 3.2 + Readiness/Métricas Fase 3.3 + Process Manager Fase 3.4
Agente Windows para execução local de aplicações autorizadas.
"""

__version__ = "0.1.0-fase3.4"
__author__ = "Project Aether"

from aether_host.config import load_config, HostConfig
from aether_host.models import (
    CatalogItem,
    SessionState,
    HealthState,
    ReadinessState,
    ComponentStatus,
    ModelError,
)
from aether_host.catalog import (
    CatalogManager,
    CatalogItemPublic,
    CatalogError,
    _ExecutionConfig,
    load_allowlist,
)
from aether_host.validators import ValidationError
from aether_host.readiness import (
    ReadinessContext,
    get_readiness_context,
    reset_readiness_context,
    ComponentHealth,
)
from aether_host.metrics import (
    MetricsCollector,
    get_metrics_collector,
    reset_metrics_collector,
    SnapshotMetrics,
)
from aether_host.process_manager import (
    ProcessManager,
    get_process_manager,
    reset_process_manager,
    ProcessLaunchResult,
    LaunchError,
    ProcessNotFoundError,
    JobObjectError,
)
from aether_host.conpty_manager import (
    ConPtyManager,
    ConPtySession,
    BoundedOutputBuffer,
    AnsiProcessor,
    get_conpty_manager,
    reset_conpty_manager,
    ConPtyManagerError,
    ConPtyCreationError,
    ConPtyResizeError,
    SessionNotFoundError,
    SessionClosedError,
)
from aether_host.ipc_server import (
    IpcServer,
    IpcHandler,
    IpcError,
    PipeConnection,
    SecureNamedPipeServer,
    connect_named_pipe,
    MessageType,
    FrameHeader,
    encode_frame,
    decode_frame,
    ProtocolError,
    MAX_FRAME_BYTES,
    MAGIC,
    VERSION,
)

__all__ = [
    "load_config",
    "HostConfig",
    "CatalogItem",
    "CatalogItemPublic",
    "CatalogManager",
    "CatalogError",
    "ValidationError",
    "ModelError",
    "SessionState",
    "HealthState",
    "ReadinessState",
    "ComponentStatus",
    "_ExecutionConfig",
    "load_allowlist",
    "ReadinessContext",
    "get_readiness_context",
    "reset_readiness_context",
    "ComponentHealth",
    "MetricsCollector",
    "get_metrics_collector",
    "reset_metrics_collector",
    "SnapshotMetrics",
    "ProcessManager",
    "get_process_manager",
    "reset_process_manager",
    "ProcessLaunchResult",
    "LaunchError",
    "ProcessNotFoundError",
    "JobObjectError",
    "ConPtyManager",
    "ConPtySession",
    "BoundedOutputBuffer",
    "AnsiProcessor",
    "get_conpty_manager",
    "reset_conpty_manager",
    "ConPtyManagerError",
    "ConPtyCreationError",
    "ConPtyResizeError",
    "SessionNotFoundError",
    "SessionClosedError",
    "IpcServer",
    "IpcHandler",
    "IpcError",
    "PipeConnection",
    "SecureNamedPipeServer",
    "connect_named_pipe",
    "MessageType",
    "FrameHeader",
    "encode_frame",
    "decode_frame",
    "ProtocolError",
    "MAX_FRAME_BYTES",
    "MAGIC",
    "VERSION",
]