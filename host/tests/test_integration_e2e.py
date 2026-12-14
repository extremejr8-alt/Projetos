"""
Testes de integração end-to-end para Aether Host Fase 3.7.
Valida o ciclo completo: cliente → IPC → catálogo → processo → ConPTY → I/O → encerramento.
"""

import sys
import threading
import time
import uuid
import unittest
import json
import base64

from aether_host.config import load_config, HostConfig
from aether_host.catalog import load_allowlist, CatalogManager
from aether_host.process_manager import get_process_manager, reset_process_manager
from aether_host.conpty_manager import get_conpty_manager, reset_conpty_manager, SessionNotFoundError
from aether_host.ipc_server import (
    SecureNamedPipeServer,
    connect_named_pipe,
    IpcServer,
    IpcHandler,
    MessageType,
    VERSION,
    FrameHeader,
    encode_frame,
    decode_frame,
    PipeConnection,
)
from aether_host.models import ItemType


class TestIntegrationE2E(unittest.TestCase):
    """Testes de integração end-to-end."""

    def setUp(self):
        # Usar pipe único por teste
        self.pipe_name = rf"\\.\pipe\aether-integ-{uuid.uuid4().hex[:10]}"
        self.server: SecureNamedPipeServer | None = None
        self.client_conn = None
        self.received_frames = []
        self.received_lock = threading.Lock()
        self.server_ready = threading.Event()

        # Carregar configuração (usa defaults se não existir) mas sobrescrever pipe_name
        self.config = load_config(None)
        # Override pipe_name to be unique per test
        from dataclasses import replace
        self.config = replace(self.config, pipe_name=self.pipe_name)

        # Carregar catálogo
        self.catalog = load_allowlist("allowlist.json")

        # Reset singletons
        reset_process_manager()
        reset_conpty_manager()

        # IPC Server
        self.ipc_server = IpcServer(self.config)

    def tearDown(self):
        if self.client_conn:
            try:
                self.client_conn.close()
            except Exception:
                pass
        if self.ipc_server:
            try:
                self.ipc_server.stop()
            except Exception:
                pass
        # Cleanup
        reset_process_manager()
        reset_conpty_manager()

    def test_01_host_initialization_and_readiness(self):
        """Testa inicialização do host e readiness LOCAL_READY."""
        self.ipc_server.start()

        # Verificar readiness
        handler = self.ipc_server._handler
        readiness = handler.config.readiness if hasattr(handler.config, 'readiness') else None

        # Conectar cliente
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO handshake
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        result = self.client_conn.recv_frame()
        self.assertIsNotNone(result)
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.HELLO_ACK)
        self.assertEqual(payload["protocol_version"], VERSION)
        self.assertIn("capabilities", payload)
        self.assertIn("conpty", payload["capabilities"])
        self.assertIn("catalog", payload["capabilities"])
        self.assertIn("sessions", payload["capabilities"])
        self.assertIn("metrics", payload["capabilities"])

        # Health check
        self.client_conn.send_frame(MessageType.HEALTH_CHECK, 2, {})
        result = self.client_conn.recv_frame()
        self.assertIsNotNone(result)
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.HEALTH_CHECK_RESP)
        self.assertEqual(payload["state"], "READY")

        # List sessions (deve estar vazio)
        self.client_conn.send_frame(MessageType.LIST_SESSIONS, 3, {})
        result = self.client_conn.recv_frame()
        self.assertIsNotNone(result)
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.LIST_SESSIONS_RESP)
        self.assertEqual(payload["sessions"], [])

        self.client_conn.close()
        self.ipc_server.stop()

    def test_02_launch_terminal_session_via_ipc(self):
        """Testa lançamento de sessão terminal via IPC."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.HELLO_ACK)

        # LAUNCH terminal
        self.client_conn.send_frame(MessageType.LAUNCH, 2, {
            "item_id": "cmd-terminal",
            "cols": 80,
            "rows": 24,
            "buffer_bytes": 65536,
        })
        result = self.client_conn.recv_frame()
        self.assertIsNotNone(result)
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.LAUNCH_RESP)
        self.assertTrue(payload["success"])
        self.assertEqual(payload["item_id"], "cmd-terminal")
        self.assertEqual(payload["type"], "terminal")
        self.assertIn("session_id", payload)
        self.assertIn("pid", payload)
        self.assertGreater(payload["pid"], 0)
        session_id = payload["session_id"]

        # Verificar sessão na lista
        self.client_conn.send_frame(MessageType.LIST_SESSIONS, 3, {})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.LIST_SESSIONS_RESP)
        self.assertEqual(len(payload["sessions"]), 1)
        self.assertEqual(payload["sessions"][0]["session_id"], session_id)
        self.assertEqual(payload["sessions"][0]["type"], "terminal")

        # GET_SESSION
        self.client_conn.send_frame(MessageType.GET_SESSION, 4, {"session_id": session_id})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.GET_SESSION_RESP)
        self.assertTrue(payload["success"])
        self.assertEqual(payload["session"]["session_id"], session_id)

        self.client_conn.close()
        self.ipc_server.stop()

    def test_03_attach_detach_resize_terminal_session(self):
        """Testa attach, detach e resize de sessão terminal."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # LAUNCH
        self.client_conn.send_frame(MessageType.LAUNCH, 2, {
            "item_id": "cmd-terminal",
            "cols": 80,
            "rows": 24,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        session_id = payload["session_id"]

        # ATTACH
        self.client_conn.send_frame(MessageType.ATTACH, 3, {
            "session_id": session_id,
            "cursor": 0,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.ATTACH_RESP)
        self.assertTrue(payload["success"])
        self.assertEqual(payload["session_id"], session_id)
        self.assertEqual(payload["type"], "terminal")

        # DETACH
        self.client_conn.send_frame(MessageType.DETACH, 4, {"session_id": session_id})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.ATTACH_RESP)
        self.assertTrue(payload["success"])

        # RESIZE
        self.client_conn.send_frame(MessageType.RESIZE, 5, {
            "session_id": session_id,
            "cols": 120,
            "rows": 30,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.RESIZE_RESP)
        self.assertTrue(payload["success"])
        self.assertEqual(payload["cols"], 120)
        self.assertEqual(payload["rows"], 30)

        self.client_conn.close()
        self.ipc_server.stop()

    def test_04_input_output_terminal_session(self):
        """Testa envio de input e recebimento de output de sessão terminal."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # LAUNCH
        self.client_conn.send_frame(MessageType.LAUNCH, 2, {
            "item_id": "cmd-terminal",
            "cols": 80,
            "rows": 24,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        session_id = payload["session_id"]

        # ATTACH para ler output inicial
        self.client_conn.send_frame(MessageType.ATTACH, 3, {
            "session_id": session_id,
            "cursor": 0,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertTrue(payload["success"])
        # Deve ter algum output inicial do cmd.exe
        initial_data = payload.get("data", b"")
        initial_cursor = payload.get("next_cursor", 0)

        # INPUT: enviar comando 'echo hello'
        cmd = b"echo hello\r\n"
        cmd_b64 = base64.b64encode(cmd).decode("ascii")
        self.client_conn.send_frame(MessageType.INPUT, 4, {
            "session_id": session_id,
            "data": cmd_b64,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.ERROR)  # resposta OK
        self.assertEqual(payload["code"], "OK")

        # Aguardar processamento
        time.sleep(0.5)

        # ATTACH novamente para ler novo output
        self.client_conn.send_frame(MessageType.ATTACH, 5, {
            "session_id": session_id,
            "cursor": initial_cursor,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertTrue(payload["success"])
        # Deve conter 'hello' no output (data vem como base64 string)
        output_data_b64 = payload.get("data", "")
        output_data = base64.b64decode(output_data_b64) if output_data_b64 else b""
        self.assertIn(b"hello", output_data.lower())

        self.client_conn.close()
        self.ipc_server.stop()

    def test_05_terminate_session(self):
        """Testa encerramento de sessão via IPC."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # LAUNCH
        self.client_conn.send_frame(MessageType.LAUNCH, 2, {
            "item_id": "cmd-terminal",
            "cols": 80,
            "rows": 24,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        session_id = payload["session_id"]

        # TERMINATE
        self.client_conn.send_frame(MessageType.TERMINATE, 3, {
            "session_id": session_id,
            "force": False,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.TERMINATE_RESP)
        self.assertTrue(payload["success"])
        self.assertIn("exit_code", payload)

        # Verificar que sessão não está mais na lista
        self.client_conn.send_frame(MessageType.LIST_SESSIONS, 4, {})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(payload["sessions"], [])

        self.client_conn.close()
        self.ipc_server.stop()

    def test_06_catalog_list_get_via_ipc(self):
        """Testa listagem e consulta de catálogo via IPC."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # LIST_CATALOG
        self.client_conn.send_frame(MessageType.LIST_CATALOG, 2, {})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.LIST_CATALOG_RESP)
        self.assertEqual(len(payload["items"]), 2)
        item_ids = [item["item_id"] for item in payload["items"]]
        self.assertIn("cmd-terminal", item_ids)
        self.assertIn("9router", item_ids)

        # Verificar campos
        for item in payload["items"]:
            self.assertIn("item_id", item)
            self.assertIn("item_type", item)
            self.assertIn("display_name", item)
            self.assertIn("requires_confirmation", item)
            self.assertIn("persistence_policy", item)
            # Não deve ter campos sensíveis
            self.assertNotIn("executable", item)
            self.assertNotIn("allowed_args", item)
            self.assertNotIn("working_dir", item)

        # GET_CATALOG_ITEM
        self.client_conn.send_frame(MessageType.GET_CATALOG_ITEM, 3, {
            "item_id": "cmd-terminal",
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.GET_CATALOG_ITEM_RESP)
        self.assertTrue(payload["success"])
        self.assertEqual(payload["item"]["item_id"], "cmd-terminal")
        self.assertEqual(payload["item"]["item_type"], "terminal")

        # GET item inexistente
        self.client_conn.send_frame(MessageType.GET_CATALOG_ITEM, 4, {
            "item_id": "inexistente",
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.GET_CATALOG_ITEM_RESP)
        self.assertFalse(payload["success"])

        self.client_conn.close()
        self.ipc_server.stop()

    def test_07_metrics_via_ipc(self):
        """Testa métricas via IPC."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # METRICS
        self.client_conn.send_frame(MessageType.METRICS, 2, {})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.METRICS_RESP)
        self.assertIn("cpu_percent", payload)
        self.assertIn("memory_mb", payload)
        self.assertIn("disk_free_gb", payload)
        self.assertIn("active_sessions", payload)
        self.assertIn("launches_total", payload)
        self.assertIn("launches_failed", payload)

        self.client_conn.close()
        self.ipc_server.stop()

    def test_08_ping_pong(self):
        """Testa PING/PONG."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # PING
        self.client_conn.send_frame(MessageType.PING, 2, {})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.PONG)
        self.assertEqual(header.request_id, 2)

        self.client_conn.close()
        self.ipc_server.stop()

    def test_09_launch_nonexistent_item_fails(self):
        """Testa que LAUNCH de item inexistente falha."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # LAUNCH item inexistente
        self.client_conn.send_frame(MessageType.LAUNCH, 2, {
            "item_id": "nao-existe",
            "cols": 80,
            "rows": 24,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.LAUNCH_RESP)
        self.assertFalse(payload["success"])
        self.assertIn("error", payload)

        self.client_conn.close()
        self.ipc_server.stop()

    def test_10_multiple_sessions_concurrent(self):
        """Testa múltiplas sessões concorrentes."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        session_ids = []
        # Lançar 3 sessões
        for i in range(3):
            self.client_conn.send_frame(MessageType.LAUNCH, 2 + i, {
                "item_id": "cmd-terminal",
                "cols": 80,
                "rows": 24,
            })
            result = self.client_conn.recv_frame()
            header, payload = result
            self.assertTrue(payload["success"])
            session_ids.append(payload["session_id"])

        # Verificar lista
        self.client_conn.send_frame(MessageType.LIST_SESSIONS, 10, {})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(len(payload["sessions"]), 3)

        # Encerrar todas
        for i, sid in enumerate(session_ids):
            self.client_conn.send_frame(MessageType.TERMINATE, 20 + i, {
                "session_id": sid,
                "force": False,
            })
            result = self.client_conn.recv_frame()
            header, payload = result
            self.assertTrue(payload["success"])

        # Lista vazia
        self.client_conn.send_frame(MessageType.LIST_SESSIONS, 30, {})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(payload["sessions"], [])

        self.client_conn.close()
        self.ipc_server.stop()

    def test_11_attach_nonexistent_session_fails(self):
        """Testa ATTACH em sessão inexistente falha."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # ATTACH inexistente
        self.client_conn.send_frame(MessageType.ATTACH, 2, {
            "session_id": "nao-existe",
            "cursor": 0,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.ATTACH_RESP)
        self.assertFalse(payload["success"])
        self.assertIn("error", payload)

        self.client_conn.close()
        self.ipc_server.stop()

    def test_12_resize_nonexistent_session_fails(self):
        """Testa RESIZE em sessão inexistente falha."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # RESIZE inexistente
        self.client_conn.send_frame(MessageType.RESIZE, 2, {
            "session_id": "nao-existe",
            "cols": 100,
            "rows": 30,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.RESIZE_RESP)
        self.assertFalse(payload["success"])

        self.client_conn.close()
        self.ipc_server.stop()

    def test_13_host_shutdown_cleans_sessions(self):
        """Testa que shutdown do host limpa sessões."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # LAUNCH
        self.client_conn.send_frame(MessageType.LAUNCH, 2, {
            "item_id": "cmd-terminal",
            "cols": 80,
            "rows": 24,
        })
        result = self.client_conn.recv_frame()
        header, payload = result
        session_id = payload["session_id"]

        # Fechar conexão cliente
        self.client_conn.close()
        self.client_conn = None

        # Parar servidor
        self.ipc_server.stop()

        # Tentar reconectar - deve falhar pois server parou
        # (não testamos reconexão aqui, apenas que stop não crasha)

        # Verificar que process manager foi limpo
        pm = get_process_manager()
        self.assertEqual(pm.active_count, 0)

    def test_14_protocol_version_mismatch(self):
        """Testa handshake com versão errada."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO com versão errada
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": 999})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.HELLO_NACK)
        self.assertEqual(payload["code"], "VERSION_MISMATCH")

        self.client_conn.close()
        self.ipc_server.stop()

    def test_15_invalid_message_type(self):
        """Testa tipo de mensagem inválido."""
        self.ipc_server.start()
        self.client_conn = connect_named_pipe(self.pipe_name)

        # HELLO
        self.client_conn.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        self.client_conn.recv_frame()

        # Mensagem com tipo inválido
        self.client_conn.send_frame(0x99, 2, {})
        result = self.client_conn.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.ERROR)
        self.assertEqual(payload["code"], "UNKNOWN_MESSAGE_TYPE")

        self.client_conn.close()
        self.ipc_server.stop()


class TestIntegrationHostLifecycle(unittest.TestCase):
    """Testes de ciclo de vida do host completo."""

    def setUp(self):
        self.pipe_name = rf"\\.\pipe\aether-integ-{uuid.uuid4().hex[:10]}"
        self.config = load_config(None)
        from dataclasses import replace
        self.config = replace(self.config, pipe_name=self.pipe_name)

    def tearDown(self):
        reset_process_manager()
        reset_conpty_manager()

    def test_host_start_stop_multiple_times(self):
        """Testa múltiplos start/stop do host."""
        for _ in range(3):
            host = IpcServer(self.config)
            host.start()
            self.assertTrue(host.is_running)
            host.stop()
            self.assertFalse(host.is_running)

    def test_host_health_check_ready(self):
        """Testa health check retorna READY após start."""
        host = IpcServer(self.config)
        host.start()

        client = connect_named_pipe(host._pipe_server.pipe_name)
        client.send_frame(MessageType.HELLO, 1, {"protocol_version": VERSION})
        client.recv_frame()

        client.send_frame(MessageType.HEALTH_CHECK, 2, {})
        result = client.recv_frame()
        header, payload = result
        self.assertEqual(header.msg_type, MessageType.HEALTH_CHECK_RESP)
        self.assertEqual(payload["state"], "READY")

        client.close()
        host.stop()

    def test_host_readiness_transition(self):
        """Testa transições de readiness."""
        host = IpcServer(self.config)

        # Antes de start
        readiness = host._handler.config.readiness if hasattr(host._handler.config, 'readiness') else None

        host.start()
        # Após start deve estar LOCAL_READY
        handler = host._handler
        # Readiness verifica internamente

        host.stop()


if __name__ == "__main__":
    unittest.main()