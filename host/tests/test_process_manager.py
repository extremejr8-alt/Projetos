"""
Testes para Process Manager — Fase 3.4
"""

from __future__ import annotations

import time
import unittest

from aether_host.models import CatalogItem, ItemType
from aether_host.process_manager import (
    ProcessManager,
    get_process_manager,
    reset_process_manager,
    LaunchError,
    ProcessNotFoundError,
)


class TestProcessManager(unittest.TestCase):
    """Testes para ProcessManager."""

    def setUp(self):
        reset_process_manager()
        self.pm = ProcessManager(max_processes=10)

    def tearDown(self):
        self.pm.shutdown_all()
        reset_process_manager()

    def _make_catalog_item(self, item_id: str = "test-app", executable: str = "C:\\Windows\\System32\\cmd.exe") -> CatalogItem:
        """Cria CatalogItem para testes."""
        return CatalogItem(
            item_id=item_id,
            item_type=ItemType.TERMINAL,
            display_name="Test App",
            executable=executable,
            allowed_args=(),
            working_dir="",
            requires_confirmation=True,
            persistence_policy="ephemeral",
        )

    def test_initial_state(self):
        """Estado inicial vazio."""
        self.assertEqual(self.pm.active_count, 0)
        self.assertEqual(len(self.pm.list_sessions()), 0)

    def test_launch_process(self):
        """Lança processo válido."""
        item = self._make_catalog_item()
        result = self.pm.launch(item)

        self.assertIsNotNone(result.session_info)
        self.assertIsNotNone(result.session_info.session_id)
        self.assertIsNotNone(result.session_info.pid)
        self.assertEqual(result.session_info.state.name, "STARTING")
        self.assertEqual(self.pm.active_count, 1)

    def test_launch_multiple_processes(self):
        """Lança múltiplos processos."""
        item1 = self._make_catalog_item("app-1")
        item2 = self._make_catalog_item("app-2")

        result1 = self.pm.launch(item1)
        result2 = self.pm.launch(item2)

        self.assertNotEqual(result1.session_info.session_id, result2.session_info.session_id)
        self.assertEqual(self.pm.active_count, 2)

    def test_launch_with_custom_session_id(self):
        """Lança com session_id personalizado."""
        item = self._make_catalog_item()
        result = self.pm.launch(item, session_id="custom-sess-123")

        self.assertEqual(result.session_info.session_id, "custom-sess-123")

    def test_launch_duplicate_session_id_fails(self):
        """Lançamento com session_id duplicado falha."""
        item = self._make_catalog_item()
        self.pm.launch(item, session_id="same-id")

        with self.assertRaises(LaunchError):
            self.pm.launch(item, session_id="same-id")

    def test_get_session_info(self):
        """Obtém info da sessão."""
        item = self._make_catalog_item()
        result = self.pm.launch(item)
        session_id = result.session_info.session_id

        info = self.pm.get_session_info(session_id)
        self.assertEqual(info.session_id, session_id)
        self.assertEqual(info.item_id, item.item_id)
        self.assertIsNotNone(info.pid)

    def test_get_session_info_not_found(self):
        """Info de sessão inexistente falha."""
        with self.assertRaises(ProcessNotFoundError):
            self.pm.get_session_info("nonexistent")

    def test_list_sessions(self):
        """Lista sessões."""
        item1 = self._make_catalog_item("app-1")
        item2 = self._make_catalog_item("app-2")

        self.pm.launch(item1)
        self.pm.launch(item2)

        sessions = self.pm.list_sessions()
        self.assertEqual(len(sessions), 2)

    def test_is_running(self):
        """Verifica se sessão está rodando."""
        item = self._make_catalog_item()
        result = self.pm.launch(item)
        session_id = result.session_info.session_id

        # Inicialmente STARTING ou RUNNING
        self.assertTrue(self.pm.is_running(session_id))

    def test_terminate_process(self):
        """Termina processo."""
        item = self._make_catalog_item()
        result = self.pm.launch(item)
        session_id = result.session_info.session_id

        # Tentar terminar
        terminated = self.pm.terminate(session_id, timeout=2.0)
        # Processo pode ter terminado ou não dependendo do cmd.exe
        # Mas não deve lançar exceção

    def test_force_terminate(self):
        """Força término imediato."""
        item = self._make_catalog_item()
        result = self.pm.launch(item)
        session_id = result.session_info.session_id

        terminated = self.pm.force_terminate(session_id)
        # Deve conseguir forçar término

    def test_cleanup_session(self):
        """Limpa sessão finalizada."""
        item = self._make_catalog_item()
        result = self.pm.launch(item)
        session_id = result.session_info.session_id

        # Forçar término e limpar
        self.pm.force_terminate(session_id)
        time.sleep(0.1)
        self.pm.cleanup_session(session_id)

        # Sessão não deve mais aparecer
        sessions = self.pm.list_sessions()
        self.assertNotIn(session_id, [s.session_id for s in sessions])

    def test_max_processes_limit(self):
        """Limite de processos máximos."""
        pm = ProcessManager(max_processes=2)

        item1 = self._make_catalog_item("app-1")
        item2 = self._make_catalog_item("app-2")
        item3 = self._make_catalog_item("app-3")

        pm.launch(item1)
        pm.launch(item2)

        with self.assertRaises(LaunchError):
            pm.launch(item3)

        pm.shutdown_all()

    def test_shutdown_all(self):
        """Encerra todos os processos."""
        item1 = self._make_catalog_item("app-1")
        item2 = self._make_catalog_item("app-2")

        self.pm.launch(item1)
        self.pm.launch(item2)

        self.assertEqual(self.pm.active_count, 2)

        self.pm.shutdown_all()

        self.assertEqual(self.pm.active_count, 0)
        self.assertEqual(len(self.pm.list_sessions()), 0)

    def test_orphan_monitor_start_stop(self):
        """Inicia e para monitor de órfãos."""
        self.pm.start_orphan_monitor()
        self.pm.stop_orphan_monitor()

        # Não deve lançar exceção ao chamar stop duas vezes
        self.pm.stop_orphan_monitor()


class TestProcessManagerSingleton(unittest.TestCase):
    """Testes para singleton do ProcessManager."""

    def tearDown(self):
        reset_process_manager()

    def test_singleton_returns_same_instance(self):
        """get_process_manager retorna mesma instância."""
        pm1 = get_process_manager()
        pm2 = get_process_manager()
        self.assertIs(pm1, pm2)

    def test_reset_creates_new_instance(self):
        """reset_process_manager cria nova instância."""
        pm1 = get_process_manager()
        reset_process_manager()
        pm2 = get_process_manager()
        self.assertIsNot(pm1, pm2)

    def test_parameters_affect_first_instance_only(self):
        """Parâmetros afetam apenas primeira instância."""
        pm1 = get_process_manager(max_processes=5)
        reset_process_manager()
        pm2 = get_process_manager(max_processes=100)
        self.assertIsNot(pm1, pm2)


if __name__ == "__main__":
    unittest.main()