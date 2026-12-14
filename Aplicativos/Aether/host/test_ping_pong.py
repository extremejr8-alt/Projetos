import sys
import threading
import uuid
import time
sys.path.insert(0, '.')
from aether_host.ipc_server import SecureNamedPipeServer, connect_named_pipe, MessageType, VERSION, FrameHeader, encode_frame, decode_frame, PipeConnection

pipe_name = r'\\.\pipe\aether-test-' + uuid.uuid4().hex[:10]
print('Pipe name:', repr(pipe_name), flush=True)

received = []
received_lock = threading.Lock()
server_ready = threading.Event()

def handler(conn):
    print('[handler] Started', flush=True)
    server_ready.set()
    try:
        while True:
            result = conn.recv_frame()
            print(f'[handler] recv_frame returned: {result}', flush=True)
            if result is None:
                print('[handler] EOF', flush=True)
                break
            with received_lock:
                received.append(result)
            header, payload = result
            print(f'[handler] Got: type={header.msg_type}, request_id={header.request_id}, payload={payload}', flush=True)
            if header.msg_type == MessageType.HELLO:
                conn.send_frame(MessageType.HELLO_ACK, header.request_id, {'protocol_version': VERSION})
                print('[handler] Sent HELLO_ACK', flush=True)
            elif header.msg_type == MessageType.PING:
                conn.send_frame(MessageType.PONG, header.request_id, {})
                print('[handler] Sent PONG', flush=True)
    except Exception as e:
        print(f'[handler] Error: {e}', flush=True)
        import traceback
        traceback.print_exc()

server = SecureNamedPipeServer(pipe_name, handler)
server.start(timeout=2.0)
print('Server started', flush=True)

# Wait for server ready
server_ready.wait(timeout=2.0)
print('Server ready', flush=True)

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