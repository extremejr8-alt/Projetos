"""
Readiness State Machine do Aether Host — Fase 3.3
Estados granulares de saúde local, separando Host local vs sessão gráfica vs Core.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from threading import RLock
from typing import Any


class ReadinessState(str, Enum):
    """Estados granulares de readiness do Host local."""

    # Host não iniciou
    UNINITIALIZED = "uninitialized"
    # Host iniciou, carregando config e validando ambiente
    INITIALIZING = "initializing"
    # Host local pronto (config válida, pipes criados, sem erros críticos)
    LOCAL_READY = "local_ready"
    # Sessão gráfica do usuário acessível (ConPTY disponível)
    GUI_SESSION_READY = "gui_session_ready"
    # Core conectado e pareado (Etapa 4+)
    CORE_CONNECTED = "core_connected"
    # Degradado: funcionalidade parcial (ex: GUI indisponível mas Host local ok)
    DEGRADED = "degraded"
    # Parando graciosamente
    STOPPING = "stopping"
    # Parado
    STOPPED = "stopped"
    # Erro crítico irrecuperável
    CRITICAL_ERROR = "critical_error"


class ComponentStatus(str, Enum):
    """Status de componentes individuais."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    ERROR = "error"


@dataclass(frozen=True)
class ComponentHealth:
    """Saúde de um componente individual."""

    name: str
    status: ComponentStatus
    details: str = ""
    last_check: float = field(default_factory=time.monotonic)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "details": self.details,
            "last_check": self.last_check,
        }


