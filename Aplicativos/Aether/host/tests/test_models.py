"""
Testes de modelos do Aether Host — Fase 3.1
Validação de CatalogItem, SessionInfo, HealthInfo.
"""

from __future__ import annotations

import unittest
from datetime import datetime

from aether_host.models import (
    CatalogItem,
    ItemType,
    SessionInfo,
    SessionState,
    HealthInfo,
    HealthState,
    ModelError,
)


class TestCatalogItem(unittest.TestCase):
    """Testes de CatalogItem."""

    def test_valid_terminal_item(self):
        """Item terminal válido - requires_confirmation obrigatoriamente True."""
        item = CatalogItem.from_dict({
            "item_id": "cmd-terminal",
            "type": "terminal",
            "display_name": "Command Prompt",
            "executable": r"C:\Windows\System32\cmd.exe",
            "allowed_args": ["/Q"],
            "working_dir": r"C:\Users\Test",
            "requires_confirmation": True,
            "persistence_policy": "persist",
        })
        self.assertEqual(item.item_id, "cmd-terminal")
        self.assertEqual(item.item_type, ItemType.TERMINAL)
        self.assertEqual(item.display_name, "Command Prompt")
        self.assertEqual(item.executable, r"C:\Windows\System32\cmd.exe")
        self.assertEqual(item.allowed_args, ("/Q",))
        self.assertEqual(item.working_dir, r"C:\Users\Test")
        self.assertTrue(item.requires_confirmation)
        self.assertEqual(item.persistence_policy, "persist")

    def test_valid_web_item(self):
        """Item web válido - requires_confirmation pode ser False."""
        item = CatalogItem.from_dict({
            "item_id": "9router",
            "type": "web",
            "display_name": "9Router",
            "executable": r"C:\Program Files\9Router\9router.exe",
            "allowed_args": ["--port", "8080"],
            "working_dir": r"C:\Program Files\9Router",
            "requires_confirmation": False,
            "persistence_policy": "ephemeral",
        })
        self.assertEqual(item.item_type, ItemType.WEB)
        self.assertFalse(item.requires_confirmation)
        self.assertEqual(item.persistence_policy, "ephemeral")

    def test_reject_invalid_item_id(self):
        """Rejeita item_id com caracteres inválidos."""
        with self.assertRaises(ModelError) as ctx:
            CatalogItem.from_dict({
                "item_id": "Invalid_ID",
                "type": "terminal",
                "display_name": "Test",
                "executable": r"C:\test.exe",
                "requires_confirmation": True,
            })
        self.assertIn("[a-z0-9-]", str(ctx.exception))

    def test_reject_empty_item_id(self):
        """Rejeita item_id vazio."""
        with self.assertRaises(ModelError):
            CatalogItem.from_dict({
                "item_id": "",
                "type": "terminal",
                "display_name": "Test",
                "executable": r"C:\test.exe",
            })

    def test_reject_invalid_type(self):
        """Rejeita tipo inválido."""
        with self.assertRaises(ModelError) as ctx:
            CatalogItem.from_dict({
                "item_id": "test",
                "type": "invalid",
                "display_name": "Test",
                "executable": r"C:\test.exe",
                "requires_confirmation": True,
            })
        self.assertIn("terminal', 'web', 'desktop', 'game", str(ctx.exception))

    def test_reject_relative_executable(self):
        """Rejeita executable não absoluto."""
        with self.assertRaises(ModelError) as ctx:
            CatalogItem.from_dict({
                "item_id": "test",
                "type": "terminal",
                "display_name": "Test",
                "executable": "test.exe",
                "requires_confirmation": True,
            })
        self.assertIn("caminho absoluto", str(ctx.exception))

    def test_reject_non_list_allowed_args(self):
        """Rejeita allowed_args não-lista."""
        with self.assertRaises(ModelError):
            CatalogItem.from_dict({
                "item_id": "test",
                "type": "terminal",
                "display_name": "Test",
                "executable": r"C:\test.exe",
                "allowed_args": "not-a-list",
            })

    def test_reject_invalid_persistence_policy(self):
        """Rejeita persistence_policy inválida."""
        with self.assertRaises(ModelError):
            CatalogItem.from_dict({
                "item_id": "test",
                "type": "terminal",
                "display_name": "Test",
                "executable": r"C:\test.exe",
                "persistence_policy": "invalid",
            })

    def test_to_dict_roundtrip(self):
        """Serialização preserva dados."""
        item = CatalogItem.from_dict({
            "item_id": "test-item",
            "type": "terminal",
            "display_name": "Test",
            "executable": r"C:\test.exe",
            "allowed_args": ["--flag"],
            "working_dir": r"C:\work",
            "requires_confirmation": True,
            "persistence_policy": "persist",
        })
        d = item.to_dict()
        self.assertEqual(d["item_id"], "test-item")
        self.assertEqual(d["type"], "terminal")
        self.assertEqual(d["allowed_args"], ["--flag"])
        self.assertTrue(d["requires_confirmation"])


