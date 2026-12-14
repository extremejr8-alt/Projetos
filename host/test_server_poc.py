import uuid
from aether_host.ipc_server import SecureNamedPipeServer, MessageType, VERSION
from aether_host.win32 import kernel32, INVALID_HANDLE_VALUE

pipe_name = rf'\\.\pipe\aether-host-poc-test-{uuid.uuid4().hex[:10]}'

def handler(conn):
    print('Handler called', flush=True)
    while True:
        result = conn.recv_frame()
        print(f'Received: {result}', flush=True)
        if result is None:
            print('EOF', flush=True)
            break
        header, payload = result
        print(f'Msg type: {header.msg_type}, Request ID: {header.request_id}', flush=True)
        if header.msg_type == MessageType.HELLO:
            print('Sending HELLO_ACK...', flush=True)
            conn.send_frame(MessageType.HELLO_ACK, header.request_id, {'protocol_version': VERSION, 'capabilities': []})
            print('Sent HELLO_ACK', flush=True)

print(f'Creating server with pipe: {pipe_name}', flush=True)
server = SecureNamedPipeServer(pipe_name, handler)
print('Starting server...', flush=True)
server.start(timeout=2.0)
print('Server started', flush=True)

# Check if pipe was created
h = kernel32.CreateFileW(
    pipe_name,
    0x80000000 | 0x40000000,
    0,
    None,
    3,
    0x40000000,
    None,
)
print(f'Test connect handle: {h}, valid: {h != INVALID_HANDLE_VALUE and h}', flush=True)

import time
time.sleep(5)
server.stop()
print('Server stopped', flush=True)