@dataclass
class ReadinessContext:
    """Contexto completo de readiness com máquina de estados."""

    # Estado atual
    state: ReadinessState = ReadinessState.UNINITIALIZED

    # Componentes monitorados
    components: dict[str, ComponentHealth] = field(default_factory=dict)

    # Timestamp de transições
    state_entered_at: float = field(default_factory=time.monotonic)
    last_state_change: float = field(default_factory=time.monotonic)

    # Contadores
    transition_count: int = 0
    error_count: int = 0

    # Lock para thread safety
    _lock: RLock = field(default_factory=RLock, repr=False)

    # Transições válidas (estado_atual -> estados_válidos)
    _VALID_TRANSITIONS: dict[ReadinessState, set[ReadinessState]] = field(
        default_factory=lambda: {
            ReadinessState.UNINITIALIZED: {ReadinessState.INITIALIZING, ReadinessState.CRITICAL_ERROR},
            ReadinessState.INITIALIZING: {ReadinessState.LOCAL_READY, ReadinessState.DEGRADED, ReadinessState.CRITICAL_ERROR},
            ReadinessState.LOCAL_READY: {ReadinessState.GUI_SESSION_READY, ReadinessState.DEGRADED, ReadinessState.STOPPING, ReadinessState.CRITICAL_ERROR},
            ReadinessState.GUI_SESSION_READY: {ReadinessState.CORE_CONNECTED, ReadinessState.DEGRADED, ReadinessState.STOPPING, ReadinessState.CRITICAL_ERROR},
            ReadinessState.CORE_CONNECTED: {ReadinessState.DEGRADED, ReadinessState.STOPPING, ReadinessState.CRITICAL_ERROR},
            ReadinessState.DEGRADED: {ReadinessState.LOCAL_READY, ReadinessState.GUI_SESSION_READY, ReadinessState.CORE_CONNECTED, ReadinessState.STOPPING, ReadinessState.CRITICAL_ERROR},
            ReadinessState.STOPPING: {ReadinessState.STOPPED},
            ReadinessState.STOPPED: set(),
            ReadinessState.CRITICAL_ERROR: {ReadinessState.STOPPING},
        },
        repr=False,
    )

    def transition(self, new_state: ReadinessState, reason: str = "") -> bool:
        """Tenta transicionar para novo estado. Retorna True se bem-sucedido."""
        with self._lock:
            valid_next = self._VALID_TRANSITIONS.get(self.state, set())
            if new_state not in valid_next:
                return False

            old_state = self.state
            self.state = new_state
            now = time.monotonic()
            self.state_entered_at = now
            self.last_state_change = now
            self.transition_count += 1

            # Registrar componente de estado se não existir
            if "readiness_state" not in self.components:
                self.components["readiness_state"] = ComponentHealth(
                    name="readiness_state",
                    status=ComponentStatus.HEALTHY,
                    details=f"{old_state.value} -> {new_state.value}: {reason}",
                    last_check=now,
                )
            else:
                self.components["readiness_state"] = ComponentHealth(
                    name="readiness_state",
                    status=ComponentStatus.HEALTHY if new_state not in (ReadinessState.DEGRADED, ReadinessState.CRITICAL_ERROR) else ComponentStatus.DEGRADED,
                    details=f"{old_state.value} -> {new_state.value}: {reason}",
                    last_check=now,
                )

            return True

    def force_transition(self, new_state: ReadinessState, reason: str = "") -> None:
        """Força transição ignorando validação (para erros críticos)."""
        with self._lock:
            old_state = self.state
            self.state = new_state
            now = time.monotonic()
            self.state_entered_at = now
            self.last_state_change = now
            self.transition_count += 1
            self.error_count += 1

            self.components["readiness_state"] = ComponentHealth(
                name="readiness_state",
                status=ComponentStatus.ERROR if new_state == ReadinessState.CRITICAL_ERROR else ComponentStatus.DEGRADED,
                details=f"FORCED {old_state.value} -> {new_state.value}: {reason}",
                last_check=now,
            )

    def update_component(self, name: str, status: ComponentStatus, details: str = "") -> None:
        """Atualiza saúde de um componente."""
        with self._lock:
            self.components[name] = ComponentHealth(
                name=name,
                status=status,
                details=details,
                last_check=time.monotonic(),
            )

    def get_component(self, name: str) -> ComponentHealth | None:
        """Obtém saúde de um componente."""
        with self._lock:
            return self.components.get(name)

    def get_overall_health(self) -> ComponentStatus:
        """Calcula saúde geral baseada em componentes."""
        with self._lock:
            if not self.components:
                return ComponentStatus.UNAVAILABLE

            statuses = [c.status for c in self.components.values()]

            if ComponentStatus.ERROR in statuses:
                return ComponentStatus.ERROR
            if ComponentStatus.DEGRADED in statuses:
                return ComponentStatus.DEGRADED
            if ComponentStatus.UNAVAILABLE in statuses:
                return ComponentStatus.UNAVAILABLE
            return ComponentStatus.HEALTHY

    def is_ready_for_launch(self) -> bool:
        """Verifica se Host pode lançar itens do catálogo."""
        with self._lock:
            return self.state in (
                ReadinessState.LOCAL_READY,
                ReadinessState.GUI_SESSION_READY,
                ReadinessState.CORE_CONNECTED,
            )

    def is_ready_for_core(self) -> bool:
        """Verifica se Host está pronto para conexão Core."""
        with self._lock:
            return self.state in (
                ReadinessState.GUI_SESSION_READY,
                ReadinessState.CORE_CONNECTED,
            )

    def to_dict(self) -> dict[str, Any]:
        """Serializa para dict."""
        with self._lock:
            return {
                "state": self.state.value,
                "state_entered_at": self.state_entered_at,
                "last_state_change": self.last_state_change,
                "transition_count": self.transition_count,
                "error_count": self.error_count,
                "overall_health": self.get_overall_health().value,
                "components": {name: comp.to_dict() for name, comp in self.components.items()},
                "ready_for_launch": self.is_ready_for_launch(),
                "ready_for_core": self.is_ready_for_core(),
            }


# Instância global singleton
_readiness_context: ReadinessContext | None = None
_context_lock = RLock()


def get_readiness_context() -> ReadinessContext:
    """Obtém instância singleton do contexto de readiness."""
    global _readiness_context
    with _context_lock:
        if _readiness_context is None:
            _readiness_context = ReadinessContext()
        return _readiness_context


def reset_readiness_context() -> None:
    """Reseta contexto (apenas para testes)."""
    global _readiness_context
    with _context_lock:
        _readiness_context = None