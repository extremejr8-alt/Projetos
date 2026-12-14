import sys
sys.path.insert(0, '.')
import aether_host.ipc_server

import uuid
import threading
import time
from aether_host.win32 import kernel32, INVALID_HANDLE_VALUE, GENERIC_READ, GENERIC_WRITE, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, ERROR_PIPE_BUSY, OVERLAPPED
from aether_host.ipc_server import SecureNamedPipeServer, MessageType, VERSION, connect_named_pipe, PipeConnection, ERROR_PIPE_CONNECTED, ERROR_IO_PENDING, ERROR_OPERATION_ABORTED

pipe_name = r"\\.\pipe\aether-test-" + uuid.uuid4().hex[:10]

server_ready = threading.Event()
handler_started = threading.Event()

original_accept_loop = SecureNamedPipeServer._accept_loop
def debug_accept_loop(self):
    print('>>> ACCEPT LOOP STARTED', flush=True)
    return original_accept_loop(self)

SecureNamedPipeServer._accept_loop = debug_accept_loop

original_create_instance = SecureNamedPipeServer._create_instance
def debug_create_instance(self):
    print('>>> _create_instance CALLED', flush=True)
    h = original_create_instance(self)
    print(f'>>> _create_instance RETURNED handle={h}', flush=True)
    return h

SecureNamedPipeServer._create_instance = debug_create_instance

original_run_conn = SecureNamedPipeServer._run_conn
def debug_run_conn(self, conn):
    print(f'>>> _run_conn CALLED with handle={conn._handle}', flush=True)
    return original_run_conn(self, conn)

SecureNamedPipeServer._run_conn = debug_run_conn

def handler(conn):
    print(f'>>> HANDLER CALLED with handle={conn._handle}', flush=True)
    handler_started.set()
    print('Handler: calling recv_frame...', flush=True)
    try:
        result = conn.recv_frame()
        print(f'Handler recv: {result}', flush=True)
        if result is None:
            print('Handler: EOF', flush=True)
    except Exception as e:
        print(f'Handler recv_frame error: {e}', flush=True)

server = SecureNamedPipeServer(pipe_name, handler)
server.start(timeout=2.0)
print('Server start() returned', flush=True)

print('Testing connect_named_pipe...')
client_conn = connect_named_pipe(pipe_name)
print(f'Client connected: handle={client_conn._handle}', flush=True)

print('Waiting for handler...')
handler_started.wait(timeout=5.0)
print('Handler started event set', flush=True)

time.sleep(0.5)

print('Sending HELLO...', flush=True)
try:
    client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
    print('HELLO sent', flush=True)
except Exception as e:
    print(f'send_frame error: {e}', flush=True)
    import traceback
    traceback.print_exc()

time.sleep(1.0)

print('Receiving response...')
result = client_conn.recv_frame()
print(f'Client recv: {result}', flush=True)

client_conn.close()
server.stop()