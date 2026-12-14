from aether_host.ipc_server import SecureNamedPipeServer, MessageType, VERSION
pipe_name = r'\\.\pipe\aether-test-debug2'

def handler(conn):
    print('Handler called')
    while True:
        result = conn.recv_frame()
        print(f'Received: {result}')
        if result is None:
            print('EOF')
            break
        header, payload = result
        print(f'Msg type: {header.msg_type}, Request ID: {header.request_id}')
        if header.msg_type == MessageType.HELLO:
            print('Sending HELLO_ACK...')
            conn.send_frame(MessageType.HELLO_ACK, header.request_id, {'protocol_version': VERSION, 'capabilities': []})
            print('Sent HELLO_ACK')

server = SecureNamedPipeServer(pipe_name, handler)
server.start(timeout=2.0)
print('Server started')
import time
time.sleep(10)
server.stop()