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

def handler(conn):
    print('HANDLER: Thread started, conn=', conn, flush=True)
    try:
        while True:
            print('HANDLER: calling recv_frame', flush=True)
            result = conn.recv_frame()
            print('HANDLER: recv_frame returned', result, flush=True)
            if result is None:
                print('HANDLER: EOF', flush=True)
                break
            header, payload = result
            print('HANDLER: got msg_type=', header.msg_type, flush=True)
            if header.msg_type == MessageType.HELLO:
                print('HANDLER: sending HELLO_ACK', flush=True)
                conn.send_frame(MessageType.HELLO_ACK, header.request_id, {'protocol_version': VERSION})
                print('HANDLER: sent HELLO_ACK', flush=True)
                break
    except Exception as e:
        print('HANDLER exception:', e, flush=True)
        import traceback
        traceback.print_exc()
    print('HANDLER: Thread exiting', flush=True)

# Patch to add thread start logging
original_run_conn = SecureNamedPipeServer._run_conn
def debug_run_conn(self, conn):
    print('DEBUG: _run_conn called, starting thread', flush=True)
    return original_run_conn(self, conn)
SecureNamedPipeServer._run_conn = debug_run_conn

server = SecureNamedPipeServer(pipe_name, handler)
server.start(timeout=2.0)

time.sleep(1.0)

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