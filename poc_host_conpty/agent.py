"""Isolated Stage 3 PoC Host Agent running in the interactive user session.

Exposes only bounded ConPTY terminal PoC operations over an ACL/SID-protected
local Windows Named Pipe. Strictly rejects arbitrary commands/paths/arguments,
enforces strict protocol schemas, orders attach+replay+live events via per-client
FIFO queues, and bounds retained closed session metadata.
"""

from __future__ import annotations

import base64
import binascii
from collections import OrderedDict
import os
import queue
import sys
import threading
import time
import uuid
from typing import Any

from .conpty import AllowedProfile, ConPtySession, build_poc_allowlist
from .ipc import (
    PipeConnection,
    SecureNamedPipeServer,
    get_current_user_sid_str,
    get_current_windows_session_id,
)

FORBIDDEN_COMMAND_KEYS = {"command", "cmd", "exe", "executable", "path", "args", "shell"}

MAX_INPUT_BYTES = 65536
MAX_B64_CHARS = ((MAX_INPUT_BYTES + 2) // 3) * 4
MAX_SUBSCRIBER_QUEUE = 1024

OP_ALLOWED_KEYS: dict[str, set[str]] = {
    "ping": {"id", "op"},
    "list_sessions": {"id", "op", "include_closed"},
    "get_session": {"id", "op", "session_id"},
    "create_session": {"id", "op", "profile_id", "cols", "rows", "buffer_bytes"},
    "attach": {"id", "op", "session_id", "since_seq"},
    "detach": {"id", "op", "session_id"},
    "input": {"id", "op", "session_id", "data_b64"},
    "resize": {"id", "op", "session_id", "cols", "rows"},
    "close_session": {"id", "op", "session_id"},
}


def _contains_forbidden_keys(obj: Any) -> bool:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and k.lower() in FORBIDDEN_COMMAND_KEYS:
                return True
            if _contains_forbidden_keys(v):
                return True
    elif isinstance(obj, list):
        for item in obj:
            if _contains_forbidden_keys(item):
                return True
    return False


def _strict_int(val: Any, min_val: int, max_val: int) -> int | None:
    if isinstance(val, bool) or not isinstance(val, int):
        return None
    if val < min_val or val > max_val:
        return None
    return val


def _strict_str(val: Any, min_len: int = 1, max_len: int = 128) -> str | None:
    if not isinstance(val, str):
        return None
    if not (min_len <= len(val) <= max_len):
        return None
    return val


class _ClientChannel:
    """Single-writer ordered outbound queue for one PipeConnection."""

    def __init__(self, conn: PipeConnection) -> None:
        self.conn = conn
        self._queue: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=MAX_SUBSCRIBER_QUEUE)
        self._closed = False
        self._lock = threading.Lock()
        self._writer = threading.Thread(
            target=self._writer_loop,
            name="aether-ipc-writer",
            daemon=True,
        )
        self._writer.start()

    def enqueue(self, msg: dict[str, Any]) -> bool:
        with self._lock:
            if self._closed:
                return False
            try:
                self._queue.put_nowait(msg)
                return True
            except queue.Full:
                self._closed = True
                self.conn.close()
                return False

    def _writer_loop(self) -> None:
        try:
            while True:
                item = self._queue.get()
                if item is None:
                    break
                try:
                    self.conn.send_json(item)
                except Exception:
                    break
        finally:
            with self._lock:
                self._closed = True
            self.conn.close()

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                try:
                    self._queue.put_nowait(None)
                except queue.Full:
                    pass
        if self._writer.is_alive() and threading.current_thread() is not self._writer:
            self._writer.join(timeout=2.0)


