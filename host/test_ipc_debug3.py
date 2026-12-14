import sys
import threading
import uuid
import time
sys.path.insert(0, '.')
from aether_host.ipc_server import SecureNamedPipeServer, connect_named_pipe, MessageType, VERSION, FrameHeader, encode_frame, decode_frame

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

# Monkey-patch to add debugging
original_accept_loop = SecureNamedPipeServer._accept_loop
def debug_accept_loop(self):
    print('DEBUG: _accept_loop started', flush=True)
    return original_accept_loop(self)
SecureNamedPipeServer._accept_loop = debug_accept_loop

original_create_instance = SecureNamedPipeServer._create_instance
def debug_create_instance(self):
    print('DEBUG: _create_instance called', flush=True)
    result = original_create_instance(self)
    print('DEBUG: _create_instance returned handle', result, flush=True)
    return result
SecureNamedPipeServer._create_instance = debug_create_instance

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