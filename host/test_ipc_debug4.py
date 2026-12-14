import sys
import threading
import uuid
import time
sys.path.insert(0, '.')
from aether_host.ipc_server import SecureNamedPipeServer, connect_named_pipe, MessageType, VERSION, FrameHeader, encode_frame, decode_frame
from aether_host.win32 import kernel32, ERROR_IO_PENDING, ERROR_PIPE_CONNECTED, WAIT_OBJECT_0, INFINITE, OVERLAPPED, wintypes

pipe_name = r'\\.\pipe\aether-test-' + uuid.uuid4().hex[:10]
print('Pipe name:', repr(pipe_name))

received = []
handler_started = threading.Event()
def handler(conn):
    print('Handler started', flush=True)
    handler_started.set()
    try:
        while True:
            print('Handler: waiting for recv_frame', flush=True)
            result = conn.recv_frame()
            print('Handler: recv_frame returned', result, flush=True)
            if result is None:
                print('Handler: EOF', flush=True)
                break
            received.append(result)
            header, payload = result
            print('Handler: got msg_type=', header.msg_type, flush=True)
            if header.msg_type == MessageType.HELLO:
                print('Handler: sending HELLO_ACK', flush=True)
                conn.send_frame(MessageType.HELLO_ACK, header.request_id, {'protocol_version': VERSION})
                print('Handler: sent HELLO_ACK', flush=True)
                break
    except Exception as e:
        print('Handler exception:', e, flush=True)
        import traceback
        traceback.print_exc()

# Monkey-patch _accept_loop with detailed debugging
original_accept_loop = SecureNamedPipeServer._accept_loop
def debug_accept_loop(self):
    print('DEBUG: _accept_loop started', flush=True)
    try:
        pending_handle = self._create_instance()
        print(f'DEBUG: initial pending_handle={pending_handle}', flush=True)
    except BaseException as exc:
        self._startup_error = exc
        self._ready_event.set()
        return
    self._ready_event.set()

    connect_event = kernel32.CreateEventW(None, True, False, None)
    try:
        iteration = 0
        while not self._stop_event_py.is_set():
            iteration += 1
            print(f'DEBUG: Loop iteration {iteration}', flush=True)
            h = pending_handle if pending_handle is not None else self._create_instance()
            pending_handle = None
            print(f'DEBUG: Using handle h={h}, pending_handle now={pending_handle}', flush=True)

            kernel32.ResetEvent(connect_event)
            ov = OVERLAPPED()
            ov.hEvent = connect_event
            ok = kernel32.ConnectNamedPipe(h, ctypes.byref(ov))
            err = ctypes.get_last_error()
            print(f'DEBUG: ConnectNamedPipe ok={ok}, err={err}', flush=True)

            if not ok:
                if err == ERROR_IO_PENDING:
                    print('DEBUG: ERROR_IO_PENDING - waiting...', flush=True)
                    stop_ev = self._stop_win_event
                    if not stop_ev:
                        kernel32.CloseHandle(h)
                        break
                    handles = (wintypes.HANDLE * 2)(connect_event, stop_ev)
                    wait_res = kernel32.WaitForMultipleObjects(2, handles, False, INFINITE)
                    print(f'DEBUG: WaitForMultipleObjects returned {wait_res}', flush=True)
                    if wait_res != WAIT_OBJECT_0:
                        print(f'DEBUG: wait_res != WAIT_OBJECT_0, canceling and breaking', flush=True)
                        PipeConnection._cancel_and_drain(h, ov)
                        kernel32.CloseHandle(h)
                        break
                    dummy = wintypes.DWORD(0)
                    if not kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(dummy), False):
                        print(f'DEBUG: GetOverlappedResult failed, continuing', flush=True)
                        kernel32.CloseHandle(h)
                        continue
                    print(f'DEBUG: GetOverlappedResult succeeded', flush=True)
                elif err == ERROR_PIPE_CONNECTED:
                    print('DEBUG: ERROR_PIPE_CONNECTED (sync success)', flush=True)
                    pass
                else:
                    print(f'DEBUG: Other error {err}, closing and continuing', flush=True)
                    kernel32.CloseHandle(h)
                    if err == 995:  # ERROR_OPERATION_ABORTED
                        break
                    continue

            if self._stop_event_py.is_set():
                print('DEBUG: stop_event set, closing and breaking', flush=True)
                kernel32.CloseHandle(h)
                break

            print('DEBUG: Connection established, pre-creating next instance', flush=True)
            if not self._stop_event_py.is_set():
                try:
                    pending_handle = self._create_instance()
                    print(f'DEBUG: Created next pending_handle={pending_handle}', flush=True)
                except BaseException:
                    pending_handle = None

            print('DEBUG: Creating PipeConnection and starting handler thread', flush=True)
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
            print('DEBUG: Handler thread started', flush=True)
    finally:
        print('DEBUG: _accept_loop exiting', flush=True)
        if pending_handle is not None:
            kernel32.CloseHandle(pending_handle)
        kernel32.CloseHandle(connect_event)

import ctypes
SecureNamedPipeServer._accept_loop = debug_accept_loop

server = SecureNamedPipeServer(pipe_name, handler)
server.start(timeout=2.0)

print('Server started, waiting for handler to be ready...', flush=True)
handler_started.wait(timeout=3.0)
print('Handler ready event:', handler_started.is_set(), flush=True)

time.sleep(0.5)

client = connect_named_pipe(pipe_name)
print('Client connected', flush=True)

print('Client: sending HELLO', flush=True)
client.send_frame(MessageType.HELLO, 1, {'protocol_version': VERSION})
print('Client: sent HELLO', flush=True)

print('Client: waiting for response', flush=True)
result = client.recv_frame()
print('Received:', result, flush=True)

client.close()
server.stop()
print('Done', flush=True)