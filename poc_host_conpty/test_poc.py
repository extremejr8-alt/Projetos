"""Comprehensive verification suite for Stage 3 ConPTY + ACL/SID IPC PoC."""

from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock
import uuid

from poc_host_conpty import conpty as conpty_mod
from poc_host_conpty.agent import MAX_INPUT_BYTES, PocHostAgent
from poc_host_conpty.conpty import JobAssignmentError
from poc_host_conpty.ipc import (
    GENERIC_READ,
    GENERIC_WRITE,
    INVALID_HANDLE_VALUE,
    MAX_FRAME_BYTES,
    OPEN_EXISTING,
    OVERLAPPED,
    PipeConnection,
    SecureNamedPipeServer,
    advapi32,
    connect_named_pipe,
    get_current_user_sid_str,
    get_current_windows_session_id,
    kernel32,
    read_pipe_sddl,
)

# Win32 constants & prototypes for kernel-level ACL and zero-orphan verification
TOKEN_ALL_ACCESS = 0x000F01FF
TOKEN_DUPLICATE = 0x0002
TOKEN_IMPERSONATE = 0x0004
TOKEN_QUERY = 0x0008
SecurityImpersonation = 2
TokenImpersonation = 2
ERROR_ACCESS_DENIED = 5
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259
TH32CS_SNAPPROCESS = 0x00000002


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


advapi32.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
advapi32.ConvertStringSidToSidW.restype = wintypes.BOOL

advapi32.CreateRestrictedToken.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(SID_AND_ATTRIBUTES),
    ctypes.POINTER(wintypes.HANDLE),
]
advapi32.CreateRestrictedToken.restype = wintypes.BOOL

advapi32.DuplicateTokenEx.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.c_void_p,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.POINTER(wintypes.HANDLE),
]
advapi32.DuplicateTokenEx.restype = wintypes.BOOL

advapi32.ImpersonateLoggedOnUser.argtypes = [wintypes.HANDLE]
advapi32.ImpersonateLoggedOnUser.restype = wintypes.BOOL

advapi32.RevertToSelf.argtypes = []
advapi32.RevertToSelf.restype = wintypes.BOOL

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE

kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE

kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wintypes.BOOL

kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wintypes.BOOL


def is_pid_alive(pid: int) -> bool:
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return False
    try:
        code = wintypes.DWORD(0)
        if not kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(h)


def child_pids_of(parent_pid: int) -> list[int]:
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE or not snap:
        return []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        found: list[int] = []
        if kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                if int(entry.th32ParentProcessID) == parent_pid:
                    found.append(int(entry.th32ProcessID))
                if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                    break
        return found
    finally:
        kernel32.CloseHandle(snap)


def send_raw_pipe_bytes(conn: PipeConnection, raw: bytes) -> None:
    ov = OVERLAPPED()
    ov.hEvent = kernel32.CreateEventW(None, True, False, None)
    try:
        written = wintypes.DWORD(0)
        ok = kernel32.WriteFile(conn._handle, raw, len(raw), ctypes.byref(written), ctypes.byref(ov))
        if not ok:
            kernel32.GetOverlappedResult(conn._handle, ctypes.byref(ov), ctypes.byref(written), True)
    finally:
        kernel32.CloseHandle(ov.hEvent)


