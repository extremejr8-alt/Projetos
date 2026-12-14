"""
IPC Client para comunicação com Aether Host Agent via Named Pipe.
Implementa o mesmo protocolo binário do servidor (Fase 3.6).
"""

from __future__ import annotations

import json
import struct
import threading
import time
import uuid
from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, Signal, QTimer

# Importar do host agent o protocolo
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from aether_host.ipc_server import (
    MAX_FRAME_BYTES,
    MAGIC,
    VERSION,
    MessageType,
    FrameHeader,
    encode_frame,
    decode_frame,
    ProtocolError,
    connect_named_pipe,
    PipeConnection,
)
import ctypes
from aether_host.win32 import (
    kernel32,
    wintypes,
    OVERLAPPED,
    ERROR_IO_PENDING,
    WAIT_OBJECT_0,
    INFINITE,
)


class IpcClientState(IntEnum):
    """Estados do cliente IPC."""
    DISCONNECTED = 0
    CONNECTING = 1
    CONNECTED = 2
    HANDSHAKING = 3
    READY = 4
    ERROR = 5


@dataclass
class SessionInfo:
    """Informações de sessão para a UI."""
    session_id: str
    item_id: str
    state: str
    pid: int
    type: str
    cols: int
    rows: int
    client_attached: bool = False


@dataclass
class CatalogItem:
    """Item do catálogo para a UI."""
    item_id: str
    item_type: str
    display_name: str
    requires_confirmation: bool
    persistence_policy: str


@dataclass
class HealthInfo:
    """Informações de saúde do Host."""
    state: str
    host_version: str
    uptime_seconds: float
    active_sessions: int
    max_sessions: int
    local_time: str
    components: dict[str, str]


