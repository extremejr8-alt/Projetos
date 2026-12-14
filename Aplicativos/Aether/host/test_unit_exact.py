import sys
import threading
import uuid
import time
import unittest

from aether_host.ipc_server import (
    SecureNamedPipeServer,
    connect_named_pipe,
    MessageType,
    VERSION,
    FrameHeader,
    encode_frame,
    decode_frame,
)

class TestSecureNamedPipeServer(unittest.TestCase):
    """Testes para SecureNamedPipeServer (integração básica)."""

    def setUp(self):
        self.pipe_name = rf"\\.\pipe\aether-test-{uuid.uuid4().hex[:10]}"
        self.server: SecureNamedPipeServer | None = None
        self.client_conn = None
        self.received_frames = []
        self.received_lock = threading.Lock()
        self.server_ready = threading.Event()

    def tearDown(self):
        if self.client_conn:
            self.client_conn.close()
        if self.server:
            self.server.stop()

    def _handler(self, conn):
        self.server_ready.set()
        print('[test_handler] Started', flush=True)
        try:
            while True:
                result = conn.recv_frame()
                print(f'[test_handler] recv_frame returned: {result}', flush=True)
                if result is None:
                    print('[test_handler] EOF', flush=True)
                    break
                header, payload = result
                with self.received_lock:
                    self.received_frames.append(result)
                # Respond to HELLO with HELLO_ACK
                if header.msg_type == MessageType.HELLO:
                    conn.send_frame(MessageType.HELLO_ACK, header.request_id, {"protocol_version": VERSION})
                    print('[test_handler] Sent HELLO_ACK', flush=True)
        except Exception as e:
            print(f'[test_handler] Error: {e}', flush=True)
            import traceback
            traceback.print_exc()

    def test_client_connect_send_recv(self):
        """Cliente conecta, envia e recebe."""
        print('Creating server...', flush=True)
        self.server = SecureNamedPipeServer(self.pipe_name, self._handler)
        print('Starting server...', flush=True)
        self.server.start(timeout=2.0)
        print('Server started, connecting client...', flush=True)

        # Conectar cliente
        self.client_conn = connect_named_pipe(self.pipe_name)
        print('Client connected', flush=True)

        # Wait for handler to start (after client connects)
        ready = self.server_ready.wait(timeout=2.0)
        print(f'Handler ready: {ready}', flush=True)

        # Enviar HELLO
        print('Sending HELLO...', flush=True)
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        print('HELLO sent', flush=True)

        # Receber resposta
        print('Receiving response...', flush=True)
        result = self.client_conn.recv_frame()
        print(f'Received: {result}', flush=True)
        self.assertIsNotNone(result)
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.HELLO_ACK)
        self.assertEqual(payload["protocol_version"], VERSION)

        self.client_conn.close()
        self.server.stop()
        print('Test complete', flush=True)

if __name__ == "__main__":
    unittest.main()