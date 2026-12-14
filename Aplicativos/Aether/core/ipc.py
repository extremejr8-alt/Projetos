"""ACL/SID-protected Windows Named Pipe local IPC using stdlib + ctypes only.

Uses FILE_FLAG_OVERLAPPED with synchronized active-I/O tracking so concurrent
full-duplex ReadFile/WriteFile and close/shutdown wait for overlapped I/O
cancellation/completion before closing Win32 handles or events.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import threading
from typing import Any, Callable

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
PIPE_ACCESS_DUPLEX = 0x00000003
FILE_FLAG_OVERLAPPED = 0x40000000
FILE_FLAG_FIRST_PIPE_INSTANCE = 0x00080000
PIPE_TYPE_BYTE = 0x00000000
PIPE_READMODE_BYTE = 0x00000000
PIPE_WAIT = 0x00000000
PIPE_REJECT_REMOTE_CLIENTS = 0x00000008
PIPE_UNLIMITED_INSTANCES = 255

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
ERROR_IO_PENDING = 997
ERROR_PIPE_CONNECTED = 535
ERROR_OPERATION_ABORTED = 995
ERROR_PIPE_BUSY = 231
WAIT_OBJECT_0 = 0x00000000
INFINITE = 0xFFFFFFFF

TOKEN_QUERY = 0x0008
TokenUser = 1
SDDL_REVISION_1 = 1
SE_KERNEL_OBJECT = 6
DACL_SECURITY_INFORMATION = 0x00000004
OWNER_SECURITY_INFORMATION = 0x00000001

MAX_FRAME_BYTES = 1024 * 1024  # 1 MiB hard framing cap


class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", wintypes.BOOL),
    ]


class OVERLAPPED_OFFSET(ctypes.Structure):
    _fields_ = [("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD)]


class OVERLAPPED_UNION(ctypes.Union):
    _fields_ = [("DUMMYSTRUCTNAME", OVERLAPPED_OFFSET), ("Pointer", ctypes.c_void_p)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_size_t),
        ("InternalHigh", ctypes.c_size_t),
        ("DUMMYUNIONNAME", OVERLAPPED_UNION),
        ("hEvent", wintypes.HANDLE),
    ]


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Sid", ctypes.c_void_p),
        ("Attributes", wintypes.DWORD),
    ]


class TOKEN_USER(ctypes.Structure):
    _fields_ = [("User", SID_AND_ATTRIBUTES)]


kernel32.GetCurrentProcess.argtypes = []
kernel32.GetCurrentProcess.restype = wintypes.HANDLE

kernel32.GetCurrentProcessId.argtypes = []
kernel32.GetCurrentProcessId.restype = wintypes.DWORD

kernel32.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
kernel32.ProcessIdToSessionId.restype = wintypes.BOOL

kernel32.LocalFree.argtypes = [ctypes.c_void_p]
kernel32.LocalFree.restype = ctypes.c_void_p

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE

kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.SetEvent.restype = wintypes.BOOL

kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
kernel32.ResetEvent.restype = wintypes.BOOL

kernel32.WaitForMultipleObjects.argtypes = [
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
    wintypes.BOOL,
    wintypes.DWORD,
]
kernel32.WaitForMultipleObjects.restype = wintypes.DWORD

kernel32.GetOverlappedResult.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(OVERLAPPED),
    ctypes.POINTER(wintypes.DWORD),
    wintypes.BOOL,
]
kernel32.GetOverlappedResult.restype = wintypes.BOOL

kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(OVERLAPPED)]
kernel32.CancelIoEx.restype = wintypes.BOOL

kernel32.CreateNamedPipeW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(SECURITY_ATTRIBUTES),
]
kernel32.CreateNamedPipeW.restype = wintypes.HANDLE

kernel32.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.POINTER(OVERLAPPED)]
kernel32.ConnectNamedPipe.restype = wintypes.BOOL

kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.WaitNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
kernel32.WaitNamedPipeW.restype = wintypes.BOOL

kernel32.ReadFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(OVERLAPPED),
]
kernel32.ReadFile.restype = wintypes.BOOL

kernel32.WriteFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(OVERLAPPED),
]
kernel32.WriteFile.restype = wintypes.BOOL

advapi32.OpenProcessToken.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
]
advapi32.OpenProcessToken.restype = wintypes.BOOL

advapi32.GetTokenInformation.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
advapi32.GetTokenInformation.restype = wintypes.BOOL

advapi32.ConvertSidToStringSidW.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(wintypes.LPWSTR),
]
advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL

advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(wintypes.ULONG),
]
advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL

advapi32.GetSecurityInfo.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
]
advapi32.GetSecurityInfo.restype = wintypes.DWORD

advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.LPWSTR),
    ctypes.POINTER(wintypes.ULONG),
]
advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL


def get_current_user_sid_str() -> str:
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


def get_current_windows_session_id() -> int:
    sid = wintypes.DWORD(0)
    if not kernel32.ProcessIdToSessionId(kernel32.GetCurrentProcessId(), ctypes.byref(sid)):
        raise ctypes.WinError(ctypes.get_last_error())
    return int(sid.value)


def build_owner_only_security_descriptor(user_sid_str: str) -> tuple[ctypes.c_void_p, str]:
    """Protected DACL (D:P) granting GENERIC_ALL only to the current user SID."""
    sddl = f"O:{user_sid_str}D:P(A;;GA;;;{user_sid_str})"
    sd = ctypes.c_void_p()
    if not advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        sddl,
        SDDL_REVISION_1,
        ctypes.byref(sd),
        None,
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return sd, sddl


def read_pipe_sddl(pipe_handle: wintypes.HANDLE) -> str:
    sd = ctypes.c_void_p()
    rc = advapi32.GetSecurityInfo(
        pipe_handle,
        SE_KERNEL_OBJECT,
        OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION,
        None,
        None,
        None,
        None,
        ctypes.byref(sd),
    )
    if rc != 0:
        raise ctypes.WinError(rc)
    try:
        out_str = wintypes.LPWSTR()
        if not advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            sd,
            SDDL_REVISION_1,
            OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION,
            ctypes.byref(out_str),
            None,
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.wstring_at(out_str)
        finally:
            kernel32.LocalFree(out_str)
    finally:
        kernel32.LocalFree(sd)


class PipeConnection:
    """Thread-safe overlapped full-duplex newline-delimited JSON Named Pipe connection."""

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
        # Wait=True guarantees kernel finishes touching stack OVERLAPPED before it leaves scope.
        kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(dummy), True)

    def send_json(self, obj: dict[str, Any]) -> None:
        payload = (json.dumps(obj, separators=(",", ":"), ensure_ascii=True) + "\n").encode("utf-8")
        if len(payload) > MAX_FRAME_BYTES:
            raise ValueError("frame exceeds MAX_FRAME_BYTES")
        with self._write_lock:
            handles = self._enter_io()
            if handles is None:
                raise EOFError("pipe closed")
            h, _read_ev, write_ev, close_ev = handles
            try:
                written_total = 0
                while written_total < len(payload):
                    chunk = payload[written_total : written_total + 4096]
                    kernel32.ResetEvent(write_ev)
                    ov = OVERLAPPED()
                    ov.hEvent = write_ev
                    written = wintypes.DWORD(0)
                    ok = kernel32.WriteFile(h, chunk, len(chunk), ctypes.byref(written), ctypes.byref(ov))
                    if not ok:
                        err = ctypes.get_last_error()
                        if err != ERROR_IO_PENDING:
                            raise EOFError(f"WriteFile failed err={err}")
                        wait_handles = (wintypes.HANDLE * 2)(write_ev, close_ev)
                        wait_res = kernel32.WaitForMultipleObjects(2, wait_handles, False, INFINITE)
                        if wait_res != WAIT_OBJECT_0:
                            self._cancel_and_drain(h, ov)
                            raise EOFError("pipe closed during write")
                        if not kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(written), False):
                            raise EOFError(f"GetOverlappedResult write failed err={ctypes.get_last_error()}")
                    written_total += written.value
            finally:
                self._exit_io()

    def recv_message(self) -> tuple[bool, Any]:
        """Return (True, decoded_json) for a frame, or (False, None) on clean EOF/close."""
        raw_buf = ctypes.create_string_buffer(4096)
        bytes_read = wintypes.DWORD(0)
        with self._read_lock:
            while True:
                nl = self._buf.find(b"\n")
                if nl != -1:
                    if nl > MAX_FRAME_BYTES:
                        raise ValueError("incoming frame exceeds MAX_FRAME_BYTES")
                    line = bytes(self._buf[:nl])
                    del self._buf[: nl + 1]
                    return True, json.loads(line.decode("utf-8"))
                if len(self._buf) >= MAX_FRAME_BYTES:
                    raise ValueError("incoming frame exceeds MAX_FRAME_BYTES")

                handles = self._enter_io()
                if handles is None:
                    return False, None
                h, read_ev, _write_ev, close_ev = handles
                try:
                    kernel32.ResetEvent(read_ev)
                    ov = OVERLAPPED()
                    ov.hEvent = read_ev
                    ok = kernel32.ReadFile(h, raw_buf, 4096, ctypes.byref(bytes_read), ctypes.byref(ov))
                    if not ok:
                        err = ctypes.get_last_error()
                        if err != ERROR_IO_PENDING:
                            return False, None
                        wait_handles = (wintypes.HANDLE * 2)(read_ev, close_ev)
                        wait_res = kernel32.WaitForMultipleObjects(2, wait_handles, False, INFINITE)
                        if wait_res != WAIT_OBJECT_0:
                            self._cancel_and_drain(h, ov)
                            return False, None
                        if not kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(bytes_read), False):
                            return False, None
                    if bytes_read.value == 0:
                        return False, None
                    self._buf.extend(raw_buf.raw[: bytes_read.value])
                finally:
                    self._exit_io()

    def recv_json(self) -> Any:
        ok, val = self.recv_message()
        return val if ok else None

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


class SecureNamedPipeServer:
    """Local-only Named Pipe server protected by owner-SID DACL + PIPE_REJECT_REMOTE_CLIENTS."""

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
                err = ctypes.get_last_error()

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
                    elif err != ERROR_PIPE_CONNECTED:
                        kernel32.CloseHandle(h)
                        if err == ERROR_OPERATION_ABORTED:
                            break
                        continue

                if self._stop_event_py.is_set():
                    kernel32.CloseHandle(h)
                    break

                # Pre-create next listening instance before dispatching so concurrent clients
                # never hit a transient gap with zero listening pipe instances.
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
        if h != INVALID_HANDLE_VALUE and h:
            return PipeConnection(h)
        err = ctypes.get_last_error()
        if err != ERROR_PIPE_BUSY:
            raise ctypes.WinError(err)
        if not kernel32.WaitNamedPipeW(pipe_name, busy_timeout_ms):
            wait_err = ctypes.get_last_error()
            if wait_err != ERROR_PIPE_BUSY:
                raise ctypes.WinError(wait_err)
    raise ctypes.WinError(ERROR_PIPE_BUSY)