class RpcClient:
    """Test helper reading async events and synchronous responses from PipeConnection."""

    def __init__(self, pipe_name: str) -> None:
        self.conn: PipeConnection = connect_named_pipe(pipe_name)
        self.events: list[dict] = []
        self.raw_messages: list[dict] = []
        self._responses: dict[str, dict] = {}
        self._unkeyed_responses: list[dict] = []
        self._cond = threading.Condition()
        self._closed = False
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()

    def _reader(self) -> None:
        while not self._closed:
            try:
                msg = self.conn.recv_json()
            except Exception:
                msg = None
            if msg is None:
                with self._cond:
                    self._closed = True
                    self._cond.notify_all()
                break
            with self._cond:
                self.raw_messages.append(msg)
                if msg.get("type") == "response":
                    if msg.get("id") is not None:
                        self._responses[str(msg["id"])] = msg
                    else:
                        self._unkeyed_responses.append(msg)
                else:
                    self.events.append(msg)
                self._cond.notify_all()

    def call(self, op: str, timeout: float = 5.0, **kwargs) -> dict:
        req_id = uuid.uuid4().hex[:8]
        payload = {"id": req_id, "op": op, **kwargs}
        self.conn.send_json(payload)
        deadline = time.monotonic() + timeout
        with self._cond:
            while req_id not in self._responses:
                if self._closed:
                    raise EOFError("pipe closed waiting for response")
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise TimeoutError(f"timeout waiting for {op}")
                self._cond.wait(timeout=rem)
            return self._responses.pop(req_id)

    def send_raw_json_obj(self, obj: object, timeout: float = 3.0) -> dict:
        raw = (
            __import__("json").dumps(obj, separators=(",", ":"), ensure_ascii=True) + "\n"
        ).encode("utf-8")
        keyed_id = (
            str(obj["id"])
            if isinstance(obj, dict)
            and obj.get("id") is not None
            and not isinstance(obj.get("id"), (bool, list, dict))
            else None
        )
        with self._cond:
            before_count = len(self._unkeyed_responses)
        send_raw_pipe_bytes(self.conn, raw)
        deadline = time.monotonic() + timeout
        with self._cond:
            if keyed_id is not None:
                while keyed_id not in self._responses:
                    if self._closed:
                        raise EOFError("pipe closed waiting for keyed response")
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        raise TimeoutError("timeout waiting for keyed response")
                    self._cond.wait(timeout=rem)
                return self._responses.pop(keyed_id)
            while len(self._unkeyed_responses) == before_count:
                if self._closed:
                    raise EOFError("pipe closed waiting for unkeyed response")
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise TimeoutError("timeout waiting for unkeyed response")
                self._cond.wait(timeout=rem)
            return self._unkeyed_responses[-1]

    def wait_output_contains(self, needle: str, timeout: float = 5.0, session_id: str | None = None) -> str:
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                joined = b"".join(
                    base64.b64decode(ev["data_b64"])
                    for ev in self.events
                    if ev.get("event") == "output"
                    and (session_id is None or ev.get("session_id") == session_id)
                ).decode("utf-8", errors="replace")
                if needle in joined:
                    return joined
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise AssertionError(f"Timed out waiting for {needle!r}; got {joined!r}")
                self._cond.wait(timeout=rem)

    def wait_exit(self, session_id: str, timeout: float = 5.0) -> int | None:
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                for ev in self.events:
                    if ev.get("event") == "exit" and ev.get("session_id") == session_id:
                        return ev.get("exit_code")
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise AssertionError("Timed out waiting for exit event")
                self._cond.wait(timeout=rem)

    def close(self) -> None:
        self._closed = True
        self.conn.close()
        self._thread.join(timeout=1.5)


class Stage3PocTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pipe_name = rf"\\.\pipe\aether-host-poc-test-{uuid.uuid4().hex[:10]}"
        self.agent = PocHostAgent(
            pipe_name=self.pipe_name,
            default_buffer_bytes=32768,
            max_active_sessions=16,
            max_retained_closed=8,
        )
        self.agent.start()

    def tearDown(self) -> None:
        self.agent.stop()

    def test_01_user_session_ping_and_reject_arbitrary_commands(self) -> None:
        client = RpcClient(self.pipe_name)
        try:
            ping = client.call("ping")
            self.assertTrue(ping["ok"])
            res = ping["result"]
            self.assertEqual(res["status"], "ready")
            self.assertEqual(res["windows_session_id"], get_current_windows_session_id())
            self.assertGreater(res["windows_session_id"], 0)
            self.assertEqual(res["owner_sid"], get_current_user_sid_str())

            bad_profile = client.call("create_session", profile_id="powershell-arbitrary")
            self.assertFalse(bad_profile["ok"])
            self.assertEqual(bad_profile["error"], "unknown_or_disallowed_profile")

            bad_fields = client.call(
                "create_session",
                profile_id="poc-echo",
                command="whoami",
            )
            self.assertFalse(bad_fields["ok"])
            self.assertEqual(bad_fields["error"], "forbidden_arbitrary_execution_fields")
        finally:
            client.close()

    def test_02_bidirectional_io_resize_and_controlled_close_no_orphans(self) -> None:
        client = RpcClient(self.pipe_name)
        try:
            created = client.call("create_session", profile_id="poc-echo", cols=90, rows=28)
            self.assertTrue(created["ok"])
            sess = created["result"]
            sid = sess["session_id"]
            pid = sess["pid"]
            self.assertTrue(sess["tree_termination_reliable"])
            self.assertTrue(is_pid_alive(pid))

            att = client.call("attach", session_id=sid, since_seq=0)
            self.assertTrue(att["ok"])
            client.wait_output_contains(f"READY pid={pid}")

            inp = client.call(
                "input",
                session_id=sid,
                data_b64=base64.b64encode(b"hello-conpty\r\n").decode("ascii"),
            )
            self.assertTrue(inp["ok"])
            client.wait_output_contains("ECHO:hello-conpty")

            rsz = client.call("resize", session_id=sid, cols=132, rows=42)
            self.assertTrue(rsz["ok"])
            client.call(
                "input",
                session_id=sid,
                data_b64=base64.b64encode(b"SIZE\r\n").decode("ascii"),
            )
            client.wait_output_contains("TERM_SIZE=132x42")

            closed = client.call("close_session", session_id=sid)
            self.assertTrue(closed["ok"])
            time.sleep(0.2)
            self.assertFalse(is_pid_alive(pid))
            self.assertEqual(child_pids_of(pid), [])
        finally:
            client.close()

    def test_03_disconnect_reconnect_and_buffered_output_recovery(self) -> None:
        c1 = RpcClient(self.pipe_name)
        pid = None
        sid = None
        try:
            created = c1.call("create_session", profile_id="poc-echo")
            self.assertTrue(created["ok"])
            sid = created["result"]["session_id"]
            pid = created["result"]["pid"]

            att1 = c1.call("attach", session_id=sid, since_seq=0)
            self.assertTrue(att1["ok"])
            c1.wait_output_contains(f"READY pid={pid}")

            seq_cursor = att1["result"]["next_seq"]
            for ev in c1.events:
                if ev.get("event") == "output":
                    seq_cursor = max(seq_cursor, ev["next_seq"])
        finally:
            c1.close()

        time.sleep(0.15)
        self.assertTrue(is_pid_alive(pid))

        c2 = RpcClient(self.pipe_name)
        try:
            listing = c2.call("list_sessions")
            self.assertEqual(listing["result"]["sessions"][0]["state"], "running")
            c2.call(
                "input",
                session_id=sid,
                data_b64=base64.b64encode(b"missed-while-offline\r\n").decode("ascii"),
            )
            time.sleep(0.25)
        finally:
            c2.close()

        c3 = RpcClient(self.pipe_name)
        try:
            att3 = c3.call("attach", session_id=sid, since_seq=seq_cursor)
            self.assertTrue(att3["ok"])
            self.assertFalse(att3["result"]["truncated"])
            recovered = base64.b64decode(att3["result"]["replay_b64"]).decode("utf-8", errors="replace")
            self.assertIn("ECHO:missed-while-offline", recovered)

            c3.call(
                "input",
                session_id=sid,
                data_b64=base64.b64encode(b"back-online\r\n").decode("ascii"),
            )
            c3.wait_output_contains("ECHO:back-online")
            c3.call("close_session", session_id=sid)
            time.sleep(0.2)
            self.assertFalse(is_pid_alive(pid))
        finally:
            c3.close()

    def test_04_bounded_ring_buffer_eviction(self) -> None:
        client = RpcClient(self.pipe_name)
        try:
            created = client.call("create_session", profile_id="poc-burst", buffer_bytes=1024)
            self.assertTrue(created["ok"])
            sid = created["result"]["session_id"]

            exit_code = None
            deadline = time.monotonic() + 6.0
            while time.monotonic() < deadline:
                snap = client.call("list_sessions")["result"]["sessions"][0]
                if snap["state"] == "exited":
                    exit_code = snap["exit_code"]
                    break
                time.sleep(0.05)
            self.assertEqual(exit_code, 0)
            self.assertLessEqual(snap["buffer_bytes"], 1024)
            self.assertGreater(snap["total_bytes"], 10000)

            att = client.call("attach", session_id=sid, since_seq=0)
            self.assertTrue(att["ok"])
            self.assertTrue(att["result"]["truncated"])
            tail = base64.b64decode(att["result"]["replay_b64"]).decode("utf-8", errors="replace")
            self.assertLessEqual(len(tail.encode("utf-8")), 1024)
            self.assertIn("BURST_LINE_0499_", tail)
            self.assertNotIn("BURST_LINE_0000_", tail)
            client.call("close_session", session_id=sid)
        finally:
            client.close()

    def test_05_unexpected_exit_and_malformed_ipc_handling(self) -> None:
        client = RpcClient(self.pipe_name)
        try:
            created = client.call("create_session", profile_id="poc-crash")
            sid = created["result"]["session_id"]
            client.call("attach", session_id=sid, since_seq=0)
            code = client.wait_exit(sid, timeout=5.0)
            self.assertEqual(code, 42)

            bad_conn = connect_named_pipe(self.pipe_name)
            try:
                send_raw_pipe_bytes(bad_conn, b"{not-valid-json\n")
                err_resp = bad_conn.recv_json()
                self.assertIsNotNone(err_resp)
                self.assertFalse(err_resp["ok"])
                self.assertIn("invalid_frame", err_resp["error"])
            finally:
                bad_conn.close()

            ping = client.call("ping")
            self.assertTrue(ping["ok"])
            client.call("close_session", session_id=sid)
        finally:
            client.close()

    def test_06_cmd_exe_conpty_tree_cleanup_zero_orphans(self) -> None:
        client = RpcClient(self.pipe_name)
        try:
            created = client.call("create_session", profile_id="poc-cmd")
            self.assertTrue(created["ok"])
            sid = created["result"]["session_id"]
            pid = created["result"]["pid"]
            client.call("attach", session_id=sid, since_seq=0)
            client.call(
                "input",
                session_id=sid,
                data_b64=base64.b64encode(b"echo CMD_CONPTY_OK\r\n").decode("ascii"),
            )
            client.wait_output_contains("CMD_CONPTY_OK")

            client.call(
                "input",
                session_id=sid,
                data_b64=base64.b64encode(b"ping -n 30 127.0.0.1 >nul\r\n").decode("ascii"),
            )
            time.sleep(0.5)
            descendants = child_pids_of(pid)
            self.assertGreaterEqual(len(descendants), 1)

            client.call("close_session", session_id=sid)
            time.sleep(0.25)
            self.assertFalse(is_pid_alive(pid))
            for cpid in descendants:
                self.assertFalse(is_pid_alive(cpid), f"Orphan child PID {cpid} survived close_session")
        finally:
            client.close()

    def test_07_named_pipe_acl_sid_and_restricted_token_block(self) -> None:
        owner_sid = get_current_user_sid_str()

        conn = connect_named_pipe(self.pipe_name)
        try:
            sddl = read_pipe_sddl(conn._handle)
        finally:
            conn.close()

        self.assertIn(f"O:{owner_sid}", sddl)
        self.assertIn("D:P", sddl)
        self.assertIn(owner_sid, sddl)
        self.assertEqual(sddl.count("(A;"), 1, f"Expected single owner ACE, got SDDL={sddl}")
        for forbidden in ("WD", "AU", "BU", "BG"):
            self.assertNotIn(f";;;{forbidden})", sddl)

        h_proc_tok = wintypes.HANDLE()
        self.assertTrue(
            advapi32.OpenProcessToken(
                kernel32.GetCurrentProcess(),
                TOKEN_DUPLICATE | TOKEN_IMPERSONATE | TOKEN_QUERY,
                ctypes.byref(h_proc_tok),
            )
        )
        everyone_sid = ctypes.c_void_p()
        self.assertTrue(advapi32.ConvertStringSidToSidW("S-1-1-0", ctypes.byref(everyone_sid)))
        restrict_arr = (SID_AND_ATTRIBUTES * 1)()
        restrict_arr[0].Sid = everyone_sid
        restrict_arr[0].Attributes = 0

        h_restricted = wintypes.HANDLE()
        h_imp = wintypes.HANDLE()
        try:
            ok = advapi32.CreateRestrictedToken(
                h_proc_tok, 0, 0, None, 0, None, 1, restrict_arr, ctypes.byref(h_restricted)
            )
            self.assertTrue(ok, f"CreateRestrictedToken err={ctypes.get_last_error()}")
            self.assertTrue(
                advapi32.DuplicateTokenEx(
                    h_restricted,
                    TOKEN_ALL_ACCESS,
                    None,
                    SecurityImpersonation,
                    TokenImpersonation,
                    ctypes.byref(h_imp),
                )
            )
            result_holder: dict[str, int] = {}

            def attempt_as_restricted() -> None:
                self.assertTrue(advapi32.ImpersonateLoggedOnUser(h_imp))
                try:
                    h = kernel32.CreateFileW(
                        self.pipe_name,
                        GENERIC_READ | GENERIC_WRITE,
                        0,
                        None,
                        OPEN_EXISTING,
                        0,
                        None,
                    )
                    if h != INVALID_HANDLE_VALUE and h:
                        kernel32.CloseHandle(h)
                        result_holder["err"] = 0
                    else:
                        result_holder["err"] = ctypes.get_last_error()
                finally:
                    advapi32.RevertToSelf()

            t = threading.Thread(target=attempt_as_restricted)
            t.start()
            t.join(timeout=3.0)
            self.assertEqual(result_holder.get("err"), ERROR_ACCESS_DENIED)
        finally:
            if h_imp:
                kernel32.CloseHandle(h_imp)
            if h_restricted:
                kernel32.CloseHandle(h_restricted)
            kernel32.LocalFree(everyone_sid)
            kernel32.CloseHandle(h_proc_tok)

    def test_08_pipe_squatting_blocked_and_cross_process_client(self) -> None:
        squatter = SecureNamedPipeServer(self.pipe_name, lambda _c: None)
        with self.assertRaises(OSError) as ctx:
            squatter.start()
        self.assertEqual(getattr(ctx.exception, "winerror", None), ERROR_ACCESS_DENIED)

        script = (
            "from poc_host_conpty.ipc import connect_named_pipe; "
            f"c = connect_named_pipe(r'{self.pipe_name}'); "
            "c.send_json({'id': 'x1', 'op': 'ping'}); "
            "r = c.recv_json(); "
            "c.close(); "
            "assert r['ok'] and r['result']['status'] == 'ready', r; "
            "print('CROSS_PROC_OK')"
        )
        proc = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("CROSS_PROC_OK", proc.stdout)

    def test_09_job_object_assignment_failure_aborts_cleanly(self) -> None:
        spawned_pids: list[int] = []
        orig_create = conpty_mod.kernel32.CreateProcessW

        def spy_create(*args):
            ok = orig_create(*args)
            if ok:
                # Last arg is ctypes.byref(pi)
                pi = args[-1]._obj
                spawned_pids.append(int(pi.dwProcessId))
            return ok

        def fail_assign(_job, _proc):
            ctypes.set_last_error(ERROR_ACCESS_DENIED)
            return 0

        client = RpcClient(self.pipe_name)
        try:
            with (
                mock.patch.object(conpty_mod.kernel32, "CreateProcessW", side_effect=spy_create),
                mock.patch.object(conpty_mod.kernel32, "AssignProcessToJobObject", side_effect=fail_assign),
            ):
                resp = client.call("create_session", profile_id="poc-echo")
                self.assertFalse(resp["ok"])
                self.assertIn("AssignProcessToJobObject failed", resp["error"])

            self.assertEqual(len(spawned_pids), 1)
            time.sleep(0.15)
            self.assertFalse(is_pid_alive(spawned_pids[0]))
            self.assertEqual(client.call("list_sessions")["result"]["sessions"], [])

            # Direct ConPtySession unit verification also raises JobAssignmentError and leaves reliable=False
            profile = self.agent.allowlist["poc-echo"]
            sess = conpty_mod.ConPtySession(profile)
            with mock.patch.object(conpty_mod.kernel32, "AssignProcessToJobObject", side_effect=fail_assign):
                with self.assertRaises(JobAssignmentError):
                    sess.start()
            self.assertFalse(sess.job_assigned)
            self.assertFalse(sess.tree_termination_reliable)
            self.assertEqual(sess.state, "closed")
            if sess.pid is not None:
                self.assertFalse(is_pid_alive(sess.pid))
        finally:
            client.close()

    def test_10_pipe_close_during_simultaneous_read_and_write(self) -> None:
        # Stress closing PipeConnection concurrently while one thread reads and another writes.
        server_conns: list[PipeConnection] = []
        srv_lock = threading.Lock()

        def echo_sink_handler(c: PipeConnection) -> None:
            with srv_lock:
                server_conns.append(c)
            try:
                while c.recv_json() is not None:
                    pass
            except Exception:
                pass

        test_pipe = rf"\\.\pipe\aether-ipc-race-{uuid.uuid4().hex[:10]}"
        srv = SecureNamedPipeServer(test_pipe, echo_sink_handler)
        srv.start()
        try:
            for _ in range(10):
                conn = connect_named_pipe(test_pipe)
                errors: list[BaseException] = []
                read_started = threading.Event()
                write_started = threading.Event()

                def reader_worker() -> None:
                    read_started.set()
                    try:
                        while conn.recv_json() is not None:
                            pass
                    except BaseException as exc:
                        errors.append(exc)

                def writer_worker() -> None:
                    write_started.set()
                    try:
                        for idx in range(500):
                            conn.send_json({"id": idx, "op": "ping", "pad": "X" * 2048})
                    except EOFError:
                        pass
                    except BaseException as exc:
                        errors.append(exc)

                rt = threading.Thread(target=reader_worker, daemon=True)
                wt = threading.Thread(target=writer_worker, daemon=True)
                rt.start()
                wt.start()
                read_started.wait(timeout=1.0)
                write_started.wait(timeout=1.0)
                time.sleep(0.002)
                conn.close()
                rt.join(timeout=2.0)
                wt.join(timeout=2.0)

                self.assertFalse(rt.is_alive(), "reader thread hung after close()")
                self.assertFalse(wt.is_alive(), "writer thread hung after close()")
                self.assertEqual(errors, [], f"unexpected errors during concurrent close: {errors}")
                self.assertEqual(conn._active_ops, 0)
                self.assertIsNone(conn._handle)
                self.assertIsNone(conn._read_event)
                self.assertIsNone(conn._write_event)
                self.assertIsNone(conn._close_event)
        finally:
            srv.stop()

    def test_11_attach_during_continuous_output_preserves_order_and_cursors(self) -> None:
        c1 = RpcClient(self.pipe_name)
        c2 = RpcClient(self.pipe_name)
        try:
            created = c1.call("create_session", profile_id="poc-echo")
            self.assertTrue(created["ok"])
            sid = created["result"]["session_id"]

            # Trigger continuous live stream of 100 lines spaced 5ms apart (~0.5s+ stream).
            c1.call(
                "input",
                session_id=sid,
                data_b64=base64.b64encode(b"STREAM 100 5\r\n").decode("ascii"),
            )
            time.sleep(0.15)  # Attach squarely in the middle of active streaming!

            att = c2.call("attach", session_id=sid, since_seq=0)
            self.assertTrue(att["ok"])
            res = att["result"]
            self.assertTrue(res["attached"])

            # Wait until stream finishes on c2.
            c2.wait_output_contains("STREAM_DONE", timeout=6.0, session_id=sid)

            # 1. Verify attach response arrived strictly BEFORE every live output event on c2.
            with c2._cond:
                raw_snapshot = list(c2.raw_messages)
                events_snapshot = [e for e in c2.events if e.get("session_id") == sid and e.get("event") == "output"]

            attach_idx = next(i for i, m in enumerate(raw_snapshot) if m.get("id") == att["id"])
            first_ev_idx = next(
                (i for i, m in enumerate(raw_snapshot) if m.get("type") == "event" and m.get("session_id") == sid),
                None,
            )
            if first_ev_idx is not None:
                self.assertLess(attach_idx, first_ev_idx, "live output event arrived before attach response!")

            # 2. Verify contiguous cursor progression: replay next_seq == first live event seq, no gaps/dups.
            cursor = res["next_seq"]
            chunks = [base64.b64decode(res["replay_b64"])]
            for ev in events_snapshot:
                self.assertEqual(ev["seq"], cursor, f"cursor gap/overlap: expected {cursor}, got {ev['seq']}")
                raw_chunk = base64.b64decode(ev["data_b64"])
                self.assertEqual(ev["next_seq"], ev["seq"] + len(raw_chunk))
                cursor = ev["next_seq"]
                chunks.append(raw_chunk)

            full_text = b"".join(chunks).decode("utf-8", errors="replace")
            for i in range(100):
                tag = f"STREAM_SEQ_{i:04d}"
                self.assertEqual(full_text.count(tag), 1, f"missing or duplicated {tag}")
            self.assertIn("STREAM_DONE", full_text)

            c1.call("close_session", session_id=sid)
        finally:
            c2.close()
            c1.close()

    def test_12_agent_shutdown_with_multiple_active_sessions(self) -> None:
        client = RpcClient(self.pipe_name)
        pids: list[int] = []
        descendants: list[int] = []
        try:
            s1 = client.call("create_session", profile_id="poc-echo")["result"]
            s2 = client.call("create_session", profile_id="poc-echo")["result"]
            s3 = client.call("create_session", profile_id="poc-cmd")["result"]
            pids.extend([s1["pid"], s2["pid"], s3["pid"]])
            for s in (s1, s2, s3):
                client.call("attach", session_id=s["session_id"], since_seq=0)
            client.call(
                "input",
                session_id=s3["session_id"],
                data_b64=base64.b64encode(b"ping -n 30 127.0.0.1 >nul\r\n").decode("ascii"),
            )
            time.sleep(0.4)
            descendants.extend(child_pids_of(s3["pid"]))
            for p in pids + descendants:
                self.assertTrue(is_pid_alive(p))

            # Shut down agent while all 3 sessions and subscriber are active.
            self.agent.stop()
            time.sleep(0.25)

            for p in pids + descendants:
                self.assertFalse(is_pid_alive(p), f"PID {p} survived agent.stop()")
            self.assertEqual(len(self.agent._sessions), 0)
            self.assertEqual(len(self.agent._closed_sessions), 0)
        finally:
            client.close()

    def test_13_repeated_create_close_cycles_bounded_retention(self) -> None:
        client = RpcClient(self.pipe_name)
        seen_sids: list[str] = []
        seen_pids: list[int] = []
        try:
            for i in range(20):
                created = client.call("create_session", profile_id="poc-echo")
                self.assertTrue(created["ok"], f"cycle {i} failed: {created}")
                sid = created["result"]["session_id"]
                pid = created["result"]["pid"]
                seen_sids.append(sid)
                seen_pids.append(pid)

                closed = client.call("close_session", session_id=sid)
                self.assertTrue(closed["ok"])
                self.assertEqual(closed["result"]["session"]["state"], "closed")

            self.assertEqual(len(self.agent._sessions), 0)
            self.assertEqual(len(self.agent._closed_sessions), self.agent.max_retained_closed)

            # Active list empty; include_closed returns bounded 8 most recent closed sessions.
            active_list = client.call("list_sessions")["result"]["sessions"]
            self.assertEqual(active_list, [])
            with_closed = client.call("list_sessions", include_closed=True)["result"]["sessions"]
            self.assertEqual(len(with_closed), self.agent.max_retained_closed)

            # Most recent closed session is queryable; oldest evicted one returns session_not_found.
            recent_snap = client.call("get_session", session_id=seen_sids[-1])
            self.assertTrue(recent_snap["ok"])
            self.assertEqual(recent_snap["result"]["state"], "closed")

            evicted_snap = client.call("get_session", session_id=seen_sids[0])
            self.assertFalse(evicted_snap["ok"])
            self.assertEqual(evicted_snap["error"], "session_not_found")

            time.sleep(0.2)
            for pid in seen_pids:
                self.assertFalse(is_pid_alive(pid))
        finally:
            client.close()

    def test_14_invalid_messages_and_protocol_limits(self) -> None:
        client = RpcClient(self.pipe_name)
        try:
            # Non-dict JSON root values
            for non_dict in ([1, 2, 3], "hello", 42, None, True):
                r = client.send_raw_json_obj(non_dict)
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"], "invalid_request_object")

            # Invalid id type (bool, list)
            self.assertEqual(client.send_raw_json_obj({"id": True, "op": "ping"})["error"], "invalid_request_id")
            self.assertEqual(client.send_raw_json_obj({"id": [1], "op": "ping"})["error"], "invalid_request_id")

            # Unknown / missing op / unexpected extra fields
            self.assertEqual(client.send_raw_json_obj({"id": "a", "op": 123})["error"], "missing_op")
            self.assertEqual(client.call("bogus_op")["error"], "unknown_op")
            self.assertIn("unexpected_fields", client.call("ping", extra=1)["error"])

            # Bool rejected as integer & out-of-bounds dimensions/buffer
            self.assertEqual(
                client.call("create_session", profile_id="poc-echo", cols=True)["error"],
                "invalid_dimensions",
            )
            self.assertEqual(
                client.call("create_session", profile_id="poc-echo", rows=9999)["error"],
                "invalid_dimensions",
            )
            self.assertEqual(
                client.call("create_session", profile_id="poc-echo", buffer_bytes=16)["error"],
                "invalid_buffer_bytes",
            )

            # Nested forbidden command key rejected
            self.assertEqual(
                client.send_raw_json_obj({"id": "n1", "op": "ping", "nested": {"cmd": "calc"}})["error"],
                "forbidden_arbitrary_execution_fields",
            )

            # Invalid session_id / since_seq / base64 / oversized input
            created = client.call("create_session", profile_id="poc-echo")
            sid = created["result"]["session_id"]
            self.assertEqual(client.call("attach", session_id=123)["error"], "invalid_session_id")
            self.assertEqual(client.call("attach", session_id=sid, since_seq=True)["error"], "invalid_since_seq")
            self.assertEqual(client.call("attach", session_id=sid, since_seq=-5)["error"], "invalid_since_seq")
            self.assertEqual(client.call("input", session_id=sid, data_b64="!!!bad!!!")["error"], "invalid_data_b64")
            too_big = base64.b64encode(b"A" * (MAX_INPUT_BYTES + 1)).decode("ascii")
            self.assertIn(
                client.call("input", session_id=sid, data_b64=too_big)["error"],
                {"invalid_data_b64", "input_exceeds_limit"},
            )
            client.call("close_session", session_id=sid)

            # Oversized raw frame > MAX_FRAME_BYTES rejected on raw pipe without harming agent
            oversized_conn = connect_named_pipe(self.pipe_name)
            try:
                send_raw_pipe_bytes(oversized_conn, b"{" + (b"A" * (MAX_FRAME_BYTES + 32)) + b"\n")
                resp = oversized_conn.recv_json()
                self.assertIsNotNone(resp)
                self.assertFalse(resp["ok"])
                self.assertIn("invalid_frame", resp["error"])
            finally:
                oversized_conn.close()

            # Agent remains completely healthy
            self.assertTrue(client.call("ping")["ok"])
        finally:
            client.close()

    def test_15_zero_orphan_processes_after_failure_scenarios(self) -> None:
        tracked_pids: list[int] = []

        # Failure 1: Job assignment failure during startup
        def fail_assign(_job, _proc):
            ctypes.set_last_error(ERROR_ACCESS_DENIED)
            return 0

        client = RpcClient(self.pipe_name)
        try:
            with mock.patch.object(conpty_mod.kernel32, "AssignProcessToJobObject", side_effect=fail_assign):
                r1 = client.call("create_session", profile_id="poc-echo")
                self.assertFalse(r1["ok"])

            # Failure 2: Child crashes with exit code 42
            r2 = client.call("create_session", profile_id="poc-crash")
            self.assertTrue(r2["ok"])
            tracked_pids.append(r2["result"]["pid"])
            client.call("attach", session_id=r2["result"]["session_id"], since_seq=0)
            client.wait_exit(r2["result"]["session_id"], timeout=5.0)

            # Failure 3: cmd.exe spawns descendant ping, then client disconnects abruptly & agent stops
            r3 = client.call("create_session", profile_id="poc-cmd")
            self.assertTrue(r3["ok"])
            cmd_pid = r3["result"]["pid"]
            tracked_pids.append(cmd_pid)
            client.call("attach", session_id=r3["result"]["session_id"], since_seq=0)
            client.call(
                "input",
                session_id=r3["result"]["session_id"],
                data_b64=base64.b64encode(b"ping -n 30 127.0.0.1 >nul\r\n").decode("ascii"),
            )
            time.sleep(0.4)
            tracked_pids.extend(child_pids_of(cmd_pid))
        finally:
            client.close()  # Abrupt disconnect without close_session

        self.agent.stop()
        time.sleep(0.25)

        for pid in tracked_pids:
            self.assertFalse(is_pid_alive(pid), f"Orphan PID {pid} survived failure cleanup")
        self.assertEqual(len(self.agent._sessions), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
