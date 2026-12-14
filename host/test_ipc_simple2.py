import sys
import threading
import uuid
import time
sys.path.insert(0, '.')
from aether_host.ipc_server import SecureNamedPipeServer, connect_named_pipe, MessageType, VERSION, FrameHeader, encode_frame, decode_frame

pipe_name = '\\\\.\\pipe\\aether-test-' + uuid.uuid4().hex[:10]
print('Pipe name:', repr(pipe_name))
prefix = '\\\\.\\pipe\\'
print('Startswith check:', pipe_name.startswith(prefix))

received = []
def handler(conn):
    while True:
        result = conn.recv_frame()
        if result is None:
            break
        received.append(result)
        header, payload = result
        if header.msg_type == MessageType.HELLO:
            conn.send_frame(MessageType.HELLO_ACK, header.request_id, {'protocol_version': VERSION})
            break

server = SecureNamedPipeServer(pipe_name, handler)
server.start(timeout=2.0)

time.sleep(0.5)

client = connect_named_pipe(pipe_name)
print('Client connected')

client.send_frame(MessageType.HELLO, 1, {'protocol_version': VERSION})
print('Sent HELLO')

result = client.recv_frame()
print('Received:', result)

client.close()
server.stop()
print('Done')