class TestSessionInfo(unittest.TestCase):
    """Testes de SessionInfo."""

    def test_session_info_creation(self):
        """Criação básica de SessionInfo."""
        now = datetime.now()
        session = SessionInfo(
            session_id="sess-123",
            item_id="cmd-terminal",
            state=SessionState.RUNNING,
            pid=1234,
            exit_code=None,
            created_at=now,
            started_at=now,
            exited_at=None,
            cols=100,
            rows=30,
            buffer_bytes=65536,
            client_attached=True,
        )
        self.assertEqual(session.session_id, "sess-123")
        self.assertEqual(session.state, SessionState.RUNNING)
        self.assertEqual(session.pid, 1234)
        self.assertIsNone(session.exit_code)

    def test_to_dict(self):
        """Serialização para dict."""
        now = datetime.now()
        session = SessionInfo(
            session_id="sess-123",
            item_id="cmd-terminal",
            state=SessionState.EXITED,
            pid=1234,
            exit_code=0,
            created_at=now,
            started_at=now,
            exited_at=now,
            cols=100,
            rows=30,
            buffer_bytes=65536,
            client_attached=False,
        )
        d = session.to_dict()
        self.assertEqual(d["state"], "exited")
        self.assertEqual(d["exit_code"], 0)
        self.assertIsInstance(d["created_at"], str)


class TestHealthInfo(unittest.TestCase):
    """Testes de HealthInfo."""

    def test_health_info_creation(self):
        """Criação básica de HealthInfo."""
        health = HealthInfo(
            state=HealthState.READY,
            host_version="0.1.0-fase3.1",
            uptime_seconds=123.45,
            active_sessions=2,
            max_sessions=16,
            local_time="2026-12-04 10:00:00",
            components={"config": "loaded", "ipc": "ready"},
        )
        self.assertEqual(health.state, HealthState.READY)
        self.assertEqual(health.active_sessions, 2)

    def test_to_dict(self):
        """Serialização para dict."""
        health = HealthInfo(
            state=HealthState.STARTING,
            host_version="0.1.0-fase3.1",
            uptime_seconds=0.0,
            active_sessions=0,
            max_sessions=16,
            local_time="2026-12-04 10:00:00",
            components={},
        )
        d = health.to_dict()
        self.assertEqual(d["state"], "starting")
        self.assertEqual(d["host_version"], "0.1.0-fase3.1")


