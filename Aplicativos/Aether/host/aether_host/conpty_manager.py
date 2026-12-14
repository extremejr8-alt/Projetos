"""
ConPTY Manager do Aether Host — Fase 3.5
Sessões persistentes de terminal usando ConPTY, ring buffer, redimensionamento, reconexão, sequências ANSI.
Integração com Process Manager existente.
Apenas Python 3.15 stdlib + ctypes.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional

from aether_host.models import (
    ItemType,
    SessionState,
    SessionInfo,
    CatalogItem,
)
from aether_host.process_manager import (
    ProcessManager,
    get_process_manager,
    ProcessLaunchResult,
    LaunchError,
    ProcessNotFoundError,
    JobObjectError,
)
from aether_host.win32 import (
    # Constants
    EXTENDED_STARTUPINFO_PRESENT,
    STARTF_USESTDHANDLES,
    CREATE_SUSPENDED,
    CREATE_UNICODE_ENVIRONMENT,
    CREATE_NEW_PROCESS_GROUP,
    PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
    PIPE_ACCESS_INBOUND,
    PIPE_ACCESS_OUTBOUND,
    PIPE_ACCESS_DUPLEX,
    PIPE_TYPE_BYTE,
    PIPE_READMODE_BYTE,
    PIPE_WAIT,
    PIPE_UNLIMITED_INSTANCES,
    WAIT_OBJECT_0,
    WAIT_TIMEOUT,
    INFINITE,
    STILL_ACTIVE,
    PROCESS_TERMINATE,
    PROCESS_QUERY_LIMITED_INFORMATION,
    SYNCHRONIZE,
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    JOB_OBJECT_LIMIT_BREAKAWAY_OK,
    JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK,
    JobObjectExtendedLimitInformation,
    # Structures
    COORD,
    SECURITY_ATTRIBUTES,
    STARTUPINFOW,
    STARTUPINFOEXW,
    PROCESS_INFORMATION,
    JOBOBJECT_BASIC_LIMIT_INFORMATION,
    IO_COUNTERS,
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
    HPCON,
    # Functions
    CreatePseudoConsole,
    ResizePseudoConsole,
    ClosePseudoConsole,
    CreatePipe,
    ReadFile,
    WriteFile,
    InitializeProcThreadAttributeList,
    UpdateProcThreadAttribute,
    DeleteProcThreadAttributeList,
    CreateProcessW,
    OpenProcess,
    GetExitCodeProcess,
    TerminateProcess,
    WaitForSingleObject,
    CloseHandle,
    ResumeThread,
    CreateJobObjectW,
    SetInformationJobObject,
    AssignProcessToJobObject,
    TerminateJobObject,
    kernel32,
)


# =============================================================================
# EXCEÇÕES
# =============================================================================


class ConPtyManagerError(Exception):
    """Erro base do ConPtyManager."""
    pass


class ConPtyCreationError(ConPtyManagerError):
    """Erro ao criar pseudoconsole."""
    pass


class ConPtyResizeError(ConPtyManagerError):
    """Erro ao redimensionar pseudoconsole."""
    pass


class SessionNotFoundError(ConPtyManagerError):
    """Sessão ConPTY não encontrada."""
    pass


class SessionClosedError(ConPtyManagerError):
    """Sessão já fechada."""
    pass


# =============================================================================
# RING BUFFER (BOUNDED OUTPUT BUFFER)
# =============================================================================


class BoundedOutputBuffer:
    """
    Ring buffer thread-safe com cursores monotônicos de bytes.

    Mantém histórico limitado de saída do terminal para reconexão.
    """

    def __init__(self, max_bytes: int = 65536) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self._chunks: deque[bytes] = deque()
        self._current_bytes = 0
        self._base_seq = 0
        self._total_bytes = 0
        self._lock = threading.RLock()

    def append(self, data: bytes) -> tuple[int, int]:
        """Adiciona dados ao buffer. Retorna (start_seq, end_seq)."""
        if not data:
            with self._lock:
                return self._total_bytes, self._total_bytes
        with self._lock:
            start_seq = self._total_bytes
            if len(data) >= self.max_bytes:
                # Dados maiores que buffer: manter apenas o final
                tail = data[-self.max_bytes:]
                self._chunks.clear()
                self._chunks.append(tail)
                self._current_bytes = len(tail)
                self._total_bytes += len(data)
                self._base_seq = self._total_bytes - self._current_bytes
            else:
                self._chunks.append(data)
                self._current_bytes += len(data)
                self._total_bytes += len(data)
                # Evict chunks antigos se exceder limite - remove apenas o necessário
                while self._current_bytes > self.max_bytes and self._chunks:
                    first_chunk = self._chunks[0]
                    excess = self._current_bytes - self.max_bytes
                    if len(first_chunk) <= excess:
                        # Remover chunk inteiro
                        self._chunks.popleft()
                        self._current_bytes -= len(first_chunk)
                        self._base_seq += len(first_chunk)
                    else:
                        # Remover apenas o prefixo do primeiro chunk
                        self._chunks[0] = first_chunk[excess:]
                        self._current_bytes -= excess
                        self._base_seq += excess
            return start_seq, self._total_bytes

    def read_since(self, since_seq: int) -> tuple[bytes, int, bool]:
        """
        Lê dados desde um cursor.
        Retorna (data, next_seq, truncated).
        """
        with self._lock:
            if since_seq < 0:
                since_seq = 0
            if since_seq >= self._total_bytes:
                return b"", self._total_bytes, False
            truncated = since_seq < self._base_seq
            effective_seq = max(since_seq, self._base_seq)
            offset = effective_seq - self._base_seq
            joined = b"".join(self._chunks)
            return joined[offset:], self._total_bytes, truncated

    def clear(self) -> None:
        with self._lock:
            self._chunks.clear()
            self._current_bytes = 0
            self._base_seq = self._total_bytes

    def stats(self) -> tuple[int, int, int]:
        """Retorna (current_bytes, base_seq, total_bytes)."""
        with self._lock:
            return self._current_bytes, self._base_seq, self._total_bytes


# =============================================================================
# ANSI SEQUENCE HANDLER
# =============================================================================


class AnsiProcessor:
    """
    Processador de sequências ANSI para terminal.
    Mantém estado do cursor, modo de tela, cores, etc.
    """

    def __init__(self, cols: int = 80, rows: int = 24) -> None:
        self.cols = cols
        self.rows = rows
        self._cursor_x = 0
        self._cursor_y = 0
        self._saved_cursor_x = 0
        self._saved_cursor_y = 0
        self._fg_color = 7  # default white
        self._bg_color = 0  # default black
        self._bold = False
        self._italic = False
        self._underline = False
        self._reverse = False
        self._alternate_screen = False
        self._cursor_visible = True
        self._lock = threading.RLock()
        # Buffer de tela virtual (para alternate screen)
        self._main_buffer: list[list[tuple[str, int, int, bool, bool, bool, bool]]] = []
        self._alt_buffer: list[list[tuple[str, int, int, bool, bool, bool, bool]]] = []
        self._init_buffers()

    def _init_buffers(self) -> None:
        """Inicializa buffers de tela."""
        self._main_buffer = [[(' ', self._fg_color, self._bg_color, False, False, False, False) for _ in range(self.cols)] for _ in range(self.rows)]
        self._alt_buffer = [[(' ', self._fg_color, self._bg_color, False, False, False, False) for _ in range(self.cols)] for _ in range(self.rows)]

    def resize(self, cols: int, rows: int) -> None:
        """Redimensiona buffers virtuais."""
        with self._lock:
            old_cols, old_rows = self.cols, self.rows
            self.cols = cols
            self.rows = rows

            # Redimensionar main buffer
            new_main = []
            for y in range(rows):
                row = []
                for x in range(cols):
                    if y < old_rows and x < old_cols:
                        row.append(self._main_buffer[y][x])
                    else:
                        row.append((' ', self._fg_color, self._bg_color, False, False, False, False))
                new_main.append(row)
            self._main_buffer = new_main

            # Redimensionar alt buffer
            new_alt = []
            for y in range(rows):
                row = []
                for x in range(cols):
                    if y < old_rows and x < old_cols:
                        row.append(self._alt_buffer[y][x])
                    else:
                        row.append((' ', self._fg_color, self._bg_color, False, False, False, False))
                new_alt.append(row)
            self._alt_buffer = new_alt

            # Clamp cursor
            self._cursor_x = min(self._cursor_x, cols - 1)
            self._cursor_y = min(self._cursor_y, rows - 1)

    def process(self, data: bytes) -> None:
        """Processa bytes de saída ANSI e atualiza estado virtual."""
        # Decodificar como UTF-8, ignorando erros
        text = data.decode('utf-8', errors='replace')
        i = 0
        while i < len(text):
            ch = text[i]
            if ch == '\x1b' and i + 1 < len(text):
                # Possível escape sequence
                next_ch = text[i + 1]
                if next_ch == '[':
                    # CSI sequence
                    i += 2
                    params = []
                    param_str = ''
                    private_mode = False
                    while i < len(text):
                        c = text[i]
                        if c.isdigit() or c == ';':
                            param_str += c
                            i += 1
                        elif c == '?' and not param_str:
                            # Private mode prefix (e.g., ?1049h, ?25l)
                            private_mode = True
                            i += 1
                        else:
                            # Final byte
                            params = [int(p) if p else 0 for p in param_str.split(';')] if param_str else [0]
                            self._handle_csi(c, params, private_mode)
                            i += 1
                            break
                    continue
                elif next_ch == ']':
                    # OSC sequence (Operating System Command) - ignorar por enquanto
                    i += 2
                    while i < len(text) and text[i] not in ('\x07', '\x1b'):
                        i += 1
                    if i < len(text):
                        i += 1
                    continue
                elif next_ch in ('7', '8', 'D', 'E', 'M', 'H', 'Z', 'c'):
                    # Single-char escapes
                    self._handle_single_char_escape(next_ch)
                    i += 2
                    continue
            else:
                # Character normal
                self._put_char(ch)
                i += 1

    def _handle_csi(self, final: str, params: list[int], private_mode: bool = False) -> None:
        """Processa CSI (Control Sequence Introducer) sequences."""
        with self._lock:
            if final == 'A':  # CUU - Cursor Up
                n = params[0] if params else 1
                self._cursor_y = max(0, self._cursor_y - n)
            elif final == 'B':  # CUD - Cursor Down
                n = params[0] if params else 1
                self._cursor_y = min(self.rows - 1, self._cursor_y + n)
            elif final == 'C':  # CUF - Cursor Forward
                n = params[0] if params else 1
                self._cursor_x = min(self.cols - 1, self._cursor_x + n)
            elif final == 'D':  # CUB - Cursor Backward
                n = params[0] if params else 1
                self._cursor_x = max(0, self._cursor_x - n)
            elif final == 'H' or final == 'f':  # CUP/HVP - Cursor Position
                row = (params[0] - 1) if params else 0
                col = (params[1] - 1) if len(params) > 1 else 0
                self._cursor_y = max(0, min(self.rows - 1, row))
                self._cursor_x = max(0, min(self.cols - 1, col))
            elif final == 'J':  # ED - Erase in Display
                n = params[0] if params else 0
                self._erase_in_display(n)
            elif final == 'K':  # EL - Erase in Line
                n = params[0] if params else 0
                self._erase_in_line(n)
            elif final == 'm':  # SGR - Select Graphic Rendition
                self._handle_sgr(params)
            elif final == 's':  # SCP - Save Cursor Position
                self._saved_cursor_x = self._cursor_x
                self._saved_cursor_y = self._cursor_y
            elif final == 'u':  # RCP - Restore Cursor Position
                self._cursor_x = self._saved_cursor_x
                self._cursor_y = self._saved_cursor_y
            elif final == 'h':  # SM - Set Mode
                self._handle_set_mode(params, True, private_mode)
            elif final == 'l':  # RM - Reset Mode
                self._handle_set_mode(params, False, private_mode)
            elif final == 'r':  # DECSTBM - Set Scrolling Region
                pass  # Not implemented
            elif final == 'n':  # DSR - Device Status Report
                pass  # Not implemented

    def _handle_single_char_escape(self, ch: str) -> None:
        """Processa single-char escape sequences."""
        with self._lock:
            if ch == '7':  # DECSC - Save Cursor
                self._saved_cursor_x = self._cursor_x
                self._saved_cursor_y = self._cursor_y
            elif ch == '8':  # DECRC - Restore Cursor
                self._cursor_x = self._saved_cursor_x
                self._cursor_y = self._saved_cursor_y
            elif ch == 'D':  # IND - Index (scroll down)
                self._cursor_y = min(self.rows - 1, self._cursor_y + 1)
            elif ch == 'E':  # NEL - Next Line
                self._cursor_x = 0
                self._cursor_y = min(self.rows - 1, self._cursor_y + 1)
            elif ch == 'M':  # RI - Reverse Index
                self._cursor_y = max(0, self._cursor_y - 1)
            elif ch == 'H':  # HTS - Horizontal Tab Set
                pass
            elif ch == 'Z':  # CBT - Cursor Backward Tabulation
                pass
            elif ch == 'c':  # RIS - Reset to Initial State
                self._reset_state()

    def _handle_sgr(self, params: list[int]) -> None:
        """Processa SGR (Select Graphic Rendition)."""
        i = 0
        while i < len(params):
            p = params[i]
            if p == 0:  # Reset
                self._fg_color = 7
                self._bg_color = 0
                self._bold = False
                self._italic = False
                self._underline = False
                self._reverse = False
            elif p == 1:
                self._bold = True
            elif p == 3:
                self._italic = True
            elif p == 4:
                self._underline = True
            elif p == 7:
                self._reverse = True
            elif 30 <= p <= 37:
                self._fg_color = p - 30
            elif 40 <= p <= 47:
                self._bg_color = p - 40
            elif p == 39:
                self._fg_color = 7
            elif p == 49:
                self._bg_color = 0
            elif p == 22:
                self._bold = False
            elif p == 23:
                self._italic = False
            elif p == 24:
                self._underline = False
            elif p == 27:
                self._reverse = False
            elif 90 <= p <= 97:
                self._fg_color = p - 90 + 8
            elif 100 <= p <= 107:
                self._bg_color = p - 100 + 8
            i += 1

    def _handle_set_mode(self, params: list[int], set_mode: bool, private_mode: bool = False) -> None:
        """Processa SM/RM (Set/Reset Mode)."""
        for p in params:
            if private_mode:
                if p == 25:  # DECTCEM - Show/Hide Cursor (private mode ?25h/?25l)
                    self._cursor_visible = set_mode
                elif p == 1049 or p == 47 or p == 1047:  # Alternate Screen Buffer (private mode ?1049h/?1049l)
                    self._alternate_screen = set_mode
            else:
                # Non-private mode sequences
                if p == 25:  # DECTCEM - Show/Hide Cursor (standard mode, rarely used)
                    self._cursor_visible = set_mode

    def _erase_in_display(self, n: int) -> None:
        """ED - Erase in Display."""
        buffer = self._alt_buffer if self._alternate_screen else self._main_buffer
        if n == 0:  # Cursor to end
            for y in range(self._cursor_y, self.rows):
                start_x = self._cursor_x if y == self._cursor_y else 0
                for x in range(start_x, self.cols):
                    buffer[y][x] = (' ', self._fg_color, self._bg_color, False, False, False, False)
        elif n == 1:  # Start to cursor
            for y in range(0, self._cursor_y + 1):
                end_x = self._cursor_x + 1 if y == self._cursor_y else self.cols
                for x in range(0, end_x):
                    buffer[y][x] = (' ', self._fg_color, self._bg_color, False, False, False, False)
        elif n == 2 or n == 3:  # Entire screen
            for y in range(self.rows):
                for x in range(self.cols):
                    buffer[y][x] = (' ', self._fg_color, self._bg_color, False, False, False, False)
            if n == 3:
                self._scrollback_clear()

    def _erase_in_line(self, n: int) -> None:
        """EL - Erase in Line."""
        buffer = self._alt_buffer if self._alternate_screen else self._main_buffer
        if n == 0:  # Cursor to end
            for x in range(self._cursor_x, self.cols):
                buffer[self._cursor_y][x] = (' ', self._fg_color, self._bg_color, False, False, False, False)
        elif n == 1:  # Start to cursor
            for x in range(0, self._cursor_x + 1):
                buffer[self._cursor_y][x] = (' ', self._fg_color, self._bg_color, False, False, False, False)
        elif n == 2:  # Entire line
            for x in range(self.cols):
                buffer[self._cursor_y][x] = (' ', self._fg_color, self._bg_color, False, False, False, False)

    def _put_char(self, ch: str) -> None:
        """Coloca caractere na posição do cursor."""
        if ch in ('\r', '\n', '\t', '\b', '\x07', '\x08'):
            self._handle_control_char(ch)
            return

        buffer = self._alt_buffer if self._alternate_screen else self._main_buffer
        if 0 <= self._cursor_y < self.rows and 0 <= self._cursor_x < self.cols:
            buffer[self._cursor_y][self._cursor_x] = (
                ch, self._fg_color, self._bg_color, self._bold, self._italic, self._underline, self._reverse
            )
        self._cursor_x += 1
        if self._cursor_x >= self.cols:
            self._cursor_x = 0
            self._cursor_y += 1
            if self._cursor_y >= self.rows:
                self._cursor_y = self.rows - 1
                self._scroll_up()

    def _handle_control_char(self, ch: str) -> None:
        """Processa caracteres de controle."""
        if ch == '\r':  # CR
            self._cursor_x = 0
        elif ch == '\n':  # LF
            self._cursor_y += 1
            if self._cursor_y >= self.rows:
                self._cursor_y = self.rows - 1
                self._scroll_up()
        elif ch == '\t':  # HT
            self._cursor_x = min(self.cols - 1, ((self._cursor_x // 8) + 1) * 8)
        elif ch == '\b':  # BS
            self._cursor_x = max(0, self._cursor_x - 1)
        elif ch == '\x07':  # BEL
            pass  # Bell
        elif ch == '\x08':  # BS (alias)
            self._cursor_x = max(0, self._cursor_x - 1)

    def _scroll_up(self) -> None:
        """Scroll buffer up by one line."""
        buffer = self._alt_buffer if self._alternate_screen else self._main_buffer
        buffer.pop(0)
        buffer.append([(' ', self._fg_color, self._bg_color, False, False, False, False) for _ in range(self.cols)])

    def _scrollback_clear(self) -> None:
        """Limpa scrollback (não implementado completamente)."""
        pass

    def _reset_state(self) -> None:
        """Reseta estado do processador ANSI."""
        self._cursor_x = 0
        self._cursor_y = 0
        self._saved_cursor_x = 0
        self._saved_cursor_y = 0
        self._fg_color = 7
        self._bg_color = 0
        self._bold = False
        self._italic = False
        self._underline = False
        self._reverse = False
        self._alternate_screen = False
        self._cursor_visible = True
        self._init_buffers()

    def get_screen_text(self) -> str:
        """Retorna texto da tela atual para debug/snapshot."""
        buffer = self._alt_buffer if self._alternate_screen else self._main_buffer
        lines = []
        for row in buffer:
            line = ''.join(cell[0] for cell in row).rstrip()
            lines.append(line)
        return '\n'.join(lines)

    def get_cursor_position(self) -> tuple[int, int]:
        """Retorna posição do cursor (x, y)."""
        return (self._cursor_x, self._cursor_y)


# =============================================================================
# CONPTY SESSION
# =============================================================================


@dataclass
class ConPtySessionRecord:
    """Registro interno de sessão ConPTY."""
    session_id: str
    item_id: str
    catalog_item: CatalogItem
    cols: int
    rows: int
    buffer_bytes: int
    created_at: datetime
    started_at: Optional[datetime] = None
    exited_at: Optional[datetime] = None
    exit_code: Optional[int] = None

    # ConPTY handles
    hpc: Optional[int] = None
    pipe_in_write: Optional[int] = None
    pipe_out_read: Optional[int] = None

    # Process handles (do ProcessManager)
    process_handle: Optional[int] = None
    job_handle: Optional[int] = None
    pid: Optional[int] = None

    # Threads
    reader_thread: Optional[threading.Thread] = None
    waiter_thread: Optional[threading.Thread] = None

    # State
    state: str = "starting"
    closed: bool = False
    client_attached: bool = False
    client_cursor: int = 0

    # Buffer e ANSI
    output_buffer: BoundedOutputBuffer = field(default_factory=lambda: BoundedOutputBuffer(65536))
    ansi_processor: Optional[AnsiProcessor] = None

    # Callbacks
    on_output: Optional[Callable[[str, int, bytes], None]] = None
    on_exit: Optional[Callable[[str, Optional[int]], None]] = None
    on_resize: Optional[Callable[[str, int, int], None]] = None


class ConPtySession:
    """Sessão ConPTY de alto nível."""

    def __init__(self, record: ConPtySessionRecord):
        self._record = record
        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._stream_lock = threading.RLock()  # Serializa buffer append + subscriber emit

    @property
    def session_id(self) -> str:
        return self._record.session_id

    @property
    def item_id(self) -> str:
        return self._record.item_id

    @property
    def state(self) -> str:
        with self._lock:
            return self._record.state

    @property
    def pid(self) -> Optional[int]:
        with self._lock:
            return self._record.pid

    @property
    def exit_code(self) -> Optional[int]:
        with self._lock:
            return self._record.exit_code

    @property
    def cols(self) -> int:
        with self._lock:
            return self._record.cols

    @property
    def rows(self) -> int:
        with self._lock:
            return self._record.rows

    @property
    def client_attached(self) -> bool:
        with self._lock:
            return self._record.client_attached

    @client_attached.setter
    def client_attached(self, value: bool) -> None:
        with self._lock:
            self._record.client_attached = value

    @property
    def client_cursor(self) -> int:
        with self._lock:
            return self._record.client_cursor

    @client_cursor.setter
    def client_cursor(self, value: int) -> None:
        with self._lock:
            self._record.client_cursor = value

    def start(self) -> None:
        """Inicia a sessão ConPTY (chamado após launch do ProcessManager)."""
        with self._lock:
            if self._record.state != "starting":
                raise ConPtyManagerError(f"Sessão não está em estado starting: {self._record.state}")

            # Criar pipes para ConPTY
            pipe_in_read = ctypes.wintypes.HANDLE()
            pipe_in_write = ctypes.wintypes.HANDLE()
            pipe_out_read = ctypes.wintypes.HANDLE()
            pipe_out_write = ctypes.wintypes.HANDLE()

            sa = SECURITY_ATTRIBUTES()
            sa.nLength = ctypes.sizeof(sa)
            sa.lpSecurityDescriptor = None
            sa.bInheritHandle = True

            if not CreatePipe(ctypes.byref(pipe_in_read), ctypes.byref(pipe_in_write), ctypes.byref(sa), 0):
                raise ConPtyCreationError(f"CreatePipe (in) falhou: {ctypes.GetLastError()}")
            if not CreatePipe(ctypes.byref(pipe_out_read), ctypes.byref(pipe_out_write), ctypes.byref(sa), 0):
                err = ctypes.GetLastError()
                CloseHandle(pipe_in_read)
                CloseHandle(pipe_in_write)
                raise ConPtyCreationError(f"CreatePipe (out) falhou: {err}")

            # Criar pseudoconsole
            coord = COORD(X=self._record.cols, Y=self._record.rows)
            hpc = HPCON()
            hr = CreatePseudoConsole(coord, pipe_in_read, pipe_out_write, 0, ctypes.byref(hpc))
            CloseHandle(pipe_in_read)
            CloseHandle(pipe_out_write)

            if hr != 0:
                CloseHandle(pipe_in_write)
                CloseHandle(pipe_out_read)
                raise ConPtyCreationError(f"CreatePseudoConsole falhou HRESULT=0x{hr & 0xFFFFFFFF:08X}")

            self._record.hpc = int(hpc.value)
            self._record.pipe_in_write = int(pipe_in_write.value)
            self._record.pipe_out_read = int(pipe_out_read.value)

            # Inicializar ANSI processor
            self._record.ansi_processor = AnsiProcessor(self._record.cols, self._record.rows)

            # Spawn child process via ProcessManager
            self._spawn_child()

            self._record.state = "running"
            self._record.started_at = datetime.now()

            # Iniciar threads de leitura e espera
            self._record.reader_thread = threading.Thread(
                target=self._read_loop,
                name=f"conpty-read-{self._record.session_id[:8]}",
                daemon=True,
            )
            self._record.waiter_thread = threading.Thread(
                target=self._wait_loop,
                name=f"conpty-wait-{self._record.session_id[:8]}",
                daemon=True,
            )
            self._record.reader_thread.start()
            self._record.waiter_thread.start()

    def _spawn_child(self) -> None:
        """Faz spawn do processo filho usando o ProcessManager."""
        pm = get_process_manager()
        catalog_item = self._record.catalog_item

        # Preparar command line
        executable = catalog_item.executable
        args = " ".join(catalog_item.allowed_args) if catalog_item.allowed_args else ""
        cmd_line = f'"{executable}" {args}'.strip() if args else f'"{executable}"'

        working_dir = catalog_item.working_dir if catalog_item.working_dir else None

        # Criar Job Object
        job_handle = self._create_job_object()
        if not job_handle:
            raise JobObjectError("Falha ao criar Job Object")

        try:
            self._configure_job_object(job_handle)

            # Criar processo com ConPTY
            process_handle, pid = self._create_process_with_conpty(
                executable, cmd_line, working_dir, self._record.hpc
            )
            if not process_handle:
                raise LaunchError("Falha ao criar processo ConPTY")

            # Atribuir ao Job Object
            if not AssignProcessToJobObject(job_handle, process_handle):
                error = ctypes.GetLastError()
                CloseHandle(process_handle)
                CloseHandle(job_handle)
                raise JobObjectError(f"Falha ao atribuir processo ao job: {error}")

            self._record.process_handle = process_handle
            self._record.job_handle = job_handle
            self._record.pid = pid

        except Exception:
            if job_handle:
                CloseHandle(job_handle)
            raise

    def _create_job_object(self) -> int:
        sa = SECURITY_ATTRIBUTES()
        sa.nLength = ctypes.sizeof(sa)
        sa.lpSecurityDescriptor = None
        sa.bInheritHandle = False

        handle = CreateJobObjectW(ctypes.byref(sa), None)
        if not handle:
            raise JobObjectError(f"CreateJobObjectW falhou: {ctypes.GetLastError()}")
        return int(handle)

    def _configure_job_object(self, job_handle: int) -> None:
        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE |
            JOB_OBJECT_LIMIT_BREAKAWAY_OK |
            JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK
        )

        result = SetInformationJobObject(
            job_handle,
            JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not result:
            raise JobObjectError(f"SetInformationJobObject falhou: {ctypes.GetLastError()}")

    def _create_process_with_conpty(
        self,
        executable: str,
        cmd_line: str,
        working_dir: Optional[str],
        hpc: int,
    ) -> tuple[int, int]:
        """Cria processo com ConPTY attribute."""
        attr_size = ctypes.c_size_t(0)
        InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attr_size))
        attr_buf = (ctypes.c_byte * attr_size.value)()
        if not InitializeProcThreadAttributeList(attr_buf, 1, 0, ctypes.byref(attr_size)):
            raise ctypes.WinError(ctypes.get_last_error())

        hpc_val = ctypes.c_void_p(hpc)
        if not UpdateProcThreadAttribute(
            attr_buf,
            0,
            PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
            hpc_val,
            ctypes.sizeof(HPCON),
            None,
            None,
        ):
            DeleteProcThreadAttributeList(attr_buf)
            raise ctypes.WinError(ctypes.get_last_error())

        si = STARTUPINFOEXW()
        si.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
        si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        si.StartupInfo.hStdInput = None
        si.StartupInfo.hStdOutput = None
        si.StartupInfo.hStdError = None
        si.lpAttributeList = ctypes.cast(attr_buf, ctypes.c_void_p)

        pi = PROCESS_INFORMATION()
        cmd_buf = ctypes.create_unicode_buffer(cmd_line)
        cwd_w = ctypes.c_wchar_p(working_dir) if working_dir else None
        exe_w = ctypes.c_wchar_p(executable)

        creation_flags = EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT | CREATE_SUSPENDED | CREATE_NEW_PROCESS_GROUP

        success = CreateProcessW(
            exe_w,
            cmd_buf,
            None,
            None,
            False,
            creation_flags,
            None,
            cwd_w,
            ctypes.byref(si),
            ctypes.byref(pi),
        )

        if not success:
            DeleteProcThreadAttributeList(attr_buf)
            error = ctypes.GetLastError()
            raise LaunchError(f"CreateProcessW falhou: {error}")

        # Resume thread
        if ResumeThread(pi.hThread) == 0xFFFFFFFF:
            err = ctypes.GetLastError()
            CloseHandle(pi.hThread)
            CloseHandle(pi.hProcess)
            DeleteProcThreadAttributeList(attr_buf)
            raise ctypes.WinError(err)

        # Fechar thread handle
        CloseHandle(pi.hThread)

        DeleteProcThreadAttributeList(attr_buf)

        return int(pi.hProcess), int(pi.dwProcessId)

    def _read_loop(self) -> None:
        """Loop de leitura da saída do pseudoconsole."""
        buf = ctypes.create_string_buffer(4096)
        bytes_read = ctypes.wintypes.DWORD(0)

        while True:
            with self._lock:
                handle = self._record.pipe_out_read
                closed = self._record.closed

            if not handle or closed:
                break

            ok = ReadFile(handle, buf, 4096, ctypes.byref(bytes_read), None)
            if not ok or bytes_read.value == 0:
                break

            chunk = buf.raw[:bytes_read.value]

            # Processar ANSI
            if self._record.ansi_processor:
                self._record.ansi_processor.process(chunk)

            # Adicionar ao ring buffer
            with self._stream_lock:
                start_seq, _ = self._record.output_buffer.append(chunk)
                if self._record.on_output is not None:
                    try:
                        self._record.on_output(self._record.session_id, start_seq, chunk)
                    except Exception:
                        pass

    def _wait_loop(self) -> None:
        """Loop de espera do processo filho."""
        with self._lock:
            h_proc = self._record.process_handle

        if not h_proc:
            return

        WaitForSingleObject(h_proc, INFINITE)
        code = ctypes.wintypes.DWORD(STILL_ACTIVE)
        GetExitCodeProcess(h_proc, ctypes.byref(code))

        with self._stream_lock:
            with self._lock:
                self._record.exit_code = int(code.value)
                if not self._record.closed:
                    self._record.state = "exited"
                    self._record.exited_at = datetime.now()
                    if self._record.hpc is not None:
                        hpc = self._record.hpc
                        self._record.hpc = None
                        ClosePseudoConsole(HPCON(hpc))

            if self._record.on_exit is not None and not self._record.closed:
                try:
                    self._record.on_exit(self._record.session_id, self._record.exit_code)
                except Exception:
                    pass

    def write_input(self, data: bytes) -> int:
        """Escreve input no pseudoconsole."""
        if not data:
            return 0
        with self._lock:
            if self._record.closed or self._record.state != "running" or not self._record.pipe_in_write:
                raise SessionClosedError("Sessão não está aceitando input")
            handle = self._record.pipe_in_write

        written_total = 0
        with self._write_lock:
            view = memoryview(data)
            while written_total < len(data):
                chunk = bytes(view[written_total:written_total + 4096])
                written = ctypes.wintypes.DWORD(0)
                ok = WriteFile(handle, chunk, len(chunk), ctypes.byref(written), None)
                if not ok:
                    raise ctypes.WinError(ctypes.get_last_error())
                written_total += written.value
        return written_total

    def resize(self, cols: int, rows: int) -> None:
        """Redimensiona o pseudoconsole."""
        if not (10 <= cols <= 500 and 5 <= rows <= 200):
            raise ValueError("cols/rows fora dos limites permitidos")

        with self._lock:
            if self._record.closed or self._record.state != "running" or self._record.hpc is None:
                raise SessionClosedError("Sessão não está rodando")
            hpc = self._record.hpc

        coord = COORD(X=cols, Y=rows)
        hr = ResizePseudoConsole(HPCON(hpc), coord)
        if hr != 0:
            raise ConPtyResizeError(f"ResizePseudoConsole falhou HRESULT=0x{hr & 0xFFFFFFFF:08X}")

        with self._lock:
            self._record.cols = cols
            self._record.rows = rows
            if self._record.ansi_processor:
                self._record.ansi_processor.resize(cols, rows)

        if self._record.on_resize:
            try:
                self._record.on_resize(self._record.session_id, cols, rows)
            except Exception:
                pass

    def read_output(self, since_seq: int = 0) -> tuple[bytes, int, bool]:
        """Lê saída do ring buffer desde um cursor."""
        return self._record.output_buffer.read_since(since_seq)

    def close(self, force_kill: bool = False) -> Optional[int]:
        """Fecha a sessão ConPTY."""
        with self._lock:
            if self._record.closed:
                return self._record.exit_code
            self._record.closed = True
            self._record.state = "closing"

            hpc = self._record.hpc
            self._record.hpc = None
            h_in = self._record.pipe_in_write
            self._record.pipe_in_write = None
            h_proc = self._record.process_handle
            h_job = self._record.job_handle
            self._record.job_handle = None

        if force_kill and h_proc:
            TerminateProcess(h_proc, 1)

        if h_in:
            CloseHandle(h_in)

        if hpc is not None:
            ClosePseudoConsole(HPCON(hpc))

        if h_job and h_proc:
            TerminateJobObject(h_job, 1)

        if h_proc:
            res = WaitForSingleObject(h_proc, 1500)
            if res == WAIT_TIMEOUT:
                TerminateProcess(h_proc, 1)
                WaitForSingleObject(h_proc, 1000)
            code = ctypes.wintypes.DWORD(0)
            if GetExitCodeProcess(h_proc, ctypes.byref(code)):
                with self._lock:
                    self._record.exit_code = int(code.value)

        if h_job:
            CloseHandle(h_job)

        # Join threads
        if self._record.reader_thread and self._record.reader_thread.is_alive():
            self._record.reader_thread.join(timeout=2.0)
        if self._record.waiter_thread and self._record.waiter_thread.is_alive():
            self._record.waiter_thread.join(timeout=2.0)

        # Cleanup handles restantes
        with self._lock:
            if self._record.pipe_out_read:
                CloseHandle(self._record.pipe_out_read)
                self._record.pipe_out_read = None
            if self._record.process_handle:
                CloseHandle(self._record.process_handle)
                self._record.process_handle = None
            self._record.state = "closed"
            return self._record.exit_code

    def snapshot(self) -> dict[str, Any]:
        """Retorna snapshot da sessão."""
        buf_bytes, base_seq, total_bytes = self._record.output_buffer.stats()
        return {
            "session_id": self._record.session_id,
            "item_id": self._record.item_id,
            "state": self._record.state,
            "pid": self._record.pid,
            "exit_code": self._record.exit_code,
            "cols": self._record.cols,
            "rows": self._record.rows,
            "buffer_bytes": buf_bytes,
            "base_seq": base_seq,
            "total_bytes": total_bytes,
            "client_attached": self._record.client_attached,
            "client_cursor": self._record.client_cursor,
            "screen_text": self._record.ansi_processor.get_screen_text() if self._record.ansi_processor else "",
            "cursor_position": self._record.ansi_processor.get_cursor_position() if self._record.ansi_processor else (0, 0),
        }


# =============================================================================
# CONPTY MANAGER
# =============================================================================


class ConPtyManager:
    """
    Gerenciador de sessões ConPTY persistentes.

    Integra com Process Manager para lançamento de processos
    e gerencia ciclo de vida completo de sessões terminais.
    """

    def __init__(self, max_sessions: int = 64):
        self._max_sessions = max_sessions
        self._lock = threading.RLock()
        self._sessions: dict[str, ConPtySession] = {}
        self._process_manager: Optional[ProcessManager] = None

    @property
    def active_count(self) -> int:
        with self._lock:
            return sum(1 for s in self._sessions.values()
                       if s.state in ("starting", "running"))

    def launch_session(
        self,
        catalog_item: CatalogItem,
        session_id: Optional[str] = None,
        cols: int = 80,
        rows: int = 24,
        buffer_bytes: int = 65536,
        on_output: Optional[Callable[[str, int, bytes], None]] = None,
        on_exit: Optional[Callable[[str, Optional[int]], None]] = None,
        on_resize: Optional[Callable[[str, int, int], None]] = None,
    ) -> ConPtySession:
        """
        Lança nova sessão ConPTY.

        Args:
            catalog_item: Item do catálogo validado (deve ser TERMINAL)
            session_id: ID da sessão (gerado se None)
            cols: Colunas do terminal
            rows: Linhas do terminal
            buffer_bytes: Tamanho do ring buffer
            on_output: Callback para saída (session_id, seq, bytes)
            on_exit: Callback para saída do processo (session_id, exit_code)
            on_resize: Callback para redimensionamento (session_id, cols, rows)

        Returns:
            ConPtySession ativa

        Raises:
            ConPtyManagerError: Se falha ao criar sessão
        """
        with self._lock:
            if self.active_count >= self._max_sessions:
                raise ConPtyManagerError(f"Limite de sessões ativas atingido: {self._max_sessions}")

            if catalog_item.item_type != ItemType.TERMINAL:
                raise ConPtyManagerError(f"Item não é terminal: {catalog_item.item_type}")

            if session_id is None:
                session_id = f"pty-{uuid.uuid4().hex[:12]}"
            elif session_id in self._sessions:
                raise ConPtyManagerError(f"Session ID já existe: {session_id}")

        # Criar record
        record = ConPtySessionRecord(
            session_id=session_id,
            item_id=catalog_item.item_id,
            catalog_item=catalog_item,
            cols=cols,
            rows=rows,
            buffer_bytes=buffer_bytes,
            created_at=datetime.now(),
        )
        record.output_buffer = BoundedOutputBuffer(max_bytes=buffer_bytes)
        record.on_output = on_output
        record.on_exit = on_exit
        record.on_resize = on_resize

        # Criar sessão
        session = ConPtySession(record)

        with self._lock:
            self._sessions[session_id] = session

        try:
            session.start()
        except Exception:
            with self._lock:
                self._sessions.pop(session_id, None)
            raise

        return session

    def get_session(self, session_id: str) -> ConPtySession:
        """Obtém sessão por ID."""
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise SessionNotFoundError(f"Sessão não encontrada: {session_id}")
            return session

    def list_sessions(self) -> list[ConPtySession]:
        """Lista todas as sessões."""
        with self._lock:
            return list(self._sessions.values())

    def remove_session(self, session_id: str) -> None:
        """Remove sessão finalizada."""
        with self._lock:
            session = self._sessions.pop(session_id, None)
            if session:
                try:
                    session.close(force_kill=False)
                except Exception:
                    pass

    def shutdown_all(self) -> None:
        """Encerra todas as sessões."""
        with self._lock:
            session_ids = list(self._sessions.keys())

        for session_id in session_ids:
            try:
                session = self.get_session(session_id)
                session.close(force_kill=True)
            except Exception:
                pass

        with self._lock:
            self._sessions.clear()

    def get_session_info(self, session_id: str) -> SessionInfo:
        """Retorna SessionInfo compatível com ProcessManager."""
        session = self.get_session(session_id)
        with session._lock:
            record = session._record
            return SessionInfo(
                session_id=record.session_id,
                item_id=record.item_id,
                state=SessionState.RUNNING if record.state == "running"
                     else SessionState.STARTING if record.state == "starting"
                     else SessionState.EXITED if record.state in ("exited", "closed")
                     else SessionState.ERROR,
                pid=record.pid,
                exit_code=record.exit_code,
                created_at=record.created_at,
                started_at=record.started_at,
                exited_at=record.exited_at,
                cols=record.cols,
                rows=record.rows,
                buffer_bytes=record.buffer_bytes,
                client_attached=record.client_attached,
            )


# =============================================================================
# SINGLETON GLOBAL
# =============================================================================

_conpty_manager: Optional[ConPtyManager] = None
_cpm_lock = threading.Lock()


def get_conpty_manager(max_sessions: int = 64) -> ConPtyManager:
    """Retorna instância singleton do ConPtyManager."""
    global _conpty_manager
    with _cpm_lock:
        if _conpty_manager is None:
            _conpty_manager = ConPtyManager(max_sessions=max_sessions)
        return _conpty_manager


def reset_conpty_manager() -> None:
    """Reseta singleton (para testes)."""
    global _conpty_manager
    with _cpm_lock:
        if _conpty_manager:
            _conpty_manager.shutdown_all()
        _conpty_manager = None


# =============================================================================
# EXPORTS
# =============================================================================

__all__ = [
    "ConPtyManager",
    "ConPtySession",
    "ConPtySessionRecord",
    "BoundedOutputBuffer",
    "AnsiProcessor",
    "get_conpty_manager",
    "reset_conpty_manager",
    "ConPtyManagerError",
    "ConPtyCreationError",
    "ConPtyResizeError",
    "SessionNotFoundError",
    "SessionClosedError",
]