class IpcClient(QObject):
    """Cliente IPC assíncrono para comunicação com Host Agent."""

    # Sinais Qt para comunicação thread-safe com UI
    connected = Signal()
    disconnected = Signal(str)  # motivo
    error_occurred = Signal(str)  # mensagem de erro
    health_updated = Signal(HealthInfo)
    catalog_updated = Signal(list)  # list[CatalogItem]
    sessions_updated = Signal(list)  # list[SessionInfo]
    session_output = Signal(str, bytes, int, bool)  # session_id, data, next_cursor, truncated
    launch_response = Signal(bool, str, dict)  # success, session_id, error or payload
    attach_response = Signal(bool, str, bytes, int, bool)  # success, session_id, data, cursor, truncated
    terminate_response = Signal(bool, str, int)  # success, session_id, exit_code
    resize_response = Signal(bool, str, int, int)  # success, session_id, cols, rows
    metrics_updated = Signal(dict)

    def __init__(self, pipe_name: str = r"\\.\pipe\aether-host"):
        super().__init__()
        self.pipe_name = pipe_name
        self._conn: Optional[PipeConnection] = None
        self._state = IpcClientState.DISCONNECTED
        self._lock = threading.RLock()
        self._request_id = 0
        self._request_id_lock = threading.Lock()
        self._pending_requests: dict[int, Callable] = {}
        self._running = False
        self._reader_thread: Optional[threading.Thread] = None
        self._reconnect_timer: Optional[QTimer] = None
        self._auto_reconnect = True
        self._host_version = "unknown"

    @property
    def state(self) -> IpcClientState:
        with self._lock:
            return self._state

    @property
    def is_ready(self) -> bool:
        return self.state == IpcClientState.READY

    def _set_state(self, new_state: IpcClientState) -> None:
        with self._lock:
            old_state = self._state
            self._state = new_state
        if old_state != new_state:
            print(f"[IpcClient] State: {old_state.name} -> {new_state.name}")

    def _next_request_id(self) -> int:
        with self._request_id_lock:
            self._request_id += 1
            return self._request_id

    def connect(self) -> bool:
        """Conecta ao Named Pipe do Host Agent."""
        if self.state in (IpcClientState.CONNECTING, IpcClientState.CONNECTED, IpcClientState.HANDSHAKING, IpcClientState.READY):
            return True

        self._set_state(IpcClientState.CONNECTING)

        try:
            self._conn = connect_named_pipe(self.pipe_name)
            self._set_state(IpcClientState.CONNECTED)

            # Iniciar thread de leitura
            self._running = True
            self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self._reader_thread.start()

            # Handshake
            self._set_state(IpcClientState.HANDSHAKING)
            self._send_hello()

            return True
        except Exception as e:
            self._set_state(IpcClientState.ERROR)
            self.error_occurred.emit(f"Falha ao conectar: {e}")
            self._schedule_reconnect()
            return False

    def _send_hello(self) -> None:
        """Envia HELLO handshake e aguarda HELLO_ACK."""
        def handle_hello_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                if header.msg_type == MessageType.HELLO_ACK:
                    self._host_version = payload.get("host_version", "unknown")
                    self._set_state(IpcClientState.READY)
                    self.connected.emit()
                elif header.msg_type == MessageType.HELLO_NACK:
                    error = payload.get("message", "Handshake rejeitado")
                    self._set_state(IpcClientState.ERROR)
                    self.error_occurred.emit(f"Handshake falhou: {error}")
                    self._handle_disconnect("Handshake falhou")
                else:
                    self._set_state(IpcClientState.ERROR)
                    self.error_occurred.emit(f"Resposta de handshake inesperada: {header.msg_type:#04x}")
                    self._handle_disconnect("Handshake inválido")

        request_id = self._next_request_id()
        self._pending_requests[request_id] = handle_hello_response
        frame = encode_frame(MessageType.HELLO, request_id, {"protocol_version": VERSION})
        self._send_raw(frame)

    def _reader_loop(self) -> None:
        """Loop de leitura de frames (roda em thread separada)."""
        while self._running and self._conn:
            try:
                result = self._conn.recv_frame()
                if result is None:
                    # EOF - conexão fechada
                    break
                header, payload = result
                self._handle_frame(header, payload)
            except Exception as e:
                if self._running:
                    self.error_occurred.emit(f"Erro de leitura: {e}")
                break

        # Conexão perdida
        if self._running:
            self._handle_disconnect("Conexão perdida")

    def _send_raw(self, frame_bytes: bytes) -> None:
        """Envia bytes brutos para o pipe (já codificados)."""
        if not self._conn:
            raise RuntimeError("Não conectado")
        # Usar o método send_raw do PipeConnection
        self._conn.send_raw(frame_bytes)

    def _handle_frame(self, header: FrameHeader, payload: dict | bytes) -> None:
        """Processa frame recebido."""
        msg_type = header.msg_type
        request_id = header.request_id

        # Respostas a requests pendentes
        if request_id in self._pending_requests:
            callback = self._pending_requests.pop(request_id)
            try:
                callback(header, payload)
            except Exception as e:
                print(f"[IpcClient] Callback error: {e}")
            return

        # Mensagens assíncronas/notificações
        if msg_type == MessageType.OUTPUT:
            self._handle_output(payload)
        elif msg_type == MessageType.ERROR:
            self._handle_error(payload)

    def _handle_output(self, payload: dict | bytes) -> None:
        """Processa output de sessão (streaming)."""
        if isinstance(payload, dict):
            session_id = payload.get("session_id", "")
            data_b64 = payload.get("data", "")
            next_cursor = payload.get("next_cursor", 0)
            truncated = payload.get("truncated", False)
            import base64
            data = base64.b64decode(data_b64) if data_b64 else b""
            self.session_output.emit(session_id, data, next_cursor, truncated)

    def _handle_error(self, payload: dict | bytes) -> None:
        """Processa erro assíncrono."""
        if isinstance(payload, dict):
            code = payload.get("code", "UNKNOWN")
            message = payload.get("message", "Erro desconhecido")
            self.error_occurred.emit(f"[{code}] {message}")

    def _handle_disconnect(self, reason: str) -> None:
        """Trata desconexão."""
        self._running = False
        self._set_state(IpcClientState.DISCONNECTED)
        self.disconnected.emit(reason)
        if self._auto_reconnect:
            self._schedule_reconnect()

    def _schedule_reconnect(self) -> None:
        """Agenda reconexão automática."""
        if self._reconnect_timer:
            self._reconnect_timer.stop()
        self._reconnect_timer = QTimer()
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self.connect)
        self._reconnect_timer.start(3000)  # 3 segundos

    def disconnect(self) -> None:
        """Desconecta manualmente."""
        self._auto_reconnect = False
        self._running = False
        if self._reconnect_timer:
            self._reconnect_timer.stop()
        if self._conn:
            self._conn.close()
            self._conn = None
        self._set_state(IpcClientState.DISCONNECTED)
        self.disconnected.emit("Desconectado pelo usuário")

    # =========================================================================
    # API Pública - Chamadas RPC
    # =========================================================================

    def _send_request(self, msg_type: int, payload: dict, callback: Callable) -> int:
        """Envia request e registra callback para resposta."""
        request_id = self._next_request_id()
        self._pending_requests[request_id] = callback
        frame = encode_frame(msg_type, request_id, payload)
        self._send_raw(frame)
        return request_id

    def health_check(self, callback: Callable[[HealthInfo], None]) -> None:
        """Solicita health check."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                health = HealthInfo(
                    state=payload.get("state", "UNKNOWN"),
                    host_version=payload.get("host_version", "unknown"),
                    uptime_seconds=payload.get("uptime_seconds", 0.0),
                    active_sessions=payload.get("active_sessions", 0),
                    max_sessions=payload.get("max_sessions", 0),
                    local_time=payload.get("local_time", ""),
                    components=payload.get("components", {}),
                )
                self._host_version = health.host_version
                self.health_updated.emit(health)
                callback(health)

        self._send_request(MessageType.HEALTH_CHECK, {}, handle_response)

    def list_catalog(self, callback: Callable[[list[CatalogItem]], None]) -> None:
        """Lista catálogo."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                items = []
                for item_data in payload.get("items", []):
                    items.append(CatalogItem(
                        item_id=item_data["item_id"],
                        item_type=item_data["item_type"],
                        display_name=item_data["display_name"],
                        requires_confirmation=item_data["requires_confirmation"],
                        persistence_policy=item_data["persistence_policy"],
                    ))
                self.catalog_updated.emit(items)
                callback(items)

        self._send_request(MessageType.LIST_CATALOG, {}, handle_response)

    def get_catalog_item(self, item_id: str, callback: Callable[[CatalogItem | None], None]) -> None:
        """Obtém item específico do catálogo."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                if payload.get("success"):
                    item_data = payload["item"]
                    item = CatalogItem(
                        item_id=item_data["item_id"],
                        item_type=item_data["item_type"],
                        display_name=item_data["display_name"],
                        requires_confirmation=item_data["requires_confirmation"],
                        persistence_policy=item_data["persistence_policy"],
                    )
                    callback(item)
                else:
                    callback(None)

        self._send_request(MessageType.GET_CATALOG_ITEM, {"item_id": item_id}, handle_response)

    def list_sessions(self, callback: Callable[[list[SessionInfo]], None]) -> None:
        """Lista sessões ativas."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                sessions = []
                for s in payload.get("sessions", []):
                    sessions.append(SessionInfo(
                        session_id=s["session_id"],
                        item_id=s["item_id"],
                        state=s["state"],
                        pid=s["pid"],
                        type=s["type"],
                        cols=s.get("cols", 80),
                        rows=s.get("rows", 24),
                        client_attached=s.get("client_attached", False),
                    ))
                self.sessions_updated.emit(sessions)
                callback(sessions)

        self._send_request(MessageType.LIST_SESSIONS, {}, handle_response)

    def launch_session(self, item_id: str, cols: int = 80, rows: int = 24,
                       buffer_bytes: int = 65536, session_id: str | None = None,
                       callback: Callable[[bool, str, dict], None] | None = None) -> None:
        """Lança nova sessão."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                success = payload.get("success", False)
                session_id = payload.get("session_id", "")
                if callback:
                    callback(success, session_id, payload)
                self.launch_response.emit(success, session_id, payload)
                if success:
                    # Atualizar lista de sessões
                    self.list_sessions(lambda _: None)

        payload = {"item_id": item_id, "cols": cols, "rows": rows, "buffer_bytes": buffer_bytes}
        if session_id:
            payload["session_id"] = session_id
        self._send_request(MessageType.LAUNCH, payload, handle_response)

    def attach_session(self, session_id: str, cursor: int = 0,
                       callback: Callable[[bool, bytes, int, bool], None] | None = None) -> None:
        """Anexa a sessão para receber output."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                success = payload.get("success", False)
                if success:
                    import base64
                    data_b64 = payload.get("data", "")
                    data = base64.b64decode(data_b64) if data_b64 else b""
                    next_cursor = payload.get("next_cursor", 0)
                    truncated = payload.get("truncated", False)
                    if callback:
                        callback(success, data, next_cursor, truncated)
                    self.attach_response.emit(success, session_id, data, next_cursor, truncated)
                else:
                    if callback:
                        callback(False, b"", 0, False)
                    self.attach_response.emit(False, session_id, b"", 0, False)

        self._send_request(MessageType.ATTACH, {"session_id": session_id, "cursor": cursor}, handle_response)

    def detach_session(self, session_id: str, callback: Callable[[bool], None] | None = None) -> None:
        """Desanexa de sessão."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                success = payload.get("success", False)
                if callback:
                    callback(success)

        self._send_request(MessageType.DETACH, {"session_id": session_id}, handle_response)

    def resize_session(self, session_id: str, cols: int, rows: int,
                       callback: Callable[[bool, int, int], None] | None = None) -> None:
        """Redimensiona sessão terminal."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                success = payload.get("success", False)
                if callback:
                    callback(success, cols, rows)
                self.resize_response.emit(success, session_id, cols, rows)

        self._send_request(MessageType.RESIZE, {"session_id": session_id, "cols": cols, "rows": rows}, handle_response)

    def terminate_session(self, session_id: str, force: bool = False,
                          callback: Callable[[bool, int], None] | None = None) -> None:
        """Encerra sessão."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                success = payload.get("success", False)
                exit_code = payload.get("exit_code")
                if callback:
                    callback(success, exit_code if exit_code is not None else -1)
                self.terminate_response.emit(success, session_id, exit_code if exit_code is not None else -1)
                if success:
                    self.list_sessions(lambda _: None)

        self._send_request(MessageType.TERMINATE, {"session_id": session_id, "force": force}, handle_response)

    def send_input(self, session_id: str, data: bytes,
                   callback: Callable[[bool, int], None] | None = None) -> None:
        """Envia input para sessão."""
        import base64
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                code = payload.get("code", "ERROR")
                written = payload.get("written", 0)
                success = code == "OK"
                if callback:
                    callback(success, written)

        self._send_request(MessageType.INPUT, {
            "session_id": session_id,
            "data": base64.b64encode(data).decode("ascii")
        }, handle_response)

    def get_metrics(self, callback: Callable[[dict], None]) -> None:
        """Solicita métricas."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if isinstance(payload, dict):
                self.metrics_updated.emit(payload)
                callback(payload)

        self._send_request(MessageType.METRICS, {}, handle_response)

    def ping(self, callback: Callable[[bool], None] | None = None) -> None:
        """PING para manter conexão viva."""
        def handle_response(header: FrameHeader, payload: dict | bytes):
            if callback:
                callback(header.msg_type == MessageType.PONG)

        self._send_request(MessageType.PING, {}, handle_response)


# =============================================================================
# Compatibilidade - Funções standalone para uso fora do Qt
# =============================================================================

def create_ipc_client(pipe_name: str = r"\\.\pipe\aether-host") -> IpcClient:
    """Factory para criar cliente IPC."""
    return IpcClient(pipe_name)