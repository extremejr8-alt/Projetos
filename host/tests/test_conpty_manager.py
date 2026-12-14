"""
Testes para ConPTY Manager — Fase 3.5
"""

from __future__ import annotations

import time
import unittest

from aether_host.models import CatalogItem, ItemType
from aether_host.conpty_manager import (
    ConPtyManager,
    get_conpty_manager,
    reset_conpty_manager,
    BoundedOutputBuffer,
    AnsiProcessor,
    ConPtyManagerError,
    SessionNotFoundError,
    SessionClosedError,
)


class TestBoundedOutputBuffer(unittest.TestCase):
    """Testes para BoundedOutputBuffer."""

    def test_append_and_read(self):
        """Append e read básico."""
        buf = BoundedOutputBuffer(max_bytes=100)
        start, end = buf.append(b"hello")
        self.assertEqual(start, 0)
        self.assertEqual(end, 5)

        data, next_seq, truncated = buf.read_since(0)
        self.assertEqual(data, b"hello")
        self.assertEqual(next_seq, 5)
        self.assertFalse(truncated)

    def test_read_since_cursor(self):
        """Leitura a partir de cursor."""
        buf = BoundedOutputBuffer(max_bytes=100)
        buf.append(b"hello world")
        data, next_seq, truncated = buf.read_since(6)
        self.assertEqual(data, b"world")
        self.assertEqual(next_seq, 11)

    def test_truncation(self):
        """Truncamento quando cursor está antes do base_seq."""
        buf = BoundedOutputBuffer(max_bytes=10)
        buf.append(b"1234567890")  # 10 bytes
        buf.append(b"abcdef")      # 6 bytes, deve evictar primeiros
        # base_seq deve ser 6
        data, next_seq, truncated = buf.read_since(0)
        self.assertTrue(truncated)
        self.assertEqual(data, b"7890abcdef")

    def test_clear(self):
        """Clear do buffer."""
        buf = BoundedOutputBuffer(max_bytes=100)
        buf.append(b"hello")
        buf.clear()
        data, next_seq, truncated = buf.read_since(0)
        self.assertEqual(data, b"")
        self.assertEqual(next_seq, 5)  # total_bytes mantido


class TestAnsiProcessor(unittest.TestCase):
    """Testes para AnsiProcessor."""

    def test_cursor_movement(self):
        """Movimento de cursor via CSI."""
        ansi = AnsiProcessor(cols=80, rows=24)
        ansi.process(b"\x1b[10;20H")  # CUP para linha 10, col 20 (1-indexed)
        x, y = ansi.get_cursor_position()
        self.assertEqual(x, 19)  # 0-indexed
        self.assertEqual(y, 9)

    def test_sgr_colors(self):
        """SGR cores."""
        ansi = AnsiProcessor(cols=80, rows=24)
        ansi.process(b"\x1b[31m")  # Red foreground
        self.assertEqual(ansi._fg_color, 1)
        ansi.process(b"\x1b[42m")  # Green background
        self.assertEqual(ansi._bg_color, 2)

    def test_sgr_reset(self):
        """SGR reset."""
        ansi = AnsiProcessor(cols=80, rows=24)
        ansi.process(b"\x1b[31;42;1m")  # Red on green bold
        ansi.process(b"\x1b[0m")  # Reset
        self.assertEqual(ansi._fg_color, 7)
        self.assertEqual(ansi._bg_color, 0)
        self.assertFalse(ansi._bold)

    def test_resize(self):
        """Redimensionamento."""
        ansi = AnsiProcessor(cols=80, rows=24)
        ansi.process(b"\x1b[10;20H")
        ansi.resize(100, 30)
        self.assertEqual(ansi.cols, 100)
        self.assertEqual(ansi.rows, 30)
        x, y = ansi.get_cursor_position()
        self.assertEqual(x, 19)
        self.assertEqual(y, 9)

    def test_alternate_screen(self):
        """Alternate screen buffer."""
        ansi = AnsiProcessor(cols=80, rows=24)
        ansi.process(b"\x1b[?1049h")  # Enter alternate screen
        self.assertTrue(ansi._alternate_screen)
        ansi.process(b"\x1b[?1049l")  # Exit alternate screen
        self.assertFalse(ansi._alternate_screen)

    def test_erase_display(self):
        """Erase in Display."""
        ansi = AnsiProcessor(cols=10, rows=5)
        # Fill screen
        ansi.process(b"Hello World Test")
        ansi.process(b"\x1b[2J")  # Clear entire screen
        text = ansi.get_screen_text()
        # Should be mostly empty
        for line in text.split('\n'):
            self.assertEqual(line.strip(), '')

    def test_cursor_visibility(self):
        """Visibilidade do cursor."""
        ansi = AnsiProcessor(cols=80, rows=24)
        self.assertTrue(ansi._cursor_visible)
        ansi.process(b"\x1b[?25l")  # Hide cursor
        self.assertFalse(ansi._cursor_visible)
        ansi.process(b"\x1b[?25h")  # Show cursor
        self.assertTrue(ansi._cursor_visible)


