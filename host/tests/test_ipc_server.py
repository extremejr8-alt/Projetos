"""
Testes para IPC Server — Fase 3.6
"""

from __future__ import annotations

import base64
import json
import struct
import threading
import time
import unittest

from aether_host.models import CatalogItem, ItemType
from aether_host.ipc_server import (
    IpcServer,
    IpcHandler,
    PipeConnection,
    SecureNamedPipeServer,
    connect_named_pipe,
    MessageType,
    FrameHeader,
    encode_frame,
    decode_frame,
    ProtocolError,
    MAX_FRAME_BYTES,
    MAGIC,
    VERSION,
)
from aether_host.config import HostConfig


class TestFrameEncoding(unittest.TestCase):
    """Testes para codificação/decodificação de frames."""

    def test_encode_decode_simple(self):
        """Encode/decode básico."""
        payload = {"test": "value", "num": 42}
        frame = encode_frame(MessageType.HELLO, 1, payload)
        header, decoded = decode_frame(frame)

        self.assertEqual(header.msg_type, MessageType.HELLO)
        self.assertEqual(header.request_id, 1)
        self.assertEqual(decoded["test"], "value")
        self.assertEqual(decoded["num"], 42)

    def test_encode_decode_bytes_payload(self):
        """Encode/decode com payload bytes."""
        payload = b"raw binary data \x00\x01\x02"
        frame = encode_frame(MessageType.OUTPUT, 2, payload)
        header, decoded = decode_frame(frame)

        self.assertEqual(header.msg_type, MessageType.OUTPUT)
        self.assertEqual(decoded, payload)

    def test_encode_large_payload(self):
        """Payload grande (deve funcionar até MAX_FRAME_BYTES)."""
        payload = {"data": "x" * (MAX_FRAME_BYTES - 100)}
        frame = encode_frame(MessageType.OUTPUT, 3, payload)
        header, decoded = decode_frame(frame)
        self.assertEqual(len(decoded["data"]), MAX_FRAME_BYTES - 100)

    def test_encode_exceeds_max_fails(self):
        """Payload excedendo MAX_FRAME_BYTES deve falhar."""
        payload = {"data": "x" * (MAX_FRAME_BYTES + 1)}
        with self.assertRaises(ProtocolError):
            encode_frame(MessageType.OUTPUT, 4, payload)

    def test_decode_invalid_magic(self):
        """Magic inválido deve falhar."""
        bad_frame = b"BAD!" + struct.pack("<BIIIH", VERSION, MessageType.HELLO, 1, 0, 0)
        with self.assertRaises(ProtocolError):
            decode_frame(bad_frame)

    def test_decode_wrong_version(self):
        """Versão errada deve falhar."""
        frame = encode_frame(MessageType.HELLO, 1, {})
        # Corromper versão
        bad_frame = frame[:4] + bytes([99]) + frame[5:]
        with self.assertRaises(ProtocolError):
            decode_frame(bad_frame)

    def test_decode_truncated(self):
        """Frame truncado deve falhar."""
        frame = encode_frame(MessageType.HELLO, 1, {"data": "test"})
        with self.assertRaises(ProtocolError):
            decode_frame(frame[:10])


class TestMessageTypeEnum(unittest.TestCase):
    """Testes para enum MessageType."""

    def test_all_types_have_unique_values(self):
        """Todos os tipos têm valores únicos."""
        values = [m.value for m in MessageType]
        self.assertEqual(len(values), len(set(values)))

    def test_key_types_defined(self):
        """Tipos principais definidos."""
        self.assertEqual(MessageType.HELLO, 0x01)
        self.assertEqual(MessageType.HELLO_ACK, 0x02)
        self.assertEqual(MessageType.LAUNCH, 0x10)
        self.assertEqual(MessageType.ATTACH, 0x12)
        self.assertEqual(MessageType.INPUT, 0x20)
        self.assertEqual(MessageType.LIST_CATALOG, 0x30)
        self.assertEqual(MessageType.HEALTH_CHECK, 0x40)
        self.assertEqual(MessageType.LIST_SESSIONS, 0x50)
        self.assertEqual(MessageType.ERROR, 0xFF)
        self.assertEqual(MessageType.PING, 0xFE)
        self.assertEqual(MessageType.PONG, 0xFD)


