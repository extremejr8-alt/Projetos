"""
Gerenciador de Processos do Aether Host — Fase 3.4
Lançamento controlado por ID, rastreamento PID/estado, Job Objects, cleanup de órfãos.
Apenas Python 3.15 stdlib + ctypes.
"""

from __future__ import annotations

import ctypes
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from aether_host.models import (
    ItemType,
    SessionState,
    SessionInfo,
    CatalogItem,
)
from aether_host.win32 import (
    # Constants
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    JOB_OBJECT_LIMIT_BREAKAWAY_OK,
    JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK,
    JobObjectExtendedLimitInformation,
    PROCESS_TERMINATE,
    PROCESS_QUERY_LIMITED_INFORMATION,
    WAIT_OBJECT_0,
    WAIT_TIMEOUT,
    INFINITE,
    STILL_ACTIVE,
    STARTF_USESHOWWINDOW,
    SW_HIDE,
    CREATE_UNICODE_ENVIRONMENT,
    CREATE_NEW_PROCESS_GROUP,
    # Structures
    SECURITY_ATTRIBUTES,
    STARTUPINFOW,
    STARTUPINFOEXW,
    PROCESS_INFORMATION,
    JOBOBJECT_BASIC_LIMIT_INFORMATION,
    IO_COUNTERS,
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
    # Functions
    CreateJobObjectW,
    OpenJobObjectW,
    AssignProcessToJobObject,
    SetInformationJobObject,
    QueryInformationJobObject,
    CreateProcessW,
    OpenProcess,
    GetExitCodeProcess,
    TerminateProcess,
    WaitForSingleObject,
    CloseHandle,
    GetCurrentProcessId,
    kernel32,
)

# =============================================================================
# EXCEÇÕES
# =============================================================================


class ProcessManagerError(Exception):
    """Erro base do ProcessManager."""
    pass


class LaunchError(ProcessManagerError):
    """Erro ao lançar processo."""
    pass


class ProcessNotFoundError(ProcessManagerError):
    """Processo não encontrado."""
    pass


class JobObjectError(ProcessManagerError):
    """Erro em operações de Job Object."""
    pass


# =============================================================================
# ENUMS E DATACLASSES
# =============================================================================


class ProcessLaunchResult:
    """Resultado de lançamento de processo."""

    def __init__(self, session_info: SessionInfo, job_handle: int, process_handle: int):
        self.session_info = session_info
        self.job_handle = job_handle
        self.process_handle = process_handle

    def __repr__(self) -> str:
        return f"ProcessLaunchResult(session_id={self.session_info.session_id}, pid={self.session_info.pid})"


@dataclass(frozen=True)
class ProcessRecord:
    """Registro interno de processo gerenciado."""
    session_id: str
    item_id: str
    pid: int
    process_handle: int
    job_handle: int
    state: SessionState
    created_at: datetime
    started_at: Optional[datetime] = None
    exited_at: Optional[datetime] = None
    exit_code: Optional[int] = None
    cols: int = 80
    rows: int = 24
    buffer_bytes: int = 65536
    client_attached: bool = False


# =============================================================================
# PROCESS MANAGER
# =============================================================================