class TestConPtyManager(unittest.TestCase):
    """Testes para ConPtyManager."""

    def setUp(self):
        reset_conpty_manager()
        self.cpm = ConPtyManager(max_sessions=10)

    def tearDown(self):
        self.cpm.shutdown_all()
        reset_conpty_manager()

    def _make_terminal_item(self, item_id: str = "test-term") -> CatalogItem:
        """Cria CatalogItem terminal para testes."""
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

    def test_launch_session(self):
        """Lança sessão ConPTY."""
        item = self._make_terminal_item()
        session = self.cpm.launch_session(item)
        self.assertIsNotNone(session.session_id)
        self.assertEqual(session.item_id, item.item_id)
        self.assertEqual(session.state, "running")
        self.assertIsNotNone(session.pid)

    def test_launch_non_terminal_fails(self):
        """Lança item não-terminal falha."""
        item = CatalogItem(
            item_id="web-app",
            item_type=ItemType.WEB,
            display_name="Web App",
            executable=r"C:\Windows\System32\cmd.exe",
            allowed_args=(),
            working_dir="",
            requires_confirmation=False,
            persistence_policy="ephemeral",
        )
        with self.assertRaises(ConPtyManagerError):
            self.cpm.launch_session(item)

    def test_get_session(self):
        """Obtém sessão por ID."""
        item = self._make_terminal_item()
        session = self.cpm.launch_session(item)
        session_id = session.session_id

        retrieved = self.cpm.get_session(session_id)
        self.assertIs(retrieved, session)

    def test_get_session_not_found(self):
        """Sessão inexistente falha."""
        with self.assertRaises(SessionNotFoundError):
            self.cpm.get_session("nonexistent")

    def test_list_sessions(self):
        """Lista sessões."""
        item1 = self._make_terminal_item("term-1")
        item2 = self._make_terminal_item("term-2")
        self.cpm.launch_session(item1)
        self.cpm.launch_session(item2)

        sessions = self.cpm.list_sessions()
        self.assertEqual(len(sessions), 2)

    def test_session_write_input(self):
        """Escrita de input na sessão."""
        item = self._make_terminal_item()
        session = self.cpm.launch_session(item)
        time.sleep(0.2)  # Aguardar inicialização

        written = session.write_input(b"echo hello\n")
        self.assertGreater(written, 0)

    def test_session_resize(self):
        """Redimensionamento da sessão."""
        item = self._make_terminal_item()
        session = self.cpm.launch_session(item, cols=80, rows=24)
        time.sleep(0.2)

        session.resize(100, 30)
        self.assertEqual(session.cols, 100)
        self.assertEqual(session.rows, 30)

    def test_session_read_output(self):
        """Leitura de saída da sessão."""
        item = self._make_terminal_item()
        session = self.cpm.launch_session(item)
        time.sleep(0.3)

        data, next_seq, truncated = session.read_output(0)
        # cmd.exe deve ter saída inicial
        self.assertIsInstance(data, bytes)

    def test_remove_session(self):
        """Remove sessão finalizada."""
        item = self._make_terminal_item()
        session = self.cpm.launch_session(item)
        session_id = session.session_id

        session.close(force_kill=True)
        self.cpm.remove_session(session_id)

        sessions = self.cpm.list_sessions()
        self.assertNotIn(session_id, [s.session_id for s in sessions])

    def test_shutdown_all(self):
        """Encerra todas as sessões."""
        item1 = self._make_terminal_item("term-1")
        item2 = self._make_terminal_item("term-2")
        self.cpm.launch_session(item1)
        self.cpm.launch_session(item2)

        self.assertEqual(self.cpm.active_count, 2)
        self.cpm.shutdown_all()
        self.assertEqual(self.cpm.active_count, 0)
        self.assertEqual(len(self.cpm.list_sessions()), 0)

    def test_max_sessions_limit(self):
        """Limite máximo de sessões."""
        cpm = ConPtyManager(max_sessions=2)
        try:
            item1 = self._make_terminal_item("term-1")
            item2 = self._make_terminal_item("term-2")
            item3 = self._make_terminal_item("term-3")

            cpm.launch_session(item1)
            cpm.launch_session(item2)

            with self.assertRaises(ConPtyManagerError):
                cpm.launch_session(item3)
        finally:
            cpm.shutdown_all()


class TestConPtyManagerSingleton(unittest.TestCase):
    """Testes para singleton do ConPtyManager."""

    def tearDown(self):
        reset_conpty_manager()

    def test_singleton_returns_same_instance(self):
        """get_conpty_manager retorna mesma instância."""
        cpm1 = get_conpty_manager()
        cpm2 = get_conpty_manager()
        self.assertIs(cpm1, cpm2)

    def test_reset_creates_new_instance(self):
        """reset_conpty_manager cria nova instância."""
        cpm1 = get_conpty_manager()
        reset_conpty_manager()
        cpm2 = get_conpty_manager()
        self.assertIsNot(cpm1, cpm2)

    def test_parameters_affect_first_instance_only(self):
        """Parâmetros afetam apenas primeira instância."""
        cpm1 = get_conpty_manager(max_sessions=5)
        reset_conpty_manager()
        cpm2 = get_conpty_manager(max_sessions=100)
        self.assertIsNot(cpm1, cpm2)


if __name__ == "__main__":
    unittest.main()