class TestValidateBool(unittest.TestCase):
    """Testes de _validate_bool."""

    def test_validate_bool_true(self):
        """Aceita True."""
        from aether_host.models import _validate_bool
        self.assertTrue(_validate_bool(True))

    def test_validate_bool_false(self):
        """Aceita False."""
        from aether_host.models import _validate_bool
        self.assertFalse(_validate_bool(False))

    def test_reject_string_true(self):
        """Rejeita string 'true'."""
        from aether_host.models import _validate_bool
        with self.assertRaises(ModelError):
            _validate_bool("true")

    def test_reject_string_false(self):
        """Rejeita string 'false'."""
        from aether_host.models import _validate_bool
        with self.assertRaises(ModelError):
            _validate_bool("false")

    def test_reject_int_zero(self):
        """Rejeita inteiro 0."""
        from aether_host.models import _validate_bool
        with self.assertRaises(ModelError):
            _validate_bool(0)

    def test_reject_int_one(self):
        """Rejeita inteiro 1."""
        from aether_host.models import _validate_bool
        with self.assertRaises(ModelError):
            _validate_bool(1)

    def test_reject_none(self):
        """Rejeita None."""
        from aether_host.models import _validate_bool
        with self.assertRaises(ModelError):
            _validate_bool(None)


class TestCatalogItemFromDictStrict(unittest.TestCase):
    """Testes de validação estrita de CatalogItem.from_dict."""

    def test_from_dict_valid_minimal(self):
        """Aceita dict válido com campos mínimos (inclui required)."""
        from aether_host.models import CatalogItem
        item = CatalogItem.from_dict({
            "item_id": "test",
            "type": "terminal",
            "display_name": "Test",
            "executable": "C:\\Windows\\System32\\cmd.exe",
            "requires_confirmation": True,
            "persistence_policy": "ephemeral",
        })
        self.assertEqual(item.item_id, "test")
        self.assertEqual(item.allowed_args, ())
        self.assertTrue(item.requires_confirmation)
        self.assertEqual(item.persistence_policy, "ephemeral")

    def test_from_dict_valid_full(self):
        """Aceita dict válido com todos os campos."""
        from aether_host.models import CatalogItem
        item = CatalogItem.from_dict({
            "item_id": "test",
            "type": "web",
            "display_name": "Test Web",
            "executable": "C:\\Program Files\\browser.exe",
            "allowed_args": ["--arg1", "--arg2"],
            "working_dir": "C:\\Temp",
            "requires_confirmation": True,
            "persistence_policy": "persist",
        })
        self.assertEqual(item.requires_confirmation, True)
        self.assertEqual(item.persistence_policy, "persist")

    def test_from_dict_reject_non_dict(self):
        """Rejeita entrada não-dict."""
        from aether_host.models import CatalogItem, ModelError
        with self.assertRaises(ModelError) as cm:
            CatalogItem.from_dict("not a dict")
        self.assertIn("deve ser um dicionário", str(cm.exception))

    def test_from_dict_reject_missing_required(self):
        """Rejeita campos obrigatórios ausentes."""
        from aether_host.models import CatalogItem, ModelError
        with self.assertRaises(ModelError) as cm:
            CatalogItem.from_dict({"item_id": "test"})
        self.assertIn("campos obrigatórios ausentes", str(cm.exception))
        self.assertIn("type", str(cm.exception))
        self.assertIn("display_name", str(cm.exception))
        self.assertIn("executable", str(cm.exception))

    def test_from_dict_reject_unknown_fields(self):
        """Rejeita campos desconhecidos."""
        from aether_host.models import CatalogItem, ModelError
        with self.assertRaises(ModelError) as cm:
            CatalogItem.from_dict({
                "item_id": "test",
                "type": "terminal",
                "display_name": "Test",
                "executable": "C:\\Windows\\System32\\cmd.exe",
                "unknown_field": "value",
            })
        self.assertIn("campos desconhecidos", str(cm.exception))
        self.assertIn("unknown_field", str(cm.exception))

    def test_from_dict_requires_confirmation_strict(self):
        """requires_confirmation deve ser booleano estrito."""
        from aether_host.models import CatalogItem, ModelError
        with self.assertRaises(ModelError) as cm:
            CatalogItem.from_dict({
                "item_id": "test",
                "type": "terminal",
                "display_name": "Test",
                "executable": "C:\\Windows\\System32\\cmd.exe",
                "requires_confirmation": "true",
            })
        self.assertIn("valor deve ser booleano", str(cm.exception))


if __name__ == "__main__":
    unittest.main()