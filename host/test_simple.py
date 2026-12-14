import sys
import threading
import uuid
import time
import ctypes
sys.path.insert(0, '.')
from aether_host.ipc_server import SecureNamedPipeServer, connect_named_pipe, MessageType, VERSION, FrameHeader, encode_frame, decode_frame, PipeConnection
from aether_host.win32 import kernel32, INVALID_HANDLE_VALUE, GENERIC_READ, GENERIC_WRITE, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, OVERLAPPED, wintypes, ERROR_IO_PENDING, WAIT_OBJECT_0, INFINITE, ERROR_PIPE_CONNECTED, FILE_FLAG_FIRST_PIPE_INSTANCE

pipe_name = r'\\.\pipe\aether-test-' + uuid.uuid4().hex[:10]
print('Pipe name:', repr(pipe_name))

received = []
def handler(conn):
    print('[handler] Started', flush=True)
    try:
        while True:
            print('[handler] Calling recv_frame', flush=True)
            result = conn.recv_frame()
            print(f'[handler] recv_frame returned: {result}', flush=True)
            if result is None:
                print('[handler] EOF', flush=True)
                break
            received.append(result)
            header, payload = result
            print(f'[handler] Got: type={header.msg_type}, request_id={header.request_id}, payload={payload}', flush=True)
            if header.msg_type == MessageType.HELLO:
                # Send ACK
                print('[handler] Sending HELLO_ACK', flush=True)
                conn.send_frame(MessageType.HELLO_ACK, header.request_id, {"protocol_version": VERSION})
                print('[handler] Sent HELLO_ACK', flush=True)
            elif header.msg_type == MessageType.PING:
                print('[handler] Sending PONG', flush=True)
                conn.send_frame(MessageType.PONG, header.request_id, {})
                print('[handler] Sent PONG', flush=True)
    except Exception as e:
        print(f'[handler] Error: {e}', flush=True)
        import traceback
        traceback.print_exc()

# Test using SecureNamedPipeServer class directly - with debug prints
import aether_host.ipc_server as ipc_module

# Patch _accept_loop to add debug
original_accept_loop = ipc_module.SecureNamedPipeServer._accept_loop
def debug_accept_loop(self):
    print(f'[_accept_loop] Starting', flush=True)
    try:
        original_accept_loop(self)
    except Exception as e:
        print(f'[_accept_loop] Exception: {e}', flush=True)
        import traceback
        traceback.print_exc()
        raise
    finally:
        print(f'[_accept_loop] Exiting', flush=True)

ipc_module.SecureNamedPipeServer._accept_loop = debug_accept_loop

# Patch _create_instance
original_create_instance = ipc_module.SecureNamedPipeServer._create_instance
def debug_create_instance(self):
    print(f'[_create_instance] Called', flush=True)
    result = original_create_instance(self)
    print(f'[_create_instance] Returned handle: {result}', flush=True)
    return result

ipc_module.SecureNamedPipeServer._create_instance = debug_create_instance

# Patch PipeConnection.send_frame
original_send_frame = ipc_module.PipeConnection.send_frame
def debug_send_frame(self, msg_type, request_id, payload, flags=0):
    print(f'[PipeConnection.send_frame] type={msg_type}, request_id={request_id}', flush=True)
    return original_send_frame(self, msg_type, request_id, payload, flags)

ipc_module.PipeConnection.send_frame = debug_send_frame

# Patch PipeConnection.recv_frame
original_recv_frame = ipc_module.PipeConnection.recv_frame
def debug_recv_frame(self):
    print(f'[PipeConnection.recv_frame] Called', flush=True)
    result = original_recv_frame(self)
    print(f'[PipeConnection.recv_frame] Returned: {result}', flush=True)
    return result

ipc_module.PipeConnection.recv_frame = debug_recv_frame

# Patch PipeConnection.close
original_close = ipc_module.PipeConnection.close
def debug_close(self):
    print(f'[PipeConnection.close] Called', flush=True)
    return original_close(self)

ipc_module.PipeConnection.close = debug_close

server = SecureNamedPipeServer(pipe_name, handler)
server.start(timeout=2.0)
print('Server started', flush=True)

# Give server time to start
time.sleep(0.5)

print('Connecting client...', flush=True)
client_conn = connect_named_pipe(pipe_name)
print('Client connected', flush=True)

print('Sending HELLO...', flush=True)
client_conn.send_frame(MessageType.HELLO, 1, {'protocol_version': VERSION})
print('Sent HELLO', flush=True)

print('Receiving response...', flush=True)
result = client_conn.recv_frame()
print(f'Client received: {result}', flush=True)

print('Sending PING...', flush=True)
client_conn.send_frame(MessageType.PING, 2, {})
print('Sent PING', flush=True)

print('Receiving PONG...', flush=True)
result = client_conn.recv_frame()
print(f'Client received: {result}', flush=True)

client_conn.close()
server.stop()
print('Done', flush=True)