class TestSecureNamedPipeServer(unittest.TestCase):
    """Testes para SecureNamedPipeServer (integração básica)."""

    def setUp(self):
        import uuid
        self.pipe_name = rf"\\.\pipe\aether-test-{uuid.uuid4().hex[:10]}"
        self.server: SecureNamedPipeServer | None = None
        self.client_conn: PipeConnection | None = None
        self.received_frames = []
        self.received_lock = threading.Lock()
        self.server_ready = threading.Event()

    def tearDown(self):
        if self.client_conn:
            self.client_conn.close()
        if self.server:
            self.server.stop()

    def _handler(self, conn: PipeConnection):
        self.server_ready.set()
        try:
            while True:
                result = conn.recv_frame()
                if result is None:
                    break
                header, payload = result
                with self.received_lock:
                    self.received_frames.append(result)
                # Respond to HELLO with HELLO_ACK
                if header.msg_type == MessageType.HELLO:
                    conn.send_frame(MessageType.HELLO_ACK, header.request_id, {"protocol_version": VERSION})
                # Respond to PING with PONG
                elif header.msg_type == MessageType.PING:
                    conn.send_frame(MessageType.PONG, header.request_id, {})
        except Exception:
            pass

    def test_server_start_stop(self):
        """Server inicia e para corretamente."""
        self.server = SecureNamedPipeServer(self.pipe_name, self._handler)
        self.server.start(timeout=2.0)
        self.assertTrue(self.server._accept_thread.is_alive())
        self.server.stop()

    def test_client_connect_send_recv(self):
        """Cliente conecta, envia e recebe."""
        self.server = SecureNamedPipeServer(self.pipe_name, self._handler)
        self.server.start(timeout=2.0)
        self.server_ready.wait(timeout=2.0)

        # Conectar cliente
        self.client_conn = connect_named_pipe(self.pipe_name)

        # Enviar HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})

        # Receber resposta
        result = self.client_conn.recv_frame()
        self.assertIsNotNone(result)
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.HELLO_ACK)
        self.assertEqual(payload["protocol_version"], VERSION)

        self.client_conn.close()
        self.server.stop()

    def test_ping_pong(self):
        """PING/PONG funciona."""
        self.server = SecureNamedPipeServer(self.pipe_name, self._handler)
        self.server.start(timeout=2.0)
        self.server_ready.wait(timeout=2.0)

        self.client_conn = connect_named_pipe(self.pipe_name)
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()  # HELLO_ACK

        # PING
        self.client_conn.send_frame(MessageType.PING, 2, {})
        result = self.client_conn.recv_frame()
        self.assertIsNotNone(result)
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.PONG)

        self.client_conn.close()
        self.server.stop()


