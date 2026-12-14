"""Windows ConPTY session manager using Python 3.15 stdlib + ctypes only.

Implements controlled creation, bidirectional I/O on separate pipe threads,
bounded in-memory output ring buffer with monotonic byte cursors, resize,
fail-closed Job Object process-tree cleanup, and deadlock-safe ClosePseudoConsole.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import threading
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Callable

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102
INFINITE = 0xFFFFFFFF
STILL_ACTIVE = 259

EXTENDED_STARTUPINFO_PRESENT = 0x00080000
STARTF_USESTDHANDLES = 0x00000100
CREATE_SUSPENDED = 0x00000004
PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016
CREATE_UNICODE_ENVIRONMENT = 0x00000400

JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JobObjectExtendedLimitInformation = 9

HPCON = ctypes.c_void_p


class JobAssignmentError(OSError):
    """Raised when binding the child process to a Job Object fails."""


class COORD(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", wintypes.BOOL),
    ]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [
        ("StartupInfo", STARTUPINFOW),
        ("lpAttributeList", ctypes.c_void_p),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


# Explicit 64-bit safe Win32 prototypes
kernel32.CreatePipe.argtypes = [
    ctypes.POINTER(wintypes.HANDLE),
    ctypes.POINTER(wintypes.HANDLE),
    ctypes.POINTER(SECURITY_ATTRIBUTES),
    wintypes.DWORD,
]
kernel32.CreatePipe.restype = wintypes.BOOL

kernel32.ReadFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
kernel32.ReadFile.restype = wintypes.BOOL

kernel32.WriteFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
kernel32.WriteFile.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.CreatePseudoConsole.argtypes = [
    COORD,
    wintypes.HANDLE,
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(HPCON),
]
kernel32.CreatePseudoConsole.restype = ctypes.c_long  # HRESULT

kernel32.ResizePseudoConsole.argtypes = [HPCON, COORD]
kernel32.ResizePseudoConsole.restype = ctypes.c_long

kernel32.ClosePseudoConsole.argtypes = [HPCON]
kernel32.ClosePseudoConsole.restype = None

kernel32.InitializeProcThreadAttributeList.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.InitializeProcThreadAttributeList.restype = wintypes.BOOL

kernel32.UpdateProcThreadAttribute.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_size_t,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_void_p,
    ctypes.c_void_p,
]
kernel32.UpdateProcThreadAttribute.restype = wintypes.BOOL

kernel32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
kernel32.DeleteProcThreadAttributeList.restype = None

kernel32.CreateProcessW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.LPWSTR,
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.BOOL,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.LPCWSTR,
    ctypes.POINTER(STARTUPINFOEXW),
    ctypes.POINTER(PROCESS_INFORMATION),
]
kernel32.CreateProcessW.restype = wintypes.BOOL

kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
kernel32.ResumeThread.restype = wintypes.DWORD

kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD

kernel32.GetExitCodeProcess.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.GetExitCodeProcess.restype = wintypes.BOOL

kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel32.TerminateProcess.restype = wintypes.BOOL

kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
kernel32.CreateJobObjectW.restype = wintypes.HANDLE

kernel32.SetInformationJobObject.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
]
kernel32.SetInformationJobObject.restype = wintypes.BOOL

kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel32.TerminateJobObject.restype = wintypes.BOOL


def _pack_coord(cols: int, rows: int) -> COORD:
    return COORD(X=cols, Y=rows)


class BoundedOutputBuffer:
    """Thread-safe bounded ring buffer tracking monotonic byte offsets."""

    def __init__(self, max_bytes: int = 65536) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self._chunks: deque[bytes] = deque()
        self._current_bytes = 0
        self._base_seq = 0
        self._total_bytes = 0
        self._lock = threading.Lock()

    def append(self, data: bytes) -> tuple[int, int]:
        if not data:
            with self._lock:
                return self._total_bytes, self._total_bytes
        with self._lock:
            start_seq = self._total_bytes
            if len(data) >= self.max_bytes:
                tail = data[-self.max_bytes :]
                self._chunks.clear()
                self._chunks.append(tail)
                self._current_bytes = len(tail)
                self._total_bytes += len(data)
                self._base_seq = self._total_bytes - self._current_bytes
            else:
                self._chunks.append(data)
                self._current_bytes += len(data)
                self._total_bytes += len(data)
                while self._current_bytes > self.max_bytes and self._chunks:
                    removed = self._chunks.popleft()
                    self._current_bytes -= len(removed)
                    self._base_seq += len(removed)
            return start_seq, self._total_bytes

    def read_since(self, since_seq: int) -> tuple[bytes, int, bool]:
        """Return (bytes, next_seq, truncated) starting at since_seq."""
        with self._lock:
            if since_seq < 0:
                since_seq = 0
            if since_seq >= self._total_bytes:
                return b"", self._total_bytes, False
            truncated = since_seq < self._base_seq
            effective_seq = max(since_seq, self._base_seq)
            offset = effective_seq - self._base_seq
            joined = b"".join(self._chunks)
            return joined[offset:], self._total_bytes, truncated

    def clear(self) -> None:
        with self._lock:
            self._chunks.clear()
            self._current_bytes = 0

    def stats(self) -> tuple[int, int, int]:
        with self._lock:
            return self._current_bytes, self._base_seq, self._total_bytes


@dataclass(frozen=True)
class AllowedProfile:
    profile_id: str
    command_line: str
    working_dir: str
    description: str


def build_poc_allowlist(python_exe: str, workspace_dir: str) -> dict[str, AllowedProfile]:
    """Fixed server-side allowlist for PoC testing only. No client command strings."""
    target_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_target.py")
    cmd_exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
    return {
        "poc-echo": AllowedProfile(
            profile_id="poc-echo",
            command_line=f'"{python_exe}" -u "{target_script}" interactive',
            working_dir=workspace_dir,
            description="Controlled interactive Python test target",
        ),
        "poc-burst": AllowedProfile(
            profile_id="poc-burst",
            command_line=f'"{python_exe}" -u "{target_script}" burst 500',
            working_dir=workspace_dir,
            description="Controlled burst output test target",
        ),
        "poc-crash": AllowedProfile(
            profile_id="poc-crash",
            command_line=f'"{python_exe}" -u "{target_script}" crash',
            working_dir=workspace_dir,
            description="Controlled non-zero exit test target",
        ),
        "poc-cmd": AllowedProfile(
            profile_id="poc-cmd",
            command_line=f'"{cmd_exe}" /Q',
            working_dir=workspace_dir,
            description="Controlled Windows cmd.exe ConPTY test",
        ),
    }


class ConPtySession:
    """Single ConPTY-backed interactive session with fail-closed Job Object cleanup."""

    def __init__(
        self,
        profile: AllowedProfile,
        cols: int = 100,
        rows: int = 30,
        buffer_bytes: int = 65536,
        on_output: Callable[[str, int, bytes], None] | None = None,
        on_exit: Callable[[str, int | None], None] | None = None,
    ) -> None:
        if not (10 <= cols <= 500 and 5 <= rows <= 200):
            raise ValueError("cols/rows out of allowed bounds")
        self.session_id = str(uuid.uuid4())
        self.profile = profile
        self.cols = cols
        self.rows = rows
        self.buffer = BoundedOutputBuffer(max_bytes=buffer_bytes)
        self._on_output = on_output
        self._on_exit = on_exit

        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        # Serializes buffer append/snapshot with subscriber emit so attach+replay+events never invert.
        self.stream_lock = threading.RLock()

        self.state = "starting"
        self.pid: int | None = None
        self.exit_code: int | None = None
        self.job_assigned = False
        self.tree_termination_reliable = False

        self._hpc: HPCON | None = None
        self._pipe_in_write: wintypes.HANDLE | None = None
        self._pipe_out_read: wintypes.HANDLE | None = None
        self._h_process: wintypes.HANDLE | None = None
        self._h_thread: wintypes.HANDLE | None = None
        self._h_job: wintypes.HANDLE | None = None
        self._attr_list: ctypes.Array[ctypes.c_byte] | None = None
        self._attr_initialized = False
        self._reader_thread: threading.Thread | None = None
        self._waiter_thread: threading.Thread | None = None
        self._closed = False

    def start(self) -> None:
        pipe_in_read = wintypes.HANDLE()
        pipe_in_write = wintypes.HANDLE()
        pipe_out_read = wintypes.HANDLE()
        pipe_out_write = wintypes.HANDLE()

        if not kernel32.CreatePipe(ctypes.byref(pipe_in_read), ctypes.byref(pipe_in_write), None, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        if not kernel32.CreatePipe(ctypes.byref(pipe_out_read), ctypes.byref(pipe_out_write), None, 0):
            err = ctypes.get_last_error()
            kernel32.CloseHandle(pipe_in_read)
            kernel32.CloseHandle(pipe_in_write)
            raise ctypes.WinError(err)

        hpc = HPCON()
        hr = kernel32.CreatePseudoConsole(
            _pack_coord(self.cols, self.rows),
            pipe_in_read,
            pipe_out_write,
            0,
            ctypes.byref(hpc),
        )
        kernel32.CloseHandle(pipe_in_read)
        kernel32.CloseHandle(pipe_out_write)
        if hr != 0:
            kernel32.CloseHandle(pipe_in_write)
            kernel32.CloseHandle(pipe_out_read)
            raise OSError(f"CreatePseudoConsole failed with HRESULT=0x{hr & 0xFFFFFFFF:08X}")

        self._hpc = hpc
        self._pipe_in_write = pipe_in_write
        self._pipe_out_read = pipe_out_read

        try:
            self._spawn_child(hpc)
        except Exception:
            self.close(force_kill=True)
            raise

        self.state = "running"
        self._reader_thread = threading.Thread(
            target=self._read_loop,
            name=f"conpty-read-{self.session_id[:8]}",
            daemon=True,
        )
        self._waiter_thread = threading.Thread(
            target=self._wait_loop,
            name=f"conpty-wait-{self.session_id[:8]}",
            daemon=True,
        )
        self._reader_thread.start()
        self._waiter_thread.start()

    def _spawn_child(self, hpc: HPCON) -> None:
        h_job = kernel32.CreateJobObjectW(None, None)
        if not h_job:
            raise ctypes.WinError(ctypes.get_last_error())
        job_info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        job_info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
            h_job,
            JobObjectExtendedLimitInformation,
            ctypes.byref(job_info),
            ctypes.sizeof(job_info),
        ):
            err = ctypes.get_last_error()
            kernel32.CloseHandle(h_job)
            raise ctypes.WinError(err)
        self._h_job = h_job

        attr_size = ctypes.c_size_t(0)
        kernel32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attr_size))
        attr_buf = (ctypes.c_byte * attr_size.value)()
        if not kernel32.InitializeProcThreadAttributeList(attr_buf, 1, 0, ctypes.byref(attr_size)):
            raise ctypes.WinError(ctypes.get_last_error())
        self._attr_list = attr_buf
        self._attr_initialized = True

        hpc_val = ctypes.c_void_p(hpc if isinstance(hpc, int) else hpc.value)
        if not kernel32.UpdateProcThreadAttribute(
            attr_buf,
            0,
            PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
            hpc_val,
            ctypes.sizeof(HPCON),
            None,
            None,
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        si = STARTUPINFOEXW()
        si.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
        si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        si.StartupInfo.hStdInput = None
        si.StartupInfo.hStdOutput = None
        si.StartupInfo.hStdError = None
        si.lpAttributeList = ctypes.cast(attr_buf, ctypes.c_void_p)

        pi = PROCESS_INFORMATION()
        cmd_buf = ctypes.create_unicode_buffer(self.profile.command_line)
        # Start suspended so AssignProcessToJobObject runs before child can fork descendants.
        ok = kernel32.CreateProcessW(
            None,
            cmd_buf,
            None,
            None,
            False,
            EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT | CREATE_SUSPENDED,
            None,
            self.profile.working_dir,
            ctypes.byref(si),
            ctypes.byref(pi),
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

        self._h_process = pi.hProcess
        self._h_thread = pi.hThread
        self.pid = int(pi.dwProcessId)

        if not kernel32.AssignProcessToJobObject(h_job, pi.hProcess):
            err = ctypes.get_last_error()
            self.job_assigned = False
            self.tree_termination_reliable = False
            kernel32.TerminateProcess(pi.hProcess, 1)
            kernel32.WaitForSingleObject(pi.hProcess, 1000)
            raise JobAssignmentError(
                err,
                f"AssignProcessToJobObject failed (winerror={err}); aborted session startup",
            )

        self.job_assigned = True
        self.tree_termination_reliable = True

        if kernel32.ResumeThread(pi.hThread) == 0xFFFFFFFF:
            err = ctypes.get_last_error()
            raise ctypes.WinError(err)

    def _read_loop(self) -> None:
        buf = ctypes.create_string_buffer(4096)
        bytes_read = wintypes.DWORD(0)
        while True:
            with self._lock:
                handle = self._pipe_out_read
            if not handle:
                break
            ok = kernel32.ReadFile(handle, buf, 4096, ctypes.byref(bytes_read), None)
            if not ok or bytes_read.value == 0:
                break
            chunk = buf.raw[: bytes_read.value]
            with self.stream_lock:
                start_seq, _ = self.buffer.append(chunk)
                if self._on_output is not None:
                    try:
                        self._on_output(self.session_id, start_seq, chunk)
                    except Exception:
                        pass

    def _wait_loop(self) -> None:
        with self._lock:
            h_proc = self._h_process
        if not h_proc:
            return
        kernel32.WaitForSingleObject(h_proc, INFINITE)
        code = wintypes.DWORD(STILL_ACTIVE)
        kernel32.GetExitCodeProcess(h_proc, ctypes.byref(code))
        with self.stream_lock:
            with self._lock:
                self.exit_code = int(code.value)
                if not self._closed:
                    self.state = "exited"
                    if self._hpc is not None:
                        hpc = self._hpc
                        self._hpc = None
                        kernel32.ClosePseudoConsole(hpc)
            if self._on_exit is not None and not self._closed:
                try:
                    self._on_exit(self.session_id, self.exit_code)
                except Exception:
                    pass

    def write_input(self, data: bytes) -> int:
        if not data:
            return 0
        with self._lock:
            if self._closed or self.state != "running" or not self._pipe_in_write:
                raise RuntimeError("session is not accepting input")
            handle = self._pipe_in_write
        written_total = 0
        with self._write_lock:
            view = memoryview(data)
            while written_total < len(data):
                chunk = bytes(view[written_total : written_total + 4096])
                written = wintypes.DWORD(0)
                ok = kernel32.WriteFile(handle, chunk, len(chunk), ctypes.byref(written), None)
                if not ok:
                    raise ctypes.WinError(ctypes.get_last_error())
                written_total += written.value
        return written_total

    def resize(self, cols: int, rows: int) -> None:
        if not (10 <= cols <= 500 and 5 <= rows <= 200):
            raise ValueError("cols/rows out of allowed bounds")
        with self._lock:
            if self._closed or self.state != "running" or self._hpc is None:
                raise RuntimeError("session is not running")
            hr = kernel32.ResizePseudoConsole(self._hpc, _pack_coord(cols, rows))
            if hr != 0:
                raise OSError(f"ResizePseudoConsole failed HRESULT=0x{hr & 0xFFFFFFFF:08X}")
            self.cols = cols
            self.rows = rows

    def close(self, force_kill: bool = False) -> int | None:
        with self._lock:
            if self._closed:
                return self.exit_code
            self._closed = True
            self.state = "closing"
            hpc = self._hpc
            self._hpc = None
            h_in = self._pipe_in_write
            self._pipe_in_write = None
            h_proc = self._h_process
            h_job = self._h_job
            self._h_job = None

        if force_kill and h_proc:
            kernel32.TerminateProcess(h_proc, 1)

        if h_in:
            kernel32.CloseHandle(h_in)
        if hpc is not None:
            kernel32.ClosePseudoConsole(hpc)

        if h_job and self.job_assigned:
            kernel32.TerminateJobObject(h_job, 1)

        if h_proc:
            res = kernel32.WaitForSingleObject(h_proc, 1500)
            if res == WAIT_TIMEOUT:
                kernel32.TerminateProcess(h_proc, 1)
                kernel32.WaitForSingleObject(h_proc, 1000)
            code = wintypes.DWORD(0)
            if kernel32.GetExitCodeProcess(h_proc, ctypes.byref(code)):
                self.exit_code = int(code.value)

        if h_job:
            kernel32.CloseHandle(h_job)

        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=2.0)
        if self._waiter_thread and self._waiter_thread.is_alive():
            self._waiter_thread.join(timeout=2.0)

        with self._lock:
            if self._pipe_out_read:
                kernel32.CloseHandle(self._pipe_out_read)
                self._pipe_out_read = None
            if self._h_thread:
                kernel32.CloseHandle(self._h_thread)
                self._h_thread = None
            if self._h_process:
                kernel32.CloseHandle(self._h_process)
                self._h_process = None
            if self._attr_initialized and self._attr_list is not None:
                kernel32.DeleteProcThreadAttributeList(self._attr_list)
                self._attr_initialized = False
                self._attr_list = None
            self.state = "closed"
            return self.exit_code

    def snapshot(self) -> dict[str, object]:
        buf_bytes, base_seq, total_bytes = self.buffer.stats()
        return {
            "session_id": self.session_id,
            "profile_id": self.profile.profile_id,
            "state": self.state,
            "pid": self.pid,
            "exit_code": self.exit_code,
            "cols": self.cols,
            "rows": self.rows,
            "buffer_bytes": buf_bytes,
            "base_seq": base_seq,
            "total_bytes": total_bytes,
            "tree_termination_reliable": self.tree_termination_reliable,
        }