class ProcessManager:
    """
    Gerenciador de processos com Job Objects para garantia de cleanup.

    Thread-safe com RLock. Cada processo é atribuído a um Job Object
    com JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE para matar árvore inteira
    quando o job é fechado.
    """

    def __init__(self, max_processes: int = 64):
        self._max_processes = max_processes
        self._lock = threading.RLock()
        self._processes: dict[str, ProcessRecord] = {}  # session_id -> record
        self._pid_to_session: dict[int, str] = {}  # pid -> session_id
        self._orphan_scan_interval = 30.0  # segundos
        self._orphan_thread: Optional[threading.Thread] = None
        self._orphan_stop = threading.Event()
        self._next_session_id = 1

    @property
    def active_count(self) -> int:
        with self._lock:
            return sum(1 for r in self._processes.values()
                       if r.state in (SessionState.STARTING, SessionState.RUNNING))

    def launch(
        self,
        catalog_item: CatalogItem,
        session_id: Optional[str] = None,
        cols: int = 80,
        rows: int = 24,
        buffer_bytes: int = 65536,
    ) -> ProcessLaunchResult:
        """
        Lança processo a partir de CatalogItem.

        Args:
            catalog_item: Item do catálogo validado
            session_id: ID da sessão (gerado se None)
            cols: Colunas do terminal
            rows: Linhas do terminal
            buffer_bytes: Tamanho do buffer

        Returns:
            ProcessLaunchResult com SessionInfo e handles

        Raises:
            LaunchError: Se falha ao criar processo ou job
        """
        with self._lock:
            if self.active_count >= self._max_processes:
                raise LaunchError(f"Limite de processos ativos atingido: {self._max_processes}")

            # Gerar session_id se não fornecido
            if session_id is None:
                session_id = f"sess-{self._next_session_id:06d}"
                self._next_session_id += 1
            elif session_id in self._processes:
                raise LaunchError(f"Session ID já existe: {session_id}")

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
                # Configurar Job Object com KILL_ON_JOB_CLOSE
                self._configure_job_object(job_handle)

                # Criar processo
                process_handle, pid = self._create_process(
                    executable, cmd_line, working_dir
                )
                if not process_handle:
                    raise LaunchError("Falha ao criar processo")

                # Atribuir processo ao Job Object
                if not AssignProcessToJobObject(job_handle, process_handle):
                    error = ctypes.GetLastError()
                    CloseHandle(process_handle)
                    CloseHandle(job_handle)
                    raise JobObjectError(f"Falha ao atribuir processo ao job: {error}")

                # Registrar processo
                now = datetime.now()
                record = ProcessRecord(
                    session_id=session_id,
                    item_id=catalog_item.item_id,
                    pid=pid,
                    process_handle=process_handle,
                    job_handle=job_handle,
                    state=SessionState.STARTING,
                    created_at=now,
                    started_at=now,
                    cols=cols,
                    rows=rows,
                    buffer_bytes=buffer_bytes,
                )

                self._processes[session_id] = record
                self._pid_to_session[pid] = session_id

                # Criar SessionInfo para retorno
                session_info = SessionInfo(
                    session_id=session_id,
                    item_id=catalog_item.item_id,
                    state=SessionState.STARTING,
                    pid=pid,
                    exit_code=None,
                    created_at=now,
                    started_at=now,
                    exited_at=None,
                    cols=cols,
                    rows=rows,
                    buffer_bytes=buffer_bytes,
                    client_attached=False,
                )

                return ProcessLaunchResult(session_info, job_handle, process_handle)

            except Exception:
                # Cleanup em caso de erro
                if job_handle:
                    CloseHandle(job_handle)
                raise

    def _create_job_object(self) -> int:
        """Cria Job Object sem nome (anônimo)."""
        sa = SECURITY_ATTRIBUTES()
        sa.nLength = ctypes.sizeof(sa)
        sa.lpSecurityDescriptor = None
        sa.bInheritHandle = False

        handle = CreateJobObjectW(ctypes.byref(sa), None)
        if not handle:
            raise JobObjectError(f"CreateJobObjectW falhou: {ctypes.GetLastError()}")
        return int(handle)

    def _configure_job_object(self, job_handle: int) -> None:
        """Configura Job Object com KILL_ON_JOB_CLOSE."""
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

    def _create_process(
        self,
        executable: str,
        cmd_line: str,
        working_dir: Optional[str],
    ) -> tuple[int, int]:
        """Cria processo Windows. Retorna (process_handle, pid)."""
        # Usar STARTUPINFOEXW com lpAttributeList = NULL para compatibilidade
        startup_info_ex = STARTUPINFOEXW()
        startup_info_ex.StartupInfo.cb = ctypes.sizeof(STARTUPINFOW)
        startup_info_ex.StartupInfo.dwFlags = STARTF_USESHOWWINDOW
        startup_info_ex.StartupInfo.wShowWindow = SW_HIDE
        startup_info_ex.lpAttributeList = None

        process_info = PROCESS_INFORMATION()

        # Converter strings para wide chars
        exe_w = ctypes.c_wchar_p(executable)
        cmd_w = ctypes.create_unicode_buffer(cmd_line)
        cwd_w = ctypes.c_wchar_p(working_dir) if working_dir else None

        # CREATE_UNICODE_ENVIRONMENT | CREATE_NEW_PROCESS_GROUP
        creation_flags = CREATE_UNICODE_ENVIRONMENT | CREATE_NEW_PROCESS_GROUP

        success = CreateProcessW(
            exe_w,
            cmd_w,
            None,  # process security
            None,  # thread security
            False,  # inherit handles
            creation_flags,
            None,  # environment
            cwd_w,
            ctypes.byref(startup_info_ex),
            ctypes.byref(process_info),
        )

        if not success:
            error = ctypes.GetLastError()
            raise LaunchError(f"CreateProcessW falhou: {error}")

        # Fechar thread handle (não precisamos)
        CloseHandle(process_info.hThread)

        return int(process_info.hProcess), int(process_info.dwProcessId)

    def terminate(self, session_id: str, timeout: float = 5.0) -> bool:
        """
        Termina processo graciosamente, depois forçado.

        Args:
            session_id: ID da sessão
            timeout: Tempo para esperar término gracioso

        Returns:
            True se terminou, False se timeout
        """
        with self._lock:
            record = self._processes.get(session_id)
            if not record:
                raise ProcessNotFoundError(f"Sessão não encontrada: {session_id}")

            if record.state in (SessionState.EXITED, SessionState.ERROR):
                return True  # Já terminou

            process_handle = record.process_handle
            job_handle = record.job_handle

        # Tentar término gracioso via Job Object (fecha job -> mata árvore)
        # Mas primeiro tentamos terminar apenas o processo
        success = TerminateProcess(process_handle, 1)
        if not success:
            error = ctypes.GetLastError()
            if error != 0:  # Não é "acesso negado" se já terminou
                pass  # Processo pode já ter terminado

        # Aguardar término
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            exit_code = ctypes.wintypes.DWORD()
            if GetExitCodeProcess(process_handle, ctypes.byref(exit_code)):
                if exit_code.value != STILL_ACTIVE:
                    break
            time.sleep(0.05)

        # Verificar se terminou
        exit_code = ctypes.wintypes.DWORD()
        GetExitCodeProcess(process_handle, ctypes.byref(exit_code))
        terminated = exit_code.value != STILL_ACTIVE

        # Atualizar estado
        with self._lock:
            record = self._processes.get(session_id)
            if record:
                new_record = ProcessRecord(
                    session_id=record.session_id,
                    item_id=record.item_id,
                    pid=record.pid,
                    process_handle=record.process_handle,
                    job_handle=record.job_handle,
                    state=SessionState.EXITED if terminated else SessionState.ERROR,
                    created_at=record.created_at,
                    started_at=record.started_at,
                    exited_at=datetime.now() if terminated else None,
                    exit_code=exit_code.value if terminated else None,
                    cols=record.cols,
                    rows=record.rows,
                    buffer_bytes=record.buffer_bytes,
                    client_attached=record.client_attached,
                )
                self._processes[session_id] = new_record

                if terminated:
                    self._pid_to_session.pop(record.pid, None)

        return terminated

    def force_terminate(self, session_id: str) -> bool:
        """
        Força término imediato fechando Job Object (mata árvore inteira).
        """
        with self._lock:
            record = self._processes.get(session_id)
            if not record:
                raise ProcessNotFoundError(f"Sessão não encontrada: {session_id}")

            job_handle = record.job_handle
            process_handle = record.process_handle
            pid = record.pid

        # Fechar Job Object mata todos os processos no job
        CloseHandle(job_handle)

        # Aguardar breve momento
        time.sleep(0.1)

        # Verificar
        exit_code = ctypes.wintypes.DWORD()
        GetExitCodeProcess(process_handle, ctypes.byref(exit_code))
        terminated = exit_code.value != STILL_ACTIVE

        with self._lock:
            record = self._processes.get(session_id)
            if record:
                new_record = ProcessRecord(
                    session_id=record.session_id,
                    item_id=record.item_id,
                    pid=record.pid,
                    process_handle=record.process_handle,
                    job_handle=record.job_handle,
                    state=SessionState.EXITED if terminated else SessionState.ERROR,
                    created_at=record.created_at,
                    started_at=record.started_at,
                    exited_at=datetime.now(),
                    exit_code=exit_code.value if terminated else -1,
                    cols=record.cols,
                    rows=record.rows,
                    buffer_bytes=record.buffer_bytes,
                    client_attached=record.client_attached,
                )
                self._processes[session_id] = new_record
                self._pid_to_session.pop(pid, None)

        return terminated

    def get_session_info(self, session_id: str) -> SessionInfo:
        """Retorna SessionInfo atualizado com estado do processo."""
        with self._lock:
            record = self._processes.get(session_id)
            if not record:
                raise ProcessNotFoundError(f"Sessão não encontrada: {session_id}")

            # Verificar se processo ainda está vivo
            state = record.state
            exit_code = record.exit_code
            exited_at = record.exited_at

            if state in (SessionState.STARTING, SessionState.RUNNING):
                exit_code_check = ctypes.wintypes.DWORD()
                if GetExitCodeProcess(record.process_handle, ctypes.byref(exit_code_check)):
                    if exit_code_check.value != STILL_ACTIVE:
                        state = SessionState.EXITED
                        exit_code = exit_code_check.value
                        exited_at = datetime.now()
                    elif state == SessionState.STARTING:
                        state = SessionState.RUNNING

            return SessionInfo(
                session_id=record.session_id,
                item_id=record.item_id,
                state=state,
                pid=record.pid,
                exit_code=exit_code,
                created_at=record.created_at,
                started_at=record.started_at,
                exited_at=exited_at,
                cols=record.cols,
                rows=record.rows,
                buffer_bytes=record.buffer_bytes,
                client_attached=record.client_attached,
            )

    def list_sessions(self) -> list[SessionInfo]:
        """Lista todas as sessões com estado atualizado."""
        with self._lock:
            session_ids = list(self._processes.keys())

        return [self.get_session_info(sid) for sid in session_ids]

    def is_running(self, session_id: str) -> bool:
        """Verifica se sessão está rodando."""
        info = self.get_session_info(session_id)
        return info.state in (SessionState.STARTING, SessionState.RUNNING)

    def cleanup_session(self, session_id: str) -> None:
        """Remove sessão finalizada do gerenciador."""
        with self._lock:
            record = self._processes.pop(session_id, None)
            if record:
                self._pid_to_session.pop(record.pid, None)
                # Fechar handles
                CloseHandle(record.process_handle)
                CloseHandle(record.job_handle)

    def start_orphan_monitor(self) -> None:
        """Inicia thread de monitoramento de órfãos."""
        with self._lock:
            if self._orphan_thread and self._orphan_thread.is_alive():
                return
            self._orphan_stop.clear()
            self._orphan_thread = threading.Thread(target=self._orphan_monitor_loop, daemon=True)
            self._orphan_thread.start()

    def stop_orphan_monitor(self) -> None:
        """Para thread de monitoramento de órfãos."""
        self._orphan_stop.set()
        if self._orphan_thread and self._orphan_thread.is_alive():
            self._orphan_thread.join(timeout=2.0)

    def _orphan_monitor_loop(self) -> None:
        """Loop de verificação de processos órfãos."""
        while not self._orphan_stop.is_set():
            time.sleep(self._orphan_scan_interval)
            if self._orphan_stop.is_set():
                break
            self._scan_orphans()

    def _scan_orphans(self) -> None:
        """Verifica processos que terminaram sem notificação."""
        with self._lock:
            session_ids = list(self._processes.keys())

        for session_id in session_ids:
            try:
                info = self.get_session_info(session_id)
                if info.state == SessionState.EXITED and info.exited_at:
                    # Processo já limpo, remover do gerenciador
                    self.cleanup_session(session_id)
            except ProcessNotFoundError:
                pass  # Já removido

    def shutdown_all(self, timeout: float = 10.0) -> None:
        """Encerra todos os processos e para monitor."""
        self.stop_orphan_monitor()

        with self._lock:
            session_ids = list(self._processes.keys())

        for session_id in session_ids:
            try:
                self.force_terminate(session_id)
            except Exception:
                pass  # Best effort

        # Cleanup handles
        with self._lock:
            for record in self._processes.values():
                try:
                    CloseHandle(record.process_handle)
                    CloseHandle(record.job_handle)
                except Exception:
                    pass
            self._processes.clear()
            self._pid_to_session.clear()


# =============================================================================
# SINGLETON GLOBAL
# =============================================================================

_process_manager: Optional[ProcessManager] = None
_pm_lock = threading.Lock()


def get_process_manager(max_processes: int = 64) -> ProcessManager:
    """Retorna instância singleton do ProcessManager."""
    global _process_manager
    with _pm_lock:
        if _process_manager is None:
            _process_manager = ProcessManager(max_processes=max_processes)
        return _process_manager


def reset_process_manager() -> None:
    """Reseta singleton (para testes)."""
    global _process_manager
    with _pm_lock:
        if _process_manager:
            _process_manager.shutdown_all()
        _process_manager = None