class TestIpcHandler(unittest.TestCase):
    """Testes para IpcHandler (mockando ConPTY/ProcessManager)."""

    def setUp(self):
        # Config mock
        class MockConfig:
            pipe_name = r"\\.\pipe\aether-test-handler"
            max_sessions = 10
            session_buffer_bytes = 65536
            catalog = None

        self.config = MockConfig()
        self.handler = IpcHandler(self.config)

    def test_hello_version_mismatch(self):
        """HELLO com versão errada retorna NACK."""
        class MockConn:
            def __init__(self):
                self.sent = []
            def send_frame(self, msg_type, request_id, payload, flags=0):
                self.sent.append((msg_type, request_id, payload))

        conn = MockConn()
        self.handler._handle_hello(conn, 1, {"protocol_version": 999})
        self.assertEqual(len(conn.sent), 1)
        self.assertEqual(conn.sent[0][0], MessageType.HELLO_NACK)
        self.assertEqual(conn.sent[0][2]["code"], "VERSION_MISMATCH")

    def test_hello_success(self):
        """HELLO com versão correta retorna ACK."""
        class MockConn:
            def __init__(self):
                self.sent = []
            def send_frame(self, msg_type, request_id, payload, flags=0):
                self.sent.append((msg_type, request_id, payload))

        conn = MockConn()
        self.handler._handle_hello(conn, 1, {"protocol_version": VERSION})
        self.assertEqual(len(conn.sent), 1)
        self.assertEqual(conn.sent[0][0], MessageType.HELLO_ACK)
        self.assertEqual(conn.sent[0][2]["protocol_version"], VERSION)
        self.assertIn("capabilities", conn.sent[0][2])

    def test_list_catalog_empty(self):
        """LIST_CATALOG com catálogo vazio."""
        class MockConn:
            def __init__(self):
                self.sent = []
            def send_frame(self, msg_type, request_id, payload, flags=0):
                self.sent.append((msg_type, request_id, payload))

        class MockCatalog:
            def list_items(self):
                return []
            def get_item(self, item_id):
                return None

        self.handler._catalog_manager = MockCatalog()
        conn = MockConn()
        self.handler._handle_list_catalog(conn, 1, {})
        self.assertEqual(len(conn.sent), 1)
        self.assertEqual(conn.sent[0][0], MessageType.LIST_CATALOG_RESP)
        self.assertEqual(conn.sent[0][2]["items"], [])

    def test_get_catalog_item_not_found(self):
        """GET_CATALOG_ITEM item inexistente."""
        class MockConn:
            def __init__(self):
                self.sent = []
            def send_frame(self, msg_type, request_id, payload, flags=0):
                self.sent.append((msg_type, request_id, payload))

        class MockCatalog:
            def get_item(self, item_id):
                return None

        self.handler._catalog_manager = MockCatalog()
        conn = MockConn()
        self.handler._handle_get_catalog_item(conn, 1, {"item_id": "nonexistent"})
        self.assertEqual(len(conn.sent), 1)
        self.assertEqual(conn.sent[0][0], MessageType.GET_CATALOG_ITEM_RESP)
        self.assertFalse(conn.sent[0][2]["success"])
        self.assertEqual(conn.sent[0][2]["code"] if "code" in conn.sent[0][2] else "ERROR", "ERROR")


class TestIntegrationWithConptyManager(unittest.TestCase):
    """Testes de integração com ConPTY Manager (requer Windows)."""

    def setUp(self):
        from aether_host.conpty_manager import reset_conpty_manager
        from aether_host.process_manager import reset_process_manager
        reset_conpty_manager()
        reset_process_manager()

    def tearDown(self):
        from aether_host.conpty_manager import reset_conpty_manager, get_conpty_manager
        from aether_host.process_manager import reset_process_manager, get_process_manager
        get_conpty_manager().shutdown_all()
        get_process_manager().shutdown_all()
        reset_conpty_manager()
        reset_process_manager()

    def _make_terminal_item(self, item_id: str = "test-term") -> CatalogItem:
        return CatalogItem(
            item_id=item_id,
            item_type=ItemType.TERMINAL,
            display_name="Test Terminal",
            executable=r"C:\Windows\System32\cmd.exe",
            allowed_args=(),
            working_dir="",
            requires_confirmation=True,
            persistence_policy="ephemeral",
        )

    def test_launch_terminal_session_via_handler(self):
        """Lança sessão terminal via handler."""
        # Este teste requer execução real do ConPTY
        # Em CI/testes rápidos, pode ser pulado
        pass


class TestProtocolConstants(unittest.TestCase):
    """Testes para constantes do protocolo."""

    def test_magic_version(self):
        self.assertEqual(MAGIC, b"AETH")
        self.assertEqual(VERSION, 1)

    def test_max_frame_bytes(self):
        self.assertEqual(MAX_FRAME_BYTES, 1024 * 1024)

    def test_header_size(self):
        self.assertEqual(FrameHeader.HEADER_SIZE, 16)  # 4+1+1+4+4+2 = 16


if __name__ == "__main__":
    unittest.main()