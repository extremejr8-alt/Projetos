"""
IPC Server do Aether Host — Fase 3.6
Named Pipe local com ACL/SID, protocolo binário, handshake Core, integração ConPTY.
Apenas Python 3.15 stdlib + ctypes.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import struct
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Any, Callable, Optional

from aether_host.models import CatalogItem, ItemType, SessionState, SessionInfo
from aether_host.conpty_manager import (
    ConPtyManager,
    get_conpty_manager,
    ConPtySession,
    SessionNotFoundError,
    SessionClosedError,
)
from aether_host.process_manager import (
    ProcessManager,
    get_process_manager,
    ProcessNotFoundError,
)
from aether_host.win32 import (
    # Constants
    INVALID_HANDLE_VALUE,
    PIPE_ACCESS_DUPLEX,
    FILE_FLAG_OVERLAPPED,
    FILE_FLAG_FIRST_PIPE_INSTANCE,
    PIPE_TYPE_BYTE,
    PIPE_READMODE_BYTE,
    PIPE_WAIT,
    PIPE_REJECT_REMOTE_CLIENTS,
    PIPE_UNLIMITED_INSTANCES,
    GENERIC_READ,
    GENERIC_WRITE,
    OPEN_EXISTING,
    ERROR_IO_PENDING,
    ERROR_PIPE_CONNECTED,
    ERROR_OPERATION_ABORTED,
    ERROR_PIPE_BUSY,
    WAIT_OBJECT_0,
    INFINITE,
    TOKEN_QUERY,
    TokenUser,
    SDDL_REVISION_1,
    SE_KERNEL_OBJECT,
    DACL_SECURITY_INFORMATION,
    OWNER_SECURITY_INFORMATION,
    # Structures
    SECURITY_ATTRIBUTES,
    OVERLAPPED,
    OVERLAPPED_OFFSET,
    OVERLAPPED_UNION,
    SID_AND_ATTRIBUTES,
    TOKEN_USER,
    # Functions
    kernel32,
    advapi32,
)


# =============================================================================
# PROTOCOLO BINÁRIO
# =============================================================================

MAX_FRAME_BYTES = 1024 * 1024  # 1 MiB
MAGIC = b"AETH"
VERSION = 1


class MessageType(IntEnum):
    """Tipos de mensagem do protocolo."""
    # Handshake
    HELLO = 0x01
    HELLO_ACK = 0x02
    HELLO_NACK = 0x03

    # Session management
    LAUNCH = 0x10
    LAUNCH_RESP = 0x11
    ATTACH = 0x12
    ATTACH_RESP = 0x13
    DETACH = 0x14
    RESIZE = 0x15
    RESIZE_RESP = 0x16
    TERMINATE = 0x17
    TERMINATE_RESP = 0x18

    # I/O
    INPUT = 0x20
    OUTPUT = 0x21

    # Catalog
    LIST_CATALOG = 0x30
    LIST_CATALOG_RESP = 0x31
    GET_CATALOG_ITEM = 0x32
    GET_CATALOG_ITEM_RESP = 0x33

    # Health/Metrics
    HEALTH_CHECK = 0x40
    HEALTH_CHECK_RESP = 0x41
    METRICS = 0x42
    METRICS_RESP = 0x43

    # Session listing
    LIST_SESSIONS = 0x50
    LIST_SESSIONS_RESP = 0x51
    GET_SESSION = 0x52
    GET_SESSION_RESP = 0x53

    # Error/Control
    ERROR = 0xFF
    PING = 0xFE
    PONG = 0xFD


@dataclass
class FrameHeader:
    """Cabeçalho do frame binário."""
    magic: bytes = MAGIC
    version: int = VERSION
    msg_type: int = 0
    request_id: int = 0
    payload_len: int = 0
    flags: int = 0

    HEADER_FORMAT = "<4sBBIIH"  # magic(4), version(1), msg_type(1), request_id(4), payload_len(4), flags(2)
    HEADER_SIZE = struct.calcsize(HEADER_FORMAT)

    def pack(self) -> bytes:
        return struct.pack(
            self.HEADER_FORMAT,
            self.magic,
            self.version,
            self.msg_type,
            self.request_id,
            self.payload_len,
            self.flags,
        )

    @classmethod
    def unpack(cls, data: bytes) -> "FrameHeader":
        magic, version, msg_type, request_id, payload_len, flags = struct.unpack(
            cls.HEADER_FORMAT, data[:cls.HEADER_SIZE]
        )
        return cls(magic=magic, version=version, msg_type=msg_type,
                   request_id=request_id, payload_len=payload_len, flags=flags)


class ProtocolError(Exception):
    """Erro de protocolo."""
    pass


def encode_frame(msg_type: int, request_id: int, payload: dict | bytes, flags: int = 0) -> bytes:
    """Codifica frame completo."""
    if isinstance(payload, dict):
        payload_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    else:
        payload_bytes = payload

    if len(payload_bytes) > MAX_FRAME_BYTES:
        raise ProtocolError(f"Payload excede MAX_FRAME_BYTES: {len(payload_bytes)}")

    header = FrameHeader(
        msg_type=msg_type,
        request_id=request_id,
        payload_len=len(payload_bytes),
        flags=flags,
    )
    return header.pack() + payload_bytes


def decode_frame(data: bytes) -> tuple[FrameHeader, dict | bytes]:
    """Decodifica frame completo."""
    if len(data) < FrameHeader.HEADER_SIZE:
        raise ProtocolError("Frame incompleto: header")

    header = FrameHeader.unpack(data)

    if header.magic != MAGIC:
        raise ProtocolError(f"Magic inválido: {header.magic!r}")
    if header.version != VERSION:
        raise ProtocolError(f"Versão não suportada: {header.version}")
    if header.payload_len > MAX_FRAME_BYTES:
        raise ProtocolError(f"Payload length excede limite: {header.payload_len}")

    expected_len = FrameHeader.HEADER_SIZE + header.payload_len
    if len(data) < expected_len:
        raise ProtocolError("Frame incompleto: payload")

    payload_bytes = data[FrameHeader.HEADER_SIZE:expected_len]

    # Tentar decodificar JSON
    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        payload = payload_bytes

    return header, payload


# =============================================================================
# SECURITY DESCRIPTOR (owner-only DACL)
# =============================================================================

def get_current_user_sid_str() -> str:
    """Obtém SID do usuário atual como string."""
    h_token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(h_token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        needed = wintypes.DWORD(0)
        advapi32.GetTokenInformation(h_token, TokenUser, None, 0, ctypes.byref(needed))
        buf = (ctypes.c_byte * needed.value)()
        if not advapi32.GetTokenInformation(h_token, TokenUser, buf, needed.value, ctypes.byref(needed)):
            raise ctypes.WinError(ctypes.get_last_error())
        tu = ctypes.cast(buf, ctypes.POINTER(TOKEN_USER)).contents
        sid_ptr = wintypes.LPWSTR()
        if not advapi32.ConvertSidToStringSidW(tu.User.Sid, ctypes.byref(sid_ptr)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.wstring_at(sid_ptr)
        finally:
            kernel32.LocalFree(sid_ptr)
    finally:
        kernel32.CloseHandle(h_token)


def build_owner_only_security_descriptor(user_sid_str: str) -> tuple[ctypes.c_void_p, str]:
    """Cria SDDL com DACL protegida (D:P) apenas para o SID do usuário."""
    sddl = f"O:{user_sid_str}D:P(A;;GA;;;{user_sid_str})"
    sd = ctypes.c_void_p()
    if not advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        sddl, SDDL_REVISION_1, ctypes.byref(sd), None
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return sd, sddl


# =============================================================================
# PIPE CONNECTION (Full-duplex overlapped I/O)
# =============================================================================

class PipeConnection:
    """Conexão Named Pipe thread-safe full-duplex com frames binários."""

    def __init__(self, handle: wintypes.HANDLE) -> None:
        self._handle: wintypes.HANDLE | None = handle
        self._read_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._ops_cond = threading.Condition(self._state_lock)
        self._active_ops = 0
        self._buf = bytearray()
        self._close_event: wintypes.HANDLE | None = kernel32.CreateEventW(None, True, False, None)
        self._read_event: wintypes.HANDLE | None = kernel32.CreateEventW(None, True, False, None)
        self._write_event: wintypes.HANDLE | None = kernel32.CreateEventW(None, True, False, None)
        self._closed = False

    def _enter_io(self) -> tuple[wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE] | None:
        with self._state_lock:
            if (
                self._closed
                or not self._handle
                or not self._read_event
                or not self._write_event
                or not self._close_event
            ):
                return None
            self._active_ops += 1
            return self._handle, self._read_event, self._write_event, self._close_event

    def _exit_io(self) -> None:
        with self._state_lock:
            self._active_ops -= 1
            if self._active_ops == 0:
                self._ops_cond.notify_all()

    @staticmethod
    def _cancel_and_drain(h: wintypes.HANDLE, ov: OVERLAPPED) -> None:
        kernel32.CancelIoEx(h, ctypes.byref(ov))
        dummy = wintypes.DWORD(0)
        kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(dummy), True)

    def send_frame(self, msg_type: int, request_id: int, payload: dict | bytes, flags: int = 0) -> None:
        """Envia frame codificado."""
        frame_bytes = encode_frame(msg_type, request_id, payload, flags)
        self.send_raw(frame_bytes)

    def send_raw(self, frame_bytes: bytes) -> None:
        """Envia bytes brutos para o pipe (já codificados)."""
        with self._write_lock:
            handles = self._enter_io()
            if handles is None:
                raise EOFError("pipe closed")
            h, _read_ev, write_ev, close_ev = handles
            try:
                written_total = 0
                while written_total < len(frame_bytes):
                    chunk = frame_bytes[written_total : written_total + 4096]
                    kernel32.ResetEvent(write_ev)
                    ov = OVERLAPPED()
                    ov.hEvent = write_ev
                    written = wintypes.DWORD(0)
                    ok = kernel32.WriteFile(h, chunk, len(chunk), ctypes.byref(written), ctypes.byref(ov))
                    if not ok:
                        err = kernel32.GetLastError()
                        if err != ERROR_IO_PENDING:
                            raise EOFError(f"WriteFile failed err={err}")
                        wait_handles = (wintypes.HANDLE * 2)(write_ev, close_ev)
                        wait_res = kernel32.WaitForMultipleObjects(2, wait_handles, False, INFINITE)
                        if wait_res != WAIT_OBJECT_0:
                            self._cancel_and_drain(h, ov)
                            raise EOFError("pipe closed during write")
                        if not kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(written), False):
                            raise EOFError(f"GetOverlappedResult write failed err={kernel32.GetLastError()}")
                    written_total += written.value
            finally:
                self._exit_io()

    def _read_into_buffer(self) -> bool:
        """Lê dados do pipe para buffer interno. Retorna True se leu dados, False em EOF/close."""
        raw_buf = ctypes.create_string_buffer(4096)
        bytes_read = wintypes.DWORD(0)
        with self._read_lock:
            handles = self._enter_io()
            if handles is None:
                return False
            h, read_ev, _write_ev, close_ev = handles
            try:
                kernel32.ResetEvent(read_ev)
                ov = OVERLAPPED()
                ov.hEvent = read_ev
                ok = kernel32.ReadFile(h, raw_buf, 4096, ctypes.byref(bytes_read), ctypes.byref(ov))
                if not ok:
                    err = kernel32.GetLastError()
                    if err != ERROR_IO_PENDING:
                        return False
                    wait_handles = (wintypes.HANDLE * 2)(read_ev, close_ev)
                    wait_res = kernel32.WaitForMultipleObjects(2, wait_handles, False, INFINITE)
                    if wait_res != WAIT_OBJECT_0:
                        self._cancel_and_drain(h, ov)
                        return False
                    if not kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(bytes_read), False):
                        return False
                if bytes_read.value == 0:
                    return False
                self._buf.extend(raw_buf.raw[: bytes_read.value])
                return True
            finally:
                self._exit_io()

    def recv_frame(self) -> tuple[FrameHeader, dict | bytes] | None:
        """Recebe frame completo do buffer. Retorna None em EOF limpo."""
        while True:
            # Tentar extrair frame do buffer
            if len(self._buf) >= FrameHeader.HEADER_SIZE:
                header = FrameHeader.unpack(self._buf[:FrameHeader.HEADER_SIZE])
                expected_len = FrameHeader.HEADER_SIZE + header.payload_len
                if len(self._buf) >= expected_len:
                    frame_data = bytes(self._buf[:expected_len])
                    del self._buf[:expected_len]
                    try:
                        _, payload = decode_frame(frame_data)
                        return header, payload
                    except ProtocolError as e:
                        # Frame inválido - descartar e continuar
                        continue

            # Buffer não tem frame completo, ler mais
            if not self._read_into_buffer():
                return None

    def close(self) -> None:
        with self._state_lock:
            if self._closed:
                return
            self._closed = True
            h = self._handle
            close_ev = self._close_event
            if close_ev:
                kernel32.SetEvent(close_ev)
            if h:
                kernel32.CancelIoEx(h, None)
            while self._active_ops > 0:
                self._ops_cond.wait(timeout=1.0)
                if h and self._active_ops > 0:
                    kernel32.CancelIoEx(h, None)
            self._handle = None
            read_ev = self._read_event
            self._read_event = None
            write_ev = self._write_event
            self._write_event = None
            self._close_event = None

        if h:
            kernel32.CloseHandle(h)
        if read_ev:
            kernel32.CloseHandle(read_ev)
        if write_ev:
            kernel32.CloseHandle(write_ev)
        if close_ev:
            kernel32.CloseHandle(close_ev)


# =============================================================================
# SECURE NAMED PIPE SERVER
# =============================================================================

class SecureNamedPipeServer:
    """Named Pipe server local protegido por DACL owner-only + PIPE_REJECT_REMOTE_CLIENTS."""

    def __init__(
        self,
        pipe_name: str,
        handler: Callable[[PipeConnection], None],
    ) -> None:
        if not pipe_name.startswith("\\\\.\\pipe\\"):
            raise ValueError("pipe_name must start with \\\\.\\pipe\\")
        self.pipe_name = pipe_name
        self._handler = handler
        self.owner_sid = get_current_user_sid_str()
        self._stop_event_py = threading.Event()
        self._stop_win_event: wintypes.HANDLE | None = kernel32.CreateEventW(None, True, False, None)
        self._accept_thread: threading.Thread | None = None
        self._first_instance = True
        self._active_conns: set[PipeConnection] = set()
        self._client_threads: set[threading.Thread] = set()
        self._conns_lock = threading.Lock()
        self._ready_event = threading.Event()
        self._startup_error: BaseException | None = None

    def _create_instance(self) -> wintypes.HANDLE:
        sd_ptr, _ = build_owner_only_security_descriptor(self.owner_sid)
        try:
            sa = SECURITY_ATTRIBUTES()
            sa.nLength = ctypes.sizeof(SECURITY_ATTRIBUTES)
            sa.lpSecurityDescriptor = sd_ptr
            sa.bInheritHandle = False
            open_mode = PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED
            if self._first_instance:
                open_mode |= FILE_FLAG_FIRST_PIPE_INSTANCE
                self._first_instance = False
            pipe_mode = PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS
            h = kernel32.CreateNamedPipeW(
                self.pipe_name,
                open_mode,
                pipe_mode,
                PIPE_UNLIMITED_INSTANCES,
                65536,
                65536,
                0,
                ctypes.byref(sa),
            )
            if h == INVALID_HANDLE_VALUE or not h:
                raise ctypes.WinError(ctypes.get_last_error())
            return h
        finally:
            kernel32.LocalFree(sd_ptr)

    def start(self, timeout: float = 3.0) -> None:
        self._accept_thread = threading.Thread(
            target=self._accept_loop,
            name="aether-ipc-accept",
            daemon=True,
        )
        self._accept_thread.start()
        if not self._ready_event.wait(timeout=timeout):
            raise TimeoutError("Named Pipe server failed to initialize in time")
        if self._startup_error is not None:
            self.stop()
            raise self._startup_error

    def _accept_loop(self) -> None:
        try:
            pending_handle: wintypes.HANDLE | None = self._create_instance()
        except BaseException as exc:
            self._startup_error = exc
            self._ready_event.set()
            return
        self._ready_event.set()

        connect_event = kernel32.CreateEventW(None, True, False, None)
        try:
            while not self._stop_event_py.is_set():
                h = pending_handle if pending_handle is not None else self._create_instance()
                pending_handle = None

                kernel32.ResetEvent(connect_event)
                ov = OVERLAPPED()
                ov.hEvent = connect_event
                ok = kernel32.ConnectNamedPipe(h, ctypes.byref(ov))
                err = kernel32.GetLastError()

                if not ok:
                    if err == ERROR_IO_PENDING:
                        stop_ev = self._stop_win_event
                        if not stop_ev:
                            kernel32.CloseHandle(h)
                            break
                        handles = (wintypes.HANDLE * 2)(connect_event, stop_ev)
                        wait_res = kernel32.WaitForMultipleObjects(2, handles, False, INFINITE)
                        if wait_res != WAIT_OBJECT_0:
                            PipeConnection._cancel_and_drain(h, ov)
                            kernel32.CloseHandle(h)
                            break
                        dummy = wintypes.DWORD(0)
                        if not kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(dummy), False):
                            kernel32.CloseHandle(h)
                            continue
                    elif err == ERROR_PIPE_CONNECTED:
                        # Client connected synchronously - this is SUCCESS, proceed below
                        pass
                    else:
                        kernel32.CloseHandle(h)
                        if err == ERROR_OPERATION_ABORTED:
                            break
                        continue

                if self._stop_event_py.is_set():
                    kernel32.CloseHandle(h)
                    break

                # Pre-create next listening instance
                if not self._stop_event_py.is_set():
                    try:
                        pending_handle = self._create_instance()
                    except BaseException:
                        pending_handle = None

                conn = PipeConnection(h)
                t = threading.Thread(
                    target=self._run_conn,
                    args=(conn,),
                    name="aether-ipc-client",
                    daemon=True,
                )
                with self._conns_lock:
                    self._active_conns.add(conn)
                    self._client_threads.add(t)
                t.start()
        finally:
            if pending_handle is not None:
                kernel32.CloseHandle(pending_handle)
            kernel32.CloseHandle(connect_event)

    def _run_conn(self, conn: PipeConnection) -> None:
        cur = threading.current_thread()
        try:
            self._handler(conn)
        finally:
            with self._conns_lock:
                self._active_conns.discard(conn)
                self._client_threads.discard(cur)
            conn.close()

    def stop(self) -> None:
        self._stop_event_py.set()
        if self._stop_win_event:
            kernel32.SetEvent(self._stop_win_event)
        with self._conns_lock:
            conns = list(self._active_conns)
            threads = list(self._client_threads)
        for c in conns:
            c.close()
        if self._accept_thread and self._accept_thread.is_alive():
            self._accept_thread.join(timeout=2.0)
        for t in threads:
            if t.is_alive():
                t.join(timeout=2.0)
        if self._stop_win_event:
            kernel32.CloseHandle(self._stop_win_event)
            self._stop_win_event = None


def connect_named_pipe(pipe_name: str, busy_timeout_ms: int = 2000) -> PipeConnection:
    """Conecta a um Named Pipe existente."""
    for _ in range(10):
        h = kernel32.CreateFileW(
            pipe_name,
            GENERIC_READ | GENERIC_WRITE,
            0,
            None,
            OPEN_EXISTING,
            FILE_FLAG_OVERLAPPED,
            None,
        )
        if h != INVALID_HANDLE_VALUE and h != 0:
            return PipeConnection(h)
        err = kernel32.GetLastError()
        if err != ERROR_PIPE_BUSY:
            raise ctypes.WinError(err)
        if not kernel32.WaitNamedPipeW(pipe_name, busy_timeout_ms):
            wait_err = kernel32.GetLastError()
            if wait_err != ERROR_PIPE_BUSY:
                raise ctypes.WinError(wait_err)
    raise ctypes.WinError(ERROR_PIPE_BUSY)


# =============================================================================
# IPC SERVER - High-level handler
# =============================================================================

class IpcError(Exception):
    """Erro base do IPC Server."""
    pass


class IpcHandler:
    """Manipulador de mensagens do protocolo IPC."""

    def __init__(self, config) -> None:
        self.config = config
        self._conpty_manager = get_conpty_manager(max_sessions=config.max_sessions)
        self._process_manager = get_process_manager(max_processes=config.max_sessions)
        self._catalog_manager = config.catalog
        self._lock = threading.RLock()
        self._pending_requests: dict[int, threading.Event] = {}
        self._request_results: dict[int, tuple[FrameHeader, dict | bytes]] = {}
        self._request_id_counter = 0
        self._request_id_lock = threading.Lock()

    def _next_request_id(self) -> int:
        with self._request_id_lock:
            self._request_id_counter += 1
            return self._request_id_counter

    def handle_connection(self, conn: PipeConnection) -> None:
        """Processa conexão de cliente."""
        try:
            while True:
                result = conn.recv_frame()
                if result is None:
                    break  # EOF
                header, payload = result
                self._dispatch(conn, header, payload)
        except Exception:
            pass  # Conexão fechada ou erro

    def _dispatch(self, conn: PipeConnection, header: FrameHeader, payload: dict | bytes) -> None:
        """Despacha mensagem para handler apropriado."""
        msg_type = header.msg_type
        request_id = header.request_id

        try:
            if msg_type == MessageType.HELLO:
                self._handle_hello(conn, request_id, payload)
            elif msg_type == MessageType.LAUNCH:
                self._handle_launch(conn, request_id, payload)
            elif msg_type == MessageType.ATTACH:
                self._handle_attach(conn, request_id, payload)
            elif msg_type == MessageType.DETACH:
                self._handle_detach(conn, request_id, payload)
            elif msg_type == MessageType.RESIZE:
                self._handle_resize(conn, request_id, payload)
            elif msg_type == MessageType.TERMINATE:
                self._handle_terminate(conn, request_id, payload)
            elif msg_type == MessageType.INPUT:
                self._handle_input(conn, request_id, payload)
            elif msg_type == MessageType.LIST_CATALOG:
                self._handle_list_catalog(conn, request_id, payload)
            elif msg_type == MessageType.GET_CATALOG_ITEM:
                self._handle_get_catalog_item(conn, request_id, payload)
            elif msg_type == MessageType.HEALTH_CHECK:
                self._handle_health_check(conn, request_id, payload)
            elif msg_type == MessageType.METRICS:
                self._handle_metrics(conn, request_id, payload)
            elif msg_type == MessageType.LIST_SESSIONS:
                self._handle_list_sessions(conn, request_id, payload)
            elif msg_type == MessageType.GET_SESSION:
                self._handle_get_session(conn, request_id, payload)
            elif msg_type == MessageType.PING:
                conn.send_frame(MessageType.PONG, request_id, {})
            else:
                conn.send_frame(MessageType.ERROR, request_id, {
                    "code": "UNKNOWN_MESSAGE_TYPE",
                    "message": f"Tipo de mensagem desconhecido: {msg_type:#04x}",
                })
        except Exception as e:
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "INTERNAL_ERROR",
                "message": str(e),
            })

    def _handle_hello(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Handshake inicial."""
        client_version = payload.get("protocol_version", 0)
        if client_version != VERSION:
            conn.send_frame(MessageType.HELLO_NACK, request_id, {
                "code": "VERSION_MISMATCH",
                "message": f"Versão de protocolo não suportada: {client_version}, esperado {VERSION}",
            })
            return

        conn.send_frame(MessageType.HELLO_ACK, request_id, {
            "protocol_version": VERSION,
            "host_version": "0.1.0-fase3.6",
            "capabilities": ["conpty", "catalog", "sessions", "metrics"],
        })

    def _handle_launch(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Lança nova sessão (processo ou terminal)."""
        item_id = payload.get("item_id")
        if not isinstance(item_id, str):
            conn.send_frame(MessageType.LAUNCH_RESP, request_id, {
                "success": False,
                "error": "item_id obrigatório e deve ser string",
            })
            return

        session_id = payload.get("session_id")
        cols = payload.get("cols", 80)
        rows = payload.get("rows", 24)
        buffer_bytes = payload.get("buffer_bytes", self.config.session_buffer_bytes)

        # Buscar item no catálogo (interno - precisa de executable, allowed_args, working_dir)
        catalog_item = self._catalog_manager._get_item_internal(item_id)
        if not catalog_item:
            conn.send_frame(MessageType.LAUNCH_RESP, request_id, {
                "success": False,
                "error": f"Item não encontrado no catálogo: {item_id}",
            })
            return

        try:
            if catalog_item.item_type == ItemType.TERMINAL:
                # Lançar via ConPTY Manager
                session = self._conpty_manager.launch_session(
                    catalog_item,
                    session_id=session_id,
                    cols=cols,
                    rows=rows,
                    buffer_bytes=buffer_bytes,
                )
                resp_payload = {
                    "success": True,
                    "session_id": session.session_id,
                    "item_id": item_id,
                    "pid": session.pid,
                    "cols": cols,
                    "rows": rows,
                    "type": "terminal",
                }
            else:
                # Lançar via Process Manager
                result = self._process_manager.launch(
                    catalog_item,
                    session_id=session_id,
                    cols=cols,
                    rows=rows,
                    buffer_bytes=buffer_bytes,
                )
                resp_payload = {
                    "success": True,
                    "session_id": result.session_info.session_id,
                    "item_id": item_id,
                    "pid": result.session_info.pid,
                    "cols": cols,
                    "rows": rows,
                    "type": catalog_item.item_type.value,
                }

            conn.send_frame(MessageType.LAUNCH_RESP, request_id, resp_payload)

        except Exception as e:
            conn.send_frame(MessageType.LAUNCH_RESP, request_id, {
                "success": False,
                "error": str(e),
            })

    def _handle_attach(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Anexa a sessão existente para receber output."""
        session_id = payload.get("session_id")
        cursor = payload.get("cursor", 0)

        if not isinstance(session_id, str):
            conn.send_frame(MessageType.ATTACH_RESP, request_id, {
                "success": False,
                "error": "session_id obrigatório",
            })
            return

        try:
            # Tentar ConPTY primeiro
            try:
                session = self._conpty_manager.get_session(session_id)
                session.client_attached = True
                session.client_cursor = cursor
                data, next_seq, truncated = session.read_output(cursor)
                import base64
                conn.send_frame(MessageType.ATTACH_RESP, request_id, {
                    "success": True,
                    "session_id": session_id,
                    "data": base64.b64encode(data).decode("ascii"),
                    "next_cursor": next_seq,
                    "truncated": truncated,
                    "type": "terminal",
                })
                return
            except SessionNotFoundError:
                pass

            # Tentar Process Manager
            try:
                info = self._process_manager.get_session_info(session_id)
                conn.send_frame(MessageType.ATTACH_RESP, request_id, {
                    "success": True,
                    "session_id": session_id,
                    "data": b"",
                    "next_cursor": 0,
                    "truncated": False,
                    "type": info.state.value if hasattr(info.state, 'value') else str(info.state),
                })
                return
            except ProcessNotFoundError:
                pass

            conn.send_frame(MessageType.ATTACH_RESP, request_id, {
                "success": False,
                "error": f"Sessão não encontrada: {session_id}",
            })

        except Exception as e:
            conn.send_frame(MessageType.ATTACH_RESP, request_id, {
                "success": False,
                "error": str(e),
            })

    def _handle_detach(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Desanexa de sessão."""
        session_id = payload.get("session_id")

        if not isinstance(session_id, str):
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "INVALID_PARAMETER",
                "message": "session_id obrigatório",
            })
            return

        try:
            session = self._conpty_manager.get_session(session_id)
            session.client_attached = False
            conn.send_frame(MessageType.ATTACH_RESP, request_id, {
                "success": True,
                "session_id": session_id,
            })
        except SessionNotFoundError:
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "SESSION_NOT_FOUND",
                "message": f"Sessão não encontrada: {session_id}",
            })
        except Exception as e:
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "INTERNAL_ERROR",
                "message": str(e),
            })

    def _handle_resize(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Redimensiona sessão terminal."""
        session_id = payload.get("session_id")
        cols = payload.get("cols")
        rows = payload.get("rows")

        if not all(isinstance(v, int) for v in [cols, rows]):
            conn.send_frame(MessageType.RESIZE_RESP, request_id, {
                "success": False,
                "error": "cols e rows devem ser inteiros",
            })
            return

        try:
            session = self._conpty_manager.get_session(session_id)
            session.resize(cols, rows)
            conn.send_frame(MessageType.RESIZE_RESP, request_id, {
                "success": True,
                "session_id": session_id,
                "cols": cols,
                "rows": rows,
            })
        except SessionNotFoundError:
            conn.send_frame(MessageType.RESIZE_RESP, request_id, {
                "success": False,
                "error": f"Sessão não encontrada: {session_id}",
            })
        except Exception as e:
            conn.send_frame(MessageType.RESIZE_RESP, request_id, {
                "success": False,
                "error": str(e),
            })

    def _handle_terminate(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Termina sessão."""
        session_id = payload.get("session_id")
        force = payload.get("force", False)

        if not isinstance(session_id, str):
            conn.send_frame(MessageType.TERMINATE_RESP, request_id, {
                "success": False,
                "error": "session_id obrigatório",
            })
            return

        exit_code = None
        terminated = False

        # Tentar ConPTY
        try:
            session = self._conpty_manager.get_session(session_id)
            exit_code = session.close(force_kill=force)
            self._conpty_manager.remove_session(session_id)
            terminated = True
        except SessionNotFoundError:
            pass

        # Tentar Process Manager
        if not terminated:
            try:
                if force:
                    terminated = self._process_manager.force_terminate(session_id)
                else:
                    terminated = self._process_manager.terminate(session_id)
                if terminated:
                    info = self._process_manager.get_session_info(session_id)
                    exit_code = info.exit_code
                    self._process_manager.cleanup_session(session_id)
            except ProcessNotFoundError:
                pass

        if terminated:
            conn.send_frame(MessageType.TERMINATE_RESP, request_id, {
                "success": True,
                "session_id": session_id,
                "exit_code": exit_code,
            })
        else:
            conn.send_frame(MessageType.TERMINATE_RESP, request_id, {
                "success": False,
                "error": f"Sessão não encontrada: {session_id}",
            })

    def _handle_input(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Envia input para sessão terminal."""
        session_id = payload.get("session_id")
        data_b64 = payload.get("data")

        if not isinstance(session_id, str) or not isinstance(data_b64, str):
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "INVALID_PARAMETER",
                "message": "session_id e data (base64) obrigatórios",
            })
            return

        import base64
        try:
            data = base64.b64decode(data_b64)
        except Exception:
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "INVALID_BASE64",
                "message": "data deve ser base64 válido",
            })
            return

        try:
            session = self._conpty_manager.get_session(session_id)
            written = session.write_input(data)
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "OK",
                "written": written,
            })
        except SessionNotFoundError:
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "SESSION_NOT_FOUND",
                "message": f"Sessão não encontrada: {session_id}",
            })
        except SessionClosedError:
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "SESSION_CLOSED",
                "message": "Sessão fechada",
            })
        except Exception as e:
            conn.send_frame(MessageType.ERROR, request_id, {
                "code": "INTERNAL_ERROR",
                "message": str(e),
            })

    def _handle_list_catalog(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Lista catálogo público."""
        items = []
        for item in self._catalog_manager.list_items():
            items.append({
                "item_id": item.item_id,
                "item_type": item.item_type.value,
                "display_name": item.display_name,
                "requires_confirmation": item.requires_confirmation,
                "persistence_policy": item.persistence_policy,
            })

        conn.send_frame(MessageType.LIST_CATALOG_RESP, request_id, {
            "items": items,
        })

    def _handle_get_catalog_item(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Obtém item do catálogo."""
        item_id = payload.get("item_id")

        if not isinstance(item_id, str):
            conn.send_frame(MessageType.GET_CATALOG_ITEM_RESP, request_id, {
                "success": False,
                "error": "item_id obrigatório",
            })
            return

        item = self._catalog_manager.get_item(item_id)
        if not item:
            conn.send_frame(MessageType.GET_CATALOG_ITEM_RESP, request_id, {
                "success": False,
                "error": f"Item não encontrado: {item_id}",
            })
            return

        conn.send_frame(MessageType.GET_CATALOG_ITEM_RESP, request_id, {
            "success": True,
            "item": {
                "item_id": item.item_id,
                "item_type": item.item_type.value,
                "display_name": item.display_name,
                "requires_confirmation": item.requires_confirmation,
                "persistence_policy": item.persistence_policy,
            },
        })

    def _handle_health_check(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Health check."""
        # Simplificado - em produção integraria com readiness
        conn.send_frame(MessageType.HEALTH_CHECK_RESP, request_id, {
            "state": "READY",
            "host_version": "0.1.0-fase3.6",
            "uptime_seconds": time.monotonic(),
        })

    def _handle_metrics(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Métricas snapshot."""
        # Simplificado
        conn.send_frame(MessageType.METRICS_RESP, request_id, {
            "cpu_percent": 0.0,
            "memory_mb": 0.0,
            "disk_free_gb": 0.0,
            "active_sessions": self._conpty_manager.active_count + self._process_manager.active_count,
            "launches_total": 0,
            "launches_failed": 0,
        })

    def _handle_list_sessions(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Lista todas as sessões."""
        sessions = []

        for session in self._conpty_manager.list_sessions():
            sessions.append({
                "session_id": session.session_id,
                "item_id": session.item_id,
                "state": session.state,
                "pid": session.pid,
                "type": "terminal",
                "cols": session.cols,
                "rows": session.rows,
            })

        for info in self._process_manager.list_sessions():
            sessions.append({
                "session_id": info.session_id,
                "item_id": info.item_id,
                "state": info.state.value if hasattr(info.state, 'value') else str(info.state),
                "pid": info.pid,
                "type": "process",
                "cols": info.cols,
                "rows": info.rows,
            })

        conn.send_frame(MessageType.LIST_SESSIONS_RESP, request_id, {
            "sessions": sessions,
        })

    def _handle_get_session(self, conn: PipeConnection, request_id: int, payload: dict) -> None:
        """Obtém detalhes de sessão."""
        session_id = payload.get("session_id")

        if not isinstance(session_id, str):
            conn.send_frame(MessageType.GET_SESSION_RESP, request_id, {
                "success": False,
                "error": "session_id obrigatório",
            })
            return

        # Tentar ConPTY
        try:
            session = self._conpty_manager.get_session(session_id)
            snap = session.snapshot()
            conn.send_frame(MessageType.GET_SESSION_RESP, request_id, {
                "success": True,
                "session": snap,
            })
            return
        except SessionNotFoundError:
            pass

        # Tentar Process Manager
        try:
            info = self._process_manager.get_session_info(session_id)
            conn.send_frame(MessageType.GET_SESSION_RESP, request_id, {
                "success": True,
                "session": {
                    "session_id": info.session_id,
                    "item_id": info.item_id,
                    "state": info.state.value if hasattr(info.state, 'value') else str(info.state),
                    "pid": info.pid,
                    "exit_code": info.exit_code,
                    "cols": info.cols,
                    "rows": info.rows,
                },
            })
            return
        except ProcessNotFoundError:
            pass

        conn.send_frame(MessageType.GET_SESSION_RESP, request_id, {
            "success": False,
            "error": f"Sessão não encontrada: {session_id}",
        })


# =============================================================================
# IPC SERVER MAIN CLASS
# =============================================================================

class IpcServer:
    """Servidor IPC principal do Aether Host."""

    def __init__(self, config) -> None:
        self.config = config
        self._handler = IpcHandler(config)
        self._pipe_server = SecureNamedPipeServer(config.pipe_name, self._handler.handle_connection)
        self._running = False

    def start(self) -> None:
        """Inicia o servidor IPC."""
        if self._running:
            return
        self._pipe_server.start()
        self._running = True

    def stop(self) -> None:
        """Para o servidor IPC."""
        if not self._running:
            return
        self._pipe_server.stop()
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running


# =============================================================================
# EXPORTS
# =============================================================================

__all__ = [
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