class PocHostAgent:
    """User-session PoC agent managing allowlisted ConPTY sessions and local IPC."""

    def __init__(
        self,
        pipe_name: str | None = None,
        allowlist: dict[str, AllowedProfile] | None = None,
        default_buffer_bytes: int = 65536,
        max_active_sessions: int = 16,
        max_retained_closed: int = 16,
    ) -> None:
        self.pipe_name = pipe_name or rf"\\.\pipe\aether-host-poc-{uuid.uuid4().hex[:12]}"
        self.allowlist = allowlist or build_poc_allowlist(sys.executable, os.getcwd())
        self.default_buffer_bytes = default_buffer_bytes
        self.max_active_sessions = max_active_sessions
        self.max_retained_closed = max_retained_closed
        self.owner_sid = get_current_user_sid_str()
        self.windows_session_id = get_current_windows_session_id()

        self._sessions: dict[str, ConPtySession] = {}
        self._closed_sessions: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._subscribers: dict[str, set[_ClientChannel]] = {}
        self._clients: dict[PipeConnection, _ClientChannel] = {}
        self._lock = threading.RLock()
        self._stopping = False
        self._server = SecureNamedPipeServer(self.pipe_name, self._handle_client)

    def start(self) -> None:
        self._stopping = False
        self._server.start()

    def stop(self) -> None:
        with self._lock:
            self._stopping = True
            clients = list(self._clients.values())
            self._clients.clear()
            self._subscribers.clear()
            sessions = list(self._sessions.values())
            self._sessions.clear()
            self._closed_sessions.clear()

        for ch in clients:
            ch.close()
        self._server.stop()
        for sess in sessions:
            sess.close()
            sess.buffer.clear()

    def _archive_closed_session_locked(self, session_id: str, final_snap: dict[str, Any]) -> None:
        final_snap["closed_at"] = time.time()
        self._closed_sessions[session_id] = final_snap
        self._closed_sessions.move_to_end(session_id)
        while len(self._closed_sessions) > self.max_retained_closed:
            self._closed_sessions.popitem(last=False)

    def _prune_unattached_exited_locked(self) -> None:
        candidates = [
            sid
            for sid, sess in self._sessions.items()
            if sess.state == "exited" and not self._subscribers.get(sid)
        ]
        for sid in candidates:
            sess = self._sessions.pop(sid)
            self._subscribers.pop(sid, None)
            sess.close()
            snap = sess.snapshot()
            sess.buffer.clear()
            self._archive_closed_session_locked(sid, snap)

    def _on_session_output(self, session_id: str, start_seq: int, chunk: bytes) -> None:
        with self._lock:
            subs = list(self._subscribers.get(session_id, ()))
        if not subs:
            return
        event = {
            "type": "event",
            "event": "output",
            "session_id": session_id,
            "seq": start_seq,
            "next_seq": start_seq + len(chunk),
            "data_b64": base64.b64encode(chunk).decode("ascii"),
        }
        for ch in subs:
            if not ch.enqueue(event):
                self._remove_subscriber(ch)

    def _on_session_exit(self, session_id: str, exit_code: int | None) -> None:
        with self._lock:
            subs = list(self._subscribers.get(session_id, ()))
        if not subs:
            return
        event = {
            "type": "event",
            "event": "exit",
            "session_id": session_id,
            "exit_code": exit_code,
        }
        for ch in subs:
            if not ch.enqueue(event):
                self._remove_subscriber(ch)

    def _remove_subscriber(self, ch: _ClientChannel) -> None:
        with self._lock:
            for subs in self._subscribers.values():
                subs.discard(ch)

    def _handle_client(self, conn: PipeConnection) -> None:
        ch = _ClientChannel(conn)
        with self._lock:
            self._clients[conn] = ch
        try:
            while True:
                try:
                    ok, req = conn.recv_message()
                except Exception as exc:
                    ch.enqueue({"type": "response", "id": None, "ok": False, "error": f"invalid_frame: {exc}"})
                    break
                if not ok:
                    break
                resp = self._dispatch(ch, req)
                if resp is not None:
                    if not ch.enqueue(resp):
                        break
        finally:
            self._remove_subscriber(ch)
            with self._lock:
                self._clients.pop(conn, None)
            ch.close()

    def _dispatch(self, ch: _ClientChannel, req: Any) -> dict[str, Any] | None:
        if not isinstance(req, dict):
            return {"type": "response", "id": None, "ok": False, "error": "invalid_request_object"}

        raw_id = req.get("id")
        if raw_id is not None:
            if isinstance(raw_id, bool) or not isinstance(raw_id, (str, int)):
                return {"type": "response", "id": None, "ok": False, "error": "invalid_request_id"}
            if isinstance(raw_id, str) and len(raw_id) > 128:
                return {"type": "response", "id": None, "ok": False, "error": "invalid_request_id"}
        req_id = raw_id

        if _contains_forbidden_keys(req):
            return {
                "type": "response",
                "id": req_id,
                "ok": False,
                "error": "forbidden_arbitrary_execution_fields",
            }

        op = req.get("op")
        if not isinstance(op, str) or not op:
            return {"type": "response", "id": req_id, "ok": False, "error": "missing_op"}

        allowed_keys = OP_ALLOWED_KEYS.get(op)
        if allowed_keys is None:
            return {"type": "response", "id": req_id, "ok": False, "error": "unknown_op"}

        extra_keys = set(req.keys()) - allowed_keys
        if extra_keys:
            return {
                "type": "response",
                "id": req_id,
                "ok": False,
                "error": f"unexpected_fields: {','.join(sorted(extra_keys))}",
            }

        try:
            if op == "ping":
                return {
                    "type": "response",
                    "id": req_id,
                    "ok": True,
                    "result": {
                        "status": "ready",
                        "pid": os.getpid(),
                        "windows_session_id": self.windows_session_id,
                        "owner_sid": self.owner_sid,
                        "allowlisted_profiles": sorted(self.allowlist.keys()),
                    },
                }

            if op == "create_session":
                profile_id = _strict_str(req.get("profile_id"), 1, 64)
                if profile_id is None or profile_id not in self.allowlist:
                    return {
                        "type": "response",
                        "id": req_id,
                        "ok": False,
                        "error": "unknown_or_disallowed_profile",
                    }
                cols = _strict_int(req.get("cols", 100), 10, 500)
                rows = _strict_int(req.get("rows", 30), 5, 200)
                if cols is None or rows is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_dimensions"}
                buf_bytes = _strict_int(req.get("buffer_bytes", self.default_buffer_bytes), 256, 1024 * 1024)
                if buf_bytes is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_buffer_bytes"}

                with self._lock:
                    if self._stopping:
                        return {"type": "response", "id": req_id, "ok": False, "error": "agent_stopping"}
                    if len(self._sessions) >= self.max_active_sessions:
                        self._prune_unattached_exited_locked()
                    if len(self._sessions) >= self.max_active_sessions:
                        return {"type": "response", "id": req_id, "ok": False, "error": "too_many_active_sessions"}

                sess = ConPtySession(
                    profile=self.allowlist[profile_id],
                    cols=cols,
                    rows=rows,
                    buffer_bytes=buf_bytes,
                    on_output=self._on_session_output,
                    on_exit=self._on_session_exit,
                )
                sess.start()
                with self._lock:
                    if self._stopping:
                        sess.close(force_kill=True)
                        return {"type": "response", "id": req_id, "ok": False, "error": "agent_stopping"}
                    self._sessions[sess.session_id] = sess
                    self._subscribers[sess.session_id] = set()
                return {"type": "response", "id": req_id, "ok": True, "result": sess.snapshot()}

            if op == "list_sessions":
                include_closed = req.get("include_closed", False)
                if not isinstance(include_closed, bool):
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_include_closed"}
                with self._lock:
                    items = [s.snapshot() for s in self._sessions.values()]
                    if include_closed:
                        items.extend(dict(s) for s in self._closed_sessions.values())
                return {"type": "response", "id": req_id, "ok": True, "result": {"sessions": items}}

            if op == "get_session":
                session_id = _strict_str(req.get("session_id"), 1, 128)
                if session_id is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_session_id"}
                with self._lock:
                    sess = self._sessions.get(session_id)
                    if sess is not None:
                        snap = sess.snapshot()
                    else:
                        snap = self._closed_sessions.get(session_id)
                if snap is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "session_not_found"}
                return {"type": "response", "id": req_id, "ok": True, "result": dict(snap)}

            if op == "attach":
                session_id = _strict_str(req.get("session_id"), 1, 128)
                if session_id is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_session_id"}
                since_seq = _strict_int(req.get("since_seq", 0), 0, 2**63 - 1)
                if since_seq is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_since_seq"}

                with self._lock:
                    sess = self._sessions.get(session_id)
                    if sess is None:
                        err = "session_closed" if session_id in self._closed_sessions else "session_not_found"
                        return {"type": "response", "id": req_id, "ok": False, "error": err}

                # Hold stream_lock across read_since + enqueue + subscribe so attach response
                # strictly precedes every live event with seq >= next_seq (zero inversion/duplication).
                with sess.stream_lock:
                    with self._lock:
                        if session_id not in self._sessions:
                            return {"type": "response", "id": req_id, "ok": False, "error": "session_closed"}
                        replay, next_seq, truncated = sess.buffer.read_since(since_seq)
                        snap = sess.snapshot()
                        replay_start_seq = snap["base_seq"] if truncated else min(since_seq, next_seq)
                        resp = {
                            "type": "response",
                            "id": req_id,
                            "ok": True,
                            "result": {
                                "attached": True,
                                "session": snap,
                                "replay_b64": base64.b64encode(replay).decode("ascii"),
                                "since_seq": since_seq,
                                "replay_start_seq": replay_start_seq,
                                "next_seq": next_seq,
                                "truncated": truncated,
                            },
                        }
                        if not ch.enqueue(resp):
                            return None
                        if sess.state in ("starting", "running"):
                            self._subscribers.setdefault(session_id, set()).add(ch)
                return None

            if op == "detach":
                session_id = _strict_str(req.get("session_id"), 1, 128)
                if session_id is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_session_id"}
                with self._lock:
                    if session_id not in self._sessions:
                        return {"type": "response", "id": req_id, "ok": False, "error": "session_not_found"}
                    self._subscribers.get(session_id, set()).discard(ch)
                return {"type": "response", "id": req_id, "ok": True, "result": {"detached": True}}

            if op == "input":
                session_id = _strict_str(req.get("session_id"), 1, 128)
                if session_id is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_session_id"}
                data_b64 = _strict_str(req.get("data_b64"), 1, MAX_B64_CHARS)
                if data_b64 is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_data_b64"}
                try:
                    data = base64.b64decode(data_b64.encode("ascii"), validate=True)
                except (UnicodeEncodeError, binascii.Error):
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_data_b64"}
                if len(data) > MAX_INPUT_BYTES:
                    return {"type": "response", "id": req_id, "ok": False, "error": "input_exceeds_limit"}
                with self._lock:
                    sess = self._sessions.get(session_id)
                if not sess:
                    return {"type": "response", "id": req_id, "ok": False, "error": "session_not_found"}
                written = sess.write_input(data)
                return {"type": "response", "id": req_id, "ok": True, "result": {"written": written}}

            if op == "resize":
                session_id = _strict_str(req.get("session_id"), 1, 128)
                if session_id is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_session_id"}
                cols = _strict_int(req.get("cols"), 10, 500)
                rows = _strict_int(req.get("rows"), 5, 200)
                if cols is None or rows is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_dimensions"}
                with self._lock:
                    sess = self._sessions.get(session_id)
                if not sess:
                    return {"type": "response", "id": req_id, "ok": False, "error": "session_not_found"}
                sess.resize(cols, rows)
                return {"type": "response", "id": req_id, "ok": True, "result": {"cols": cols, "rows": rows}}

            if op == "close_session":
                session_id = _strict_str(req.get("session_id"), 1, 128)
                if session_id is None:
                    return {"type": "response", "id": req_id, "ok": False, "error": "invalid_session_id"}
                with self._lock:
                    sess = self._sessions.pop(session_id, None)
                    if not sess:
                        err = "session_closed" if session_id in self._closed_sessions else "session_not_found"
                        return {"type": "response", "id": req_id, "ok": False, "error": err}
                    self._subscribers.pop(session_id, None)
                exit_code = sess.close()
                final_snap = sess.snapshot()
                sess.buffer.clear()
                with self._lock:
                    self._archive_closed_session_locked(session_id, final_snap)
                return {
                    "type": "response",
                    "id": req_id,
                    "ok": True,
                    "result": {"closed": True, "exit_code": exit_code, "session": final_snap},
                }

            return {"type": "response", "id": req_id, "ok": False, "error": "unknown_op"}
        except Exception as exc:
            return {"type": "response", "id": req_id, "ok": False, "error": str(exc)}
