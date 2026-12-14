import sys
import threading
import uuid
import time
sys.path.insert(0, '.')
from aether_host.ipc_server import SecureNamedPipeServer, connect_named_pipe, MessageType, VERSION, FrameHeader, encode_frame, decode_frame

pipe_name = r'\\.\pipe\aether-test-' + uuid.uuid4().hex[:10]
print('Pipe name:', repr(pipe_name))
prefix = r'\\.\pipe'
print('Startswith check:', pipe_name.startswith(prefix))

received = []
def handler(conn):
    print('Handler started')
    try:
        while True:
            print('Handler: waiting for recv_frame')
            result = conn.recv_frame()
            print('Handler: recv_frame returned', result)
            if result is None:
                print('Handler: EOF')
                break
            received.append(result)
            header, payload = result
            print('Handler: got msg_type=', header.msg_type)
            if header.msg_type == MessageType.HELLO:
                print('Handler: sending HELLO_ACK')
                conn.send_frame(MessageType.HELLO_ACK, header.request_id, {'protocol_version': VERSION})
                print('Handler: sent HELLO_ACK')
                break
    except Exception as e:
        print('Handler exception:', e)
        import traceback
        traceback.print_exc()

server = SecureNamedPipeServer(pipe_name, handler)
server.start(timeout=2.0)

time.sleep(0.5)

client = connect_named_pipe(pipe_name)
print('Client connected')

print('Client: sending HELLO')
client.send_frame(MessageType.HELLO, 1, {'protocol_version': VERSION})
print('Client: sent HELLO')

print('Client: waiting for response')
result = client.recv_frame()
print('Received:', result)

client.close()
server.stop()
print('Done')