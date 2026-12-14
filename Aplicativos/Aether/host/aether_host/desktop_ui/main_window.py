"""
Janela principal do Aether Host Desktop UI.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QSettings, Signal, Slot, QThread, QObject, QProcess
from PySide6.QtGui import QIcon, QAction, QCloseEvent, QShowEvent, QHideEvent, QFont
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QStackedWidget,
    QLabel, QPushButton, QMessageBox, QSystemTrayIcon, QMenu,
    QSplitter, QFrame, QScrollArea, QGridLayout, QSpinBox, QLineEdit,
    QComboBox, QCheckBox
)

from aether_host.desktop_ui.styles import apply_aether_theme, get_color, AETHER_ELECTRIC_BLUE
from aether_host.desktop_ui.widgets import (
    AetherSidebar, AetherStatusIndicator, AetherMetricCard,
    AetherSessionRow, AetherCatalogCard, AetherLogView,
    create_tray_icon,
)
from aether_host.desktop_ui.ipc_client import IpcClient, SessionInfo, CatalogItem, HealthInfo

# =============================================================================
# HOST AGENT LIFECYCLE MANAGER
# =============================================================================

class HostAgentManager(QObject):
    """Gerencia o ciclo de vida do Host Agent (subprocesso separado)."""

    agent_started = Signal()
    agent_stopped = Signal(str)  # motivo
    agent_status_changed = Signal(str, str)  # status, message

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._process = None
        self._agent_running = False
        self._auto_start = True
        self._settings = QSettings("Aether", "Host")
        self._load_agent_settings()

    def _load_agent_settings(self) -> None:
        """Carrega configurações do agente."""
        self._auto_start = self._settings.value("agent_auto_start", True, type=bool)

    def save_agent_settings(self, auto_start: bool) -> None:
        """Salva configurações do agente."""
        self._auto_start = auto_start
        self._settings.setValue("agent_auto_start", auto_start)

    def is_agent_running(self) -> bool:
        """Verifica se o agente está rodando."""
        return self._agent_running and self._process is not None and self._process.state() == QProcess.ProcessState.Running

    def start_agent(self) -> bool:
        """Inicia o Host Agent como subprocesso separado."""
        if self.is_agent_running():
            self.agent_status_changed.emit("already_running", "Agente já está rodando")
            return True

        try:
            from pathlib import Path
            import sys

            self._process = QProcess(self)
            self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)

            # Conectar sinais
            self._process.started.connect(self._on_agent_started)
            self._process.finished.connect(self._on_agent_finished)
            self._process.errorOccurred.connect(self._on_agent_error)
            self._process.readyReadStandardOutput.connect(self._on_agent_output)

            # Determinar caminho do executável do agente
            if getattr(sys, 'frozen', False):
                # Rodando como executável PyInstaller
                base_path = Path(sys._MEIPASS)
            else:
                base_path = Path(__file__).parent.parent

            agent_script = base_path / "aether_host" / "main.py"

            if not agent_script.exists():
                self.agent_status_changed.emit("error", f"Script do agente não encontrado: {agent_script}")
                return False

            # Usar o mesmo python interpreter
            python_exe = sys.executable

            # Configurar ambiente
            env = QProcessEnvironment.systemEnvironment()
            env.insert("PYTHONPATH", str(base_path))
            self._process.setProcessEnvironment(env)

            # Iniciar processo
            self._process.start(python_exe, [str(agent_script)])

            # Aguardar início com timeout
            if not self._process.waitForStarted(5000):
                self.agent_status_changed.emit("error", "Timeout ao iniciar agente")
                return False

            return True

        except Exception as e:
            self.agent_status_changed.emit("error", f"Erro ao iniciar agente: {e}")
            return False

    def stop_agent(self) -> None:
        """Para o Host Agent graciosamente."""
        if self._process and self._process.state() == QProcess.ProcessState.Running:
            self._process.terminate()  # SIGTERM
            if not self._process.waitForFinished(5000):
                self._process.kill()  # SIGKILL se não responder
                self._process.waitForFinished(2000)

    def _on_agent_started(self) -> None:
        """Callback quando agente inicia."""
        self._agent_running = True
        self.agent_started.emit()
        self.agent_status_changed.emit("running", "Agente iniciado com sucesso")

    def _on_agent_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        """Callback quando agente termina."""
        self._agent_running = False
        reason = f"exit_code={exit_code}" if exit_status == QProcess.ExitStatus.NormalExit else "crash"
        self.agent_stopped.emit(reason)
        self.agent_status_changed.emit("stopped", f"Agente parado ({reason})")

    def _on_agent_error(self, error: QProcess.ProcessError) -> None:
        """Callback de erro do processo."""
        error_messages = {
            QProcess.ProcessError.FailedToStart: "Falha ao iniciar",
            QProcess.ProcessError.Crashed: "Processo falhou",
            QProcess.ProcessError.Timedout: "Timeout",
            QProcess.ProcessError.WriteError: "Erro de escrita",
            QProcess.ProcessError.ReadError: "Erro de leitura",
            QProcess.ProcessError.UnknownError: "Erro desconhecido",
        }
        msg = error_messages.get(error, "Erro desconhecido")
        self.agent_status_changed.emit("error", f"Erro do agente: {msg}")

    def _on_agent_output(self) -> None:
        """Processa output do agente (opcional: log)."""
        if self._process:
            output = self._process.readAllStandardOutput().data().decode('utf-8', errors='replace')
            if output.strip():
                print(f"[Agent] {output.strip()}")


# =============================================================================
# WORKER THREADS
# =============================================================================

class PeriodicUpdater(QObject):
    """Worker para atualizações periódicas de health, sessions, metrics."""

    finished = Signal()

    def __init__(self, ipc_client: IpcClient, interval: float = 5.0):
        super().__init__()
        self._ipc_client = ipc_client
        self._interval = interval
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        while self._running:
            time.sleep(self._interval)
            if not self._running:
                break
            if self._ipc_client.is_ready:
                try:
                    self._ipc_client.health_check(lambda h: None)
                    self._ipc_client.list_sessions(lambda s: None)
                    self._ipc_client.get_metrics(lambda m: None)
                except Exception:
                    pass
        self.finished.emit()


# =============================================================================
# DASHBOARD PAGE
# =============================================================================

class DashboardPage(QWidget):
    """Página principal - Dashboard com visão geral."""

    def __init__(self, ipc_client: IpcClient, parent: QWidget | None = None):
        super().__init__(parent)
        self._ipc_client = ipc_client
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)

        # Header
        header_layout = QHBoxLayout()
        header_layout.setSpacing(16)

        title = QLabel("Dashboard")
        title.setProperty("AetherTitle", "true")
        header_layout.addWidget(title)

        header_layout.addStretch()

        # Status geral
        self._status_indicator = AetherStatusIndicator(16)
        self._status_indicator.status = "offline"
        header_layout.addWidget(self._status_indicator)

        self._status_label = QLabel("Desconectado")
        self._status_label.setProperty("AetherSubtitle", "true")
        header_layout.addWidget(self._status_label)

        layout.addLayout(header_layout)

        # Métricas principais
        metrics_layout = QHBoxLayout()
        metrics_layout.setSpacing(16)

        self._metric_sessions = AetherMetricCard("Sessões Ativas", "0", "", accent_color=get_color("electric_blue"))
        self._metric_cpu = AetherMetricCard("CPU", "0%", "%", accent_color=get_color("green"))
        self._metric_memory = AetherMetricCard("Memória", "0 MB", "MB", accent_color=get_color("purple"))
        self._metric_uptime = AetherMetricCard("Uptime", "0s", "", accent_color=get_color("cyan"))

        metrics_layout.addWidget(self._metric_sessions)
        metrics_layout.addWidget(self._metric_cpu)
        metrics_layout.addWidget(self._metric_memory)
        metrics_layout.addWidget(self._metric_uptime)

        layout.addLayout(metrics_layout)

        # Grid de sessões recentes + saúde componentes
        grid = QGridLayout()
        grid.setSpacing(16)

        # Sessões recentes
        sessions_frame = QFrame()
        sessions_frame.setProperty("AetherCard", "true")
        sessions_layout = QVBoxLayout(sessions_frame)
        sessions_layout.setContentsMargins(16, 12, 16, 16)
        sessions_layout.setSpacing(8)

        sessions_header = QHBoxLayout()
        sessions_title = QLabel("Sessões Recentes")
        sessions_title.setProperty("AetherSubtitle", "true")
        sessions_header.addWidget(sessions_title)
        sessions_header.addStretch()
        sessions_layout.addLayout(sessions_header)

        self._sessions_container = QWidget()
        self._sessions_layout = QVBoxLayout(self._sessions_container)
        self._sessions_layout.setContentsMargins(0, 0, 0, 0)
        self._sessions_layout.setSpacing(4)
        self._sessions_layout.addStretch()
        sessions_layout.addWidget(self._sessions_container)

        grid.addWidget(sessions_frame, 0, 0)

        # Saúde dos componentes
        health_frame = QFrame()
        health_frame.setProperty("AetherCard", "true")
        health_layout = QVBoxLayout(health_frame)
        health_layout.setContentsMargins(16, 12, 16, 16)
        health_layout.setSpacing(8)

        health_header = QHBoxLayout()
        health_title = QLabel("Saúde dos Componentes")
        health_title.setProperty("AetherSubtitle", "true")
        health_header.addWidget(health_title)
        health_header.addStretch()
        health_layout.addLayout(health_header)

        self._health_container = QWidget()
        self._health_layout = QVBoxLayout(self._health_container)
        self._health_layout.setContentsMargins(0, 0, 0, 0)
        self._health_layout.setSpacing(4)
        health_layout.addWidget(self._health_container)

        grid.addWidget(health_frame, 0, 1)

        layout.addLayout(grid)
        layout.addStretch()

    def _connect_signals(self) -> None:
        self._ipc_client.health_updated.connect(self._on_health_updated)
        self._ipc_client.sessions_updated.connect(self._on_sessions_updated)
        self._ipc_client.metrics_updated.connect(self._on_metrics_updated)
        self._ipc_client.connected.connect(self._on_connected)
        self._ipc_client.disconnected.connect(self._on_disconnected)

    @Slot()
    def _on_connected(self) -> None:
        self._status_indicator.status = "online"
        self._status_label.setText("Conectado")
        self._status_label.setProperty("AetherStatus", "online")
        self._status_label.style().unpolish(self._status_label)
        self._status_label.style().polish(self._status_label)

    @Slot(str)
    def _on_disconnected(self, reason: str) -> None:
        self._status_indicator.status = "offline"
        self._status_label.setText("Desconectado")
        self._status_label.setProperty("AetherStatus", "offline")
        self._status_label.style().unpolish(self._status_label)
        self._status_label.style().polish(self._status_label)

    @Slot(HealthInfo)
    def _on_health_updated(self, health: HealthInfo) -> None:
        self._metric_sessions.update_value(str(health.active_sessions), f"/{health.max_sessions}", True)
        self._metric_uptime.update_value(self._format_uptime(health.uptime_seconds))

        # Atualizar componentes de saúde
        self._update_health_components(health.components)

    def _format_uptime(self, seconds: float) -> str:
        if seconds < 60:
            return f"{seconds:.0f}s"
        elif seconds < 3600:
            return f"{seconds/60:.0f}m"
        elif seconds < 86400:
            return f"{seconds/3600:.1f}h"
        else:
            return f"{seconds/86400:.1f}d"

    def _update_health_components(self, components: dict[str, str]) -> None:
        # Limpar container
        while self._health_layout.count():
            item = self._health_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        status_colors = {
            "healthy": get_color("green"),
            "degraded": get_color("purple"),
            "unavailable": get_color("amber"),
            "error": get_color("red"),
        }

        for name, status in sorted(components.items()):
            row = QHBoxLayout()
            row.setSpacing(8)

            indicator = AetherStatusIndicator(8)
            status_map = {
                "healthy": "online",
                "degraded": "degraded",
                "unavailable": "warning",
                "error": "offline",
            }
            indicator.status = status_map.get(status, "offline")
            row.addWidget(indicator)

            label = QLabel(name.replace("_", " ").capitalize())
            label.setFont(QFont("Segoe UI", 8))
            row.addWidget(label)

            row.addStretch()

            status_label = QLabel(status.capitalize())
            status_label.setFont(QFont("Segoe UI", 7, QFont.Weight.Medium))
            color = status_colors.get(status, get_color("text_muted"))
            status_label.setStyleSheet(f"color: {color.name()};")
            row.addWidget(status_label)

            row_widget = QWidget()
            row_widget.setLayout(row)
            self._health_layout.addWidget(row_widget)

        self._health_layout.addStretch()

    @Slot(list)
    def _on_sessions_updated(self, sessions: list[SessionInfo]) -> None:
        # Limpar container
        while self._sessions_layout.count():
            item = self._sessions_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not sessions:
            empty_label = QLabel("Nenhuma sessão ativa")
            empty_label.setProperty("AetherMuted", "true")
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._sessions_layout.addWidget(empty_label)
        else:
            for session in sessions[:5]:  # Mostrar apenas 5
                session_widget = self._create_session_row(session)
                self._sessions_layout.addWidget(session_widget)

        self._sessions_layout.addStretch()

    def _create_session_row(self, session: SessionInfo) -> QWidget:
        row = QFrame()
        row.setFixedHeight(40)
        row.setStyleSheet(f"""
            QFrame {{
                background-color: transparent;
                border-radius: 4px;
            }}
            QFrame:hover {{
                background-color: {get_color('border').name()};
            }}
        """)

        layout = QHBoxLayout(row)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(8)

        indicator = AetherStatusIndicator(8)
        state_map = {"running": "online", "starting": "connecting", "exited": "offline", "error": "degraded"}
        indicator.status = state_map.get(session.state, "offline")
        layout.addWidget(indicator)

        name = QLabel(session.session_id[:12] + "…" if len(session.session_id) > 12 else session.session_id)
        name.setFont(QFont("Segoe UI", 8, QFont.Weight.Medium))
        layout.addWidget(name)

        type_badge = QLabel(session.type)
        type_badge.setFont(QFont("Segoe UI", 6, QFont.Weight.Medium))
        type_badge.setFixedHeight(14)
        type_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        type_badge.setStyleSheet(f"""
            background-color: {get_color('electric_blue').name()}33;
            color: {get_color('electric_blue').name()};
            border-radius: 2px;
            padding: 0 4px;
        """)
        layout.addWidget(type_badge)

        layout.addStretch()

        pid_label = QLabel(f"PID: {session.pid}")
        pid_label.setProperty("AetherMuted", "true")
        pid_label.setFont(QFont("Segoe UI", 7))
        layout.addWidget(pid_label)

        return row

    @Slot(dict)
    def _on_metrics_updated(self, metrics: dict) -> None:
        self._metric_cpu.update_value(f"{metrics.get('cpu_percent', 0):.1f}%")
        self._metric_memory.update_value(f"{metrics.get('memory_mb', 0):.0f}")


# =============================================================================
# CATALOG PAGE
# =============================================================================

class CatalogPage(QWidget):
    """Página de gerenciamento do catálogo."""

    def __init__(self, ipc_client: IpcClient, parent: QWidget | None = None):
        super().__init__(parent)
        self._ipc_client = ipc_client
        self._catalog_items: list[CatalogItem] = []
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("Catálogo de Aplicativos")
        title.setProperty("AetherTitle", "true")
        header_layout.addWidget(title)

        header_layout.addStretch()

        self._refresh_btn = QPushButton("Atualizar")
        self._refresh_btn.setProperty("AetherPrimary", "true")
        self._refresh_btn.clicked.connect(self._refresh)
        header_layout.addWidget(self._refresh_btn)

        layout.addLayout(header_layout)

        # Grid de cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self._cards_container = QWidget()
        self._cards_layout = QGridLayout(self._cards_container)
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        self._cards_layout.setSpacing(16)

        scroll.setWidget(self._cards_container)
        layout.addWidget(scroll)

    def _connect_signals(self) -> None:
        self._ipc_client.catalog_updated.connect(self._on_catalog_updated)
        self._ipc_client.launch_response.connect(self._on_launch_response)

    def _refresh(self) -> None:
        self._ipc_client.list_catalog(lambda items: None)

    @Slot(list)
    def _on_catalog_updated(self, items: list[CatalogItem]) -> None:
        self._catalog_items = items

        # Limpar grid
        while self._cards_layout.count():
            item = self._cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # Adicionar cards
        cols = 3
        for idx, item in enumerate(items):
            row = idx // cols
            col = idx % cols
            card = AetherCatalogCard({
                "item_id": item.item_id,
                "item_type": item.item_type,
                "display_name": item.display_name,
                "requires_confirmation": item.requires_confirmation,
                "persistence_policy": item.persistence_policy,
            })
            card.launch_requested.connect(self._on_launch_requested)
            card.configure_requested.connect(self._on_configure_requested)
            self._cards_layout.addWidget(card, row, col)

        # Adicionar stretch nas linhas
        rows = (len(items) + cols - 1) // cols
        for r in range(rows):
            self._cards_layout.setRowStretch(r, 0)
        self._cards_layout.setRowStretch(rows, 1)
        self._cards_layout.setColumnStretch(cols, 1)

    @Slot(str)
    def _on_launch_requested(self, item_id: str) -> None:
        # Verificar se requer confirmação
        item = next((i for i in self._catalog_items if i.item_id == item_id), None)
        if item and item.requires_confirmation:
            reply = QMessageBox.question(
                self,
                "Confirmar Inicialização",
                f"Iniciar '{item.display_name}' ({item_id})?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self._ipc_client.launch_session(item_id)

    @Slot(str)
    def _on_configure_requested(self, item_id: str) -> None:
        # TODO: Abrir diálogo de configuração do item
        QMessageBox.information(self, "Configurar", f"Configuração de '{item_id}' - Em desenvolvimento")

    @Slot(bool, str, dict)
    def _on_launch_response(self, success: str, session_id: str, payload: dict) -> None:
        if success:
            QMessageBox.information(self, "Sucesso", f"Sessão iniciada: {session_id}")
        else:
            error = payload.get("error", "Erro desconhecido")
            QMessageBox.critical(self, "Erro", f"Falha ao iniciar: {error}")


# =============================================================================
# SESSIONS PAGE
# =============================================================================

class SessionsPage(QWidget):
    """Página de gerenciamento de sessões."""

    def __init__(self, ipc_client: IpcClient, parent: QWidget | None = None):
        super().__init__(parent)
        self._ipc_client = ipc_client
        self._sessions: list[SessionInfo] = []
        self._selected_session: Optional[SessionInfo] = None
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("Sessões Ativas")
        title.setProperty("AetherTitle", "true")
        header_layout.addWidget(title)

        header_layout.addStretch()

        self._refresh_btn = QPushButton("Atualizar")
        self._refresh_btn.setProperty("AetherPrimary", "true")
        self._refresh_btn.clicked.connect(self._refresh)
        header_layout.addWidget(self._refresh_btn)

        layout.addLayout(header_layout)

        # Splitter: lista + detalhes
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Lista de sessões
        list_widget = QWidget()
        list_layout = QVBoxLayout(list_widget)
        list_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self._sessions_container = QWidget()
        self._sessions_layout = QVBoxLayout(self._sessions_container)
        self._sessions_layout.setContentsMargins(0, 0, 0, 0)
        self._sessions_layout.setSpacing(8)
        self._sessions_layout.addStretch()

        scroll.setWidget(self._sessions_container)
        list_layout.addWidget(scroll)

        splitter.addWidget(list_widget)

        # Detalhes da sessão selecionada
        self._details_widget = self._create_details_panel()
        splitter.addWidget(self._details_widget)

        splitter.setSizes([400, 500])
        layout.addWidget(splitter)

    def _create_details_panel(self) -> QWidget:
        widget = QFrame()
        widget.setProperty("AetherCard", "true")
        widget.setMinimumWidth(400)

        layout = QVBoxLayout(widget)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(12)

        # Título
        self._details_title = QLabel("Selecione uma sessão")
        self._details_title.setProperty("AetherSubtitle", "true")
        self._details_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._details_title)

        # Info
        self._details_info = QLabel()
        self._details_info.setProperty("AetherSecondary", "true")
        self._details_info.setWordWrap(True)
        self._details_info.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self._details_info)

        layout.addStretch()

        # Botões de ação
        self._details_attach_btn = QPushButton("Anexar / Ver Output")
        self._details_attach_btn.setProperty("AetherPrimary", "true")
        self._details_attach_btn.setEnabled(False)
        self._details_attach_btn.clicked.connect(self._on_attach_clicked)
        layout.addWidget(self._details_attach_btn)

        self._details_resize_layout = QHBoxLayout()
        self._details_cols = QSpinBox()
        self._details_cols.setRange(10, 500)
        self._details_cols.setValue(80)
        self._details_cols.setPrefix("Cols: ")
        self._details_rows = QSpinBox()
        self._details_rows.setRange(5, 200)
        self._details_rows.setValue(24)
        self._details_rows.setPrefix("Rows: ")
        self._details_resize_btn = QPushButton("Redimensionar")
        self._details_resize_btn.setProperty("AetherGhost", "true")
        self._details_resize_btn.setEnabled(False)
        self._details_resize_btn.clicked.connect(self._on_resize_clicked)
        self._details_resize_layout.addWidget(self._details_cols)
        self._details_resize_layout.addWidget(self._details_rows)
        self._details_resize_layout.addWidget(self._details_resize_btn)
        self._details_resize_layout.addStretch()
        layout.addLayout(self._details_resize_layout)

        self._details_terminate_btn = QPushButton("Encerrar Sessão")
        self._details_terminate_btn.setProperty("AetherDanger", "true")
        self._details_terminate_btn.setEnabled(False)
        self._details_terminate_btn.clicked.connect(self._on_terminate_clicked)
        layout.addWidget(self._details_terminate_btn)

        # Log output
        self._output_log = AetherLogView()
        self._output_log.setMinimumHeight(200)
        layout.addWidget(self._output_log)

        # Input para terminal
        input_layout = QHBoxLayout()
        from PySide6.QtWidgets import QLineEdit
        self._input_field = QLineEdit()
        self._input_field.setPlaceholderText("Digite comando (apenas terminais)...")
        self._input_field.setEnabled(False)
        self._input_field.returnPressed.connect(self._on_input_sent)
        input_layout.addWidget(self._input_field)

        self._send_btn = QPushButton("Enviar")
        self._send_btn.setProperty("AetherPrimary", "true")
        self._send_btn.setEnabled(False)
        self._send_btn.clicked.connect(self._on_input_sent)
        input_layout.addWidget(self._send_btn)

        layout.addLayout(input_layout)

        return widget

    def _connect_signals(self) -> None:
        self._ipc_client.sessions_updated.connect(self._on_sessions_updated)
        self._ipc_client.attach_response.connect(self._on_attach_response)
        self._ipc_client.terminate_response.connect(self._on_terminate_response)
        self._ipc_client.resize_response.connect(self._on_resize_response)
        self._ipc_client.session_output.connect(self._on_session_output)

    def _refresh(self) -> None:
        self._ipc_client.list_sessions(lambda s: None)

    @Slot(list)
    def _on_sessions_updated(self, sessions: list[SessionInfo]) -> None:
        self._sessions = sessions

        # Limpar lista
        while self._sessions_layout.count():
            item = self._sessions_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not sessions:
            empty_label = QLabel("Nenhuma sessão ativa")
            empty_label.setProperty("AetherMuted", "true")
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._sessions_layout.addWidget(empty_label)
        else:
            for session in sessions:
                row = AetherSessionRow({
                    "session_id": session.session_id,
                    "item_id": session.item_id,
                    "state": session.state,
                    "pid": session.pid,
                    "type": session.type,
                    "cols": session.cols,
                    "rows": session.rows,
                    "client_attached": session.client_attached,
                })
                row.clicked.connect(self._on_session_clicked)
                row.attach_requested.connect(self._on_attach_requested)
                row.terminate_requested.connect(self._on_terminate_requested)
                self._sessions_layout.addWidget(row)

        self._sessions_layout.addStretch()

    def _on_session_clicked(self, session_id: str) -> None:
        session = next((s for s in self._sessions if s.session_id == session_id), None)
        if session:
            self._select_session(session)

    def _on_attach_requested(self, session_id: str) -> None:
        session = next((s for s in self._sessions if s.session_id == session_id), None)
        if session:
            self._select_session(session)
            self._ipc_client.attach_session(session_id, cursor=0)

    def _on_terminate_requested(self, session_id: str, force: bool) -> None:
        reply = QMessageBox.question(
            self,
            "Confirmar Encerramento",
            f"Encerrar sessão {session_id[:12]}...?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._ipc_client.terminate_session(session_id, force)

    def _select_session(self, session: SessionInfo) -> None:
        self._selected_session = session

        self._details_title.setText(f"Sessão: {session.session_id[:12]}...")
        info_text = (
            f"Item: {session.item_id}\n"
            f"Tipo: {session.type}\n"
            f"Estado: {session.state}\n"
            f"PID: {session.pid}\n"
            f"Dimensões: {session.cols}×{session.rows}\n"
            f"Cliente anexado: {'Sim' if session.client_attached else 'Não'}"
        )
        self._details_info.setText(info_text)

        self._details_attach_btn.setEnabled(True)
        self._details_terminate_btn.setEnabled(True)

        if session.type == "terminal":
            self._details_cols.setEnabled(True)
            self._details_rows.setEnabled(True)
            self._details_resize_btn.setEnabled(True)
            self._input_field.setEnabled(True)
            self._send_btn.setEnabled(True)
        else:
            self._details_cols.setEnabled(False)
            self._details_rows.setEnabled(False)
            self._details_resize_btn.setEnabled(False)
            self._input_field.setEnabled(False)
            self._send_btn.setEnabled(False)

        self._output_log.clear()

    @Slot(bool, str, bytes, int, bool)
    def _on_attach_response(self, success: bool, session_id: str, data: bytes, cursor: int, truncated: bool) -> None:
        if success and self._selected_session and self._selected_session.session_id == session_id:
            self._output_log.append_log("INFO", f"Anexado à sessão (cursor: {cursor})")
            if data:
                try:
                    text = data.decode("utf-8", errors="replace")
                    self._output_log.append_log("INFO", text)
                except Exception:
                    self._output_log.append_log("INFO", f"[dados binários: {len(data)} bytes]")

    @Slot(bool, str, int)
    def _on_terminate_response(self, success: bool, session_id: str, exit_code: int) -> None:
        if success:
            self._output_log.append_log("INFO", f"Sessão encerrada (exit code: {exit_code})")
            self._selected_session = None
            self._details_title.setText("Selecione uma sessão")
            self._details_info.clear()
            self._details_attach_btn.setEnabled(False)
            self._details_terminate_btn.setEnabled(False)
            self._details_resize_btn.setEnabled(False)
            self._input_field.setEnabled(False)
            self._send_btn.setEnabled(False)
        else:
            QMessageBox.critical(self, "Erro", f"Falha ao encerrar sessão {session_id}")

    @Slot(bool, str, int, int)
    def _on_resize_response(self, success: bool, session_id: str, cols: int, rows: int) -> None:
        if success and self._selected_session and self._selected_session.session_id == session_id:
            self._output_log.append_log("INFO", f"Redimensionado para {cols}×{rows}")

    @Slot(str, bytes, int, bool)
    def _on_session_output(self, session_id: str, data: bytes, cursor: int, truncated: bool) -> None:
        if self._selected_session and self._selected_session.session_id == session_id:
            if data:
                try:
                    text = data.decode("utf-8", errors="replace")
                    self._output_log.append_log("INFO", text)
                except Exception:
                    self._output_log.append_log("INFO", f"[dados binários: {len(data)} bytes]")

    def _on_attach_clicked(self) -> None:
        if self._selected_session:
            self._ipc_client.attach_session(self._selected_session.session_id, cursor=0)

    def _on_resize_clicked(self) -> None:
        if self._selected_session:
            self._ipc_client.resize_session(
                self._selected_session.session_id,
                self._details_cols.value(),
                self._details_rows.value()
            )

    def _on_terminate_clicked(self) -> None:
        if self._selected_session:
            self._on_terminate_requested(self._selected_session.session_id, False)

    def _on_input_sent(self) -> None:
        if self._selected_session and self._selected_session.type == "terminal":
            text = self._input_field.text()
            if text:
                self._ipc_client.send_input(self._selected_session.session_id, (text + "\n").encode("utf-8"))
                self._input_field.clear()


# =============================================================================
# SETTINGS PAGE
# =============================================================================

class SettingsPage(QWidget):
    """Página de configurações do Host."""

    def __init__(self, ipc_client: IpcClient, agent_manager: 'HostAgentManager' = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._ipc_client = ipc_client
        self._agent_manager = agent_manager
        self._settings = QSettings("Aether", "Host")
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)

        title = QLabel("Configurações")
        title.setProperty("AetherTitle", "true")
        layout.addWidget(title)

        # Scroll area para configurações
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(24)

        # Seção: Configuração do Agente
        agent_group = self._create_agent_section()
        content_layout.addWidget(agent_group)

        # Seção: Inicialização
        startup_group = self._create_startup_section()
        content_layout.addWidget(startup_group)

        # Seção: Rede
        network_group = self._create_network_section()
        content_layout.addWidget(network_group)

        # Seção: Interface
        ui_group = self._create_ui_section()
        content_layout.addWidget(ui_group)

        # Seção: Atualizações
        updates_group = self._create_updates_section()
        content_layout.addWidget(updates_group)

        content_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll)

        # Botões de ação
        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch()

        self._save_btn = QPushButton("Salvar")
        self._save_btn.setProperty("AetherPrimary", "true")
        self._save_btn.clicked.connect(self._save_settings)
        buttons_layout.addWidget(self._save_btn)

        self._reset_btn = QPushButton("Restaurar Padrões")
        self._reset_btn.setProperty("AetherGhost", "true")
        self._reset_btn.clicked.connect(self._reset_settings)
        buttons_layout.addWidget(self._reset_btn)

        layout.addLayout(buttons_layout)

    def _create_agent_section(self) -> QFrame:
        frame = QFrame()
        frame.setProperty("AetherCard", "true")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)

        title = QLabel("Agente Aether Host")
        title.setProperty("AetherSubtitle", "true")
        layout.addWidget(title)

        # Pipe name
        pipe_layout = QHBoxLayout()
        pipe_layout.addWidget(QLabel("Nome do Pipe:"))
        self._pipe_name = QLineEdit()
        self._pipe_name.setPlaceholderText(r"\\.\pipe\aether-host")
        pipe_layout.addWidget(self._pipe_name, 1)
        layout.addLayout(pipe_layout)

        # Max sessions
        sessions_layout = QHBoxLayout()
        sessions_layout.addWidget(QLabel("Máx. Sessões:"))
        self._max_sessions = QSpinBox()
        self._max_sessions.setRange(1, 64)
        self._max_sessions.setValue(16)
        sessions_layout.addWidget(self._max_sessions)
        sessions_layout.addStretch()
        layout.addLayout(sessions_layout)

        # Buffer size
        buffer_layout = QHBoxLayout()
        buffer_layout.addWidget(QLabel("Buffer de Sessão (bytes):"))
        self._buffer_size = QSpinBox()
        self._buffer_size.setRange(1024, 10 * 1024 * 1024)
        self._buffer_size.setValue(65536)
        self._buffer_size.setSingleStep(1024)
        buffer_layout.addWidget(self._buffer_size)
        buffer_layout.addStretch()
        layout.addLayout(buffer_layout)

        # Log level
        log_layout = QHBoxLayout()
        log_layout.addWidget(QLabel("Nível de Log:"))
        from PySide6.QtWidgets import QComboBox
        self._log_level = QComboBox()
        self._log_level.addItems(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
        log_layout.addWidget(self._log_level)
        log_layout.addStretch()
        layout.addLayout(log_layout)

        return frame

    def _create_startup_section(self) -> QFrame:
        frame = QFrame()
        frame.setProperty("AetherCard", "true")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)

        title = QLabel("Inicialização e Comportamento")
        title.setProperty("AetherSubtitle", "true")
        layout.addWidget(title)

        from PySide6.QtWidgets import QCheckBox
        self._auto_start = QCheckBox("Iniciar agente automaticamente com o Windows")
        self._auto_start.setToolTip("Requer privilégios de administrador para configurar")
        layout.addWidget(self._auto_start)

        # Agent auto-start on UI launch
        self._agent_auto_start = QCheckBox("Iniciar agente automaticamente ao abrir Aether Host")
        self._agent_auto_start.setToolTip("Inicia o Host Agent em background quando a UI é aberta")
        self._agent_auto_start.setChecked(True)
        layout.addWidget(self._agent_auto_start)

        self._minimize_tray = QCheckBox("Minimizar para bandeja do sistema ao fechar janela")
        self._minimize_tray.setChecked(True)
        layout.addWidget(self._minimize_tray)

        self._start_minimized = QCheckBox("Iniciar minimizado na bandeja")
        layout.addWidget(self._start_minimized)

        self._close_to_tray = QCheckBox("Fechar janela minimiza para bandeja (não encerra)")
        self._close_to_tray.setChecked(True)
        layout.addWidget(self._close_to_tray)

        return frame

    def _create_network_section(self) -> QFrame:
        frame = QFrame()
        frame.setProperty("AetherCard", "true")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)

        title = QLabel("Rede e Conexão")
        title.setProperty("AetherSubtitle", "true")
        layout.addWidget(title)

        from PySide6.QtWidgets import QCheckBox, QLineEdit
        self._enable_tailscale = QCheckBox("Integrar com Tailscale")
        self._enable_tailscale.setToolTip("Permite conexão via rede Tailscale (requer Tailscale instalado)")
        layout.addWidget(self._enable_tailscale)

        self._tailscale_ip = QLineEdit()
        self._tailscale_ip.setPlaceholderText("IP Tailscale (ex: 100.x.x.x)")
        self._tailscale_ip.setEnabled(False)
        layout.addWidget(self._tailscale_ip)

        self._enable_tailscale.toggled.connect(self._tailscale_ip.setEnabled)

        self._enable_sunshine = QCheckBox("Integrar com Sunshine")
        self._enable_sunshine.setToolTip("Integração para streaming de jogos (requer Sunshine instalado)")
        layout.addWidget(self._enable_sunshine)

        self._sunshine_port = QSpinBox()
        self._sunshine_port.setRange(1, 65535)
        self._sunshine_port.setValue(47989)
        self._sunshine_port.setEnabled(False)
        layout.addWidget(self._sunshine_port)

        self._enable_sunshine.toggled.connect(self._sunshine_port.setEnabled)

        self._enable_wol = QCheckBox("Wake-on-LAN (via J4 ou rede local)")
        self._enable_wol.setToolTip("Permite ligar o PC remotamente (requer configuração de hardware)")
        layout.addWidget(self._enable_wol)

        return frame

    def _create_ui_section(self) -> QFrame:
        frame = QFrame()
        frame.setProperty("AetherCard", "true")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)

        title = QLabel("Interface")
        title.setProperty("AetherSubtitle", "true")
        layout.addWidget(title)

        from PySide6.QtWidgets import QCheckBox
        self._show_notifications = QCheckBox("Mostrar notificações do sistema")
        self._show_notifications.setChecked(True)
        layout.addWidget(self._show_notifications)

        self._animations = QCheckBox("Animações suaves")
        self._animations.setChecked(True)
        layout.addWidget(self._animations)

        return frame

    def _create_updates_section(self) -> QFrame:
        frame = QFrame()
        frame.setProperty("AetherCard", "true")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)

        title = QLabel("Atualizações")
        title.setProperty("AetherSubtitle", "true")
        layout.addWidget(title)

        from PySide6.QtWidgets import QCheckBox
        self._auto_check_updates = QCheckBox("Verificar atualizações automaticamente")
        self._auto_check_updates.setChecked(True)
        layout.addWidget(self._auto_check_updates)

        self._check_interval = QSpinBox()
        self._check_interval.setRange(1, 168)
        self._check_interval.setValue(24)
        self._check_interval.setSuffix(" horas")
        layout.addWidget(self._check_interval)

        self._check_now_btn = QPushButton("Verificar Agora")
        self._check_now_btn.setProperty("AetherGhost", "true")
        self._check_now_btn.clicked.connect(self._check_updates)
        layout.addWidget(self._check_now_btn)

        return frame

    def _load_settings(self) -> None:
        self._pipe_name.setText(self._settings.value("pipe_name", r"\\.\pipe\aether-host"))
        self._max_sessions.setValue(int(self._settings.value("max_sessions", 16)))
        self._buffer_size.setValue(int(self._settings.value("buffer_size", 65536)))
        self._log_level.setCurrentText(self._settings.value("log_level", "INFO"))
        self._auto_start.setChecked(self._settings.value("auto_start", False, type=bool))
        self._agent_auto_start.setChecked(self._settings.value("agent_auto_start", True, type=bool))
        self._minimize_tray.setChecked(self._settings.value("minimize_tray", True, type=bool))
        self._start_minimized.setChecked(self._settings.value("start_minimized", False, type=bool))
        self._close_to_tray.setChecked(self._settings.value("close_to_tray", True, type=bool))
        self._enable_tailscale.setChecked(self._settings.value("enable_tailscale", False, type=bool))
        self._tailscale_ip.setText(self._settings.value("tailscale_ip", ""))
        self._enable_sunshine.setChecked(self._settings.value("enable_sunshine", False, type=bool))
        self._sunshine_port.setValue(int(self._settings.value("sunshine_port", 47989)))
        self._enable_wol.setChecked(self._settings.value("enable_wol", False, type=bool))
        self._show_notifications.setChecked(self._settings.value("show_notifications", True, type=bool))
        self._animations.setChecked(self._settings.value("animations", True, type=bool))
        self._auto_check_updates.setChecked(self._settings.value("auto_check_updates", True, type=bool))
        self._check_interval.setValue(int(self._settings.value("check_interval", 24)))

    def _save_settings(self) -> None:
        self._settings.setValue("pipe_name", self._pipe_name.text())
        self._settings.setValue("max_sessions", self._max_sessions.value())
        self._settings.setValue("buffer_size", self._buffer_size.value())
        self._settings.setValue("log_level", self._log_level.currentText())
        self._settings.setValue("auto_start", self._auto_start.isChecked())
        self._settings.setValue("agent_auto_start", self._agent_auto_start.isChecked())
        self._settings.setValue("minimize_tray", self._minimize_tray.isChecked())
        self._settings.setValue("start_minimized", self._start_minimized.isChecked())
        self._settings.setValue("close_to_tray", self._close_to_tray.isChecked())
        self._settings.setValue("enable_tailscale", self._enable_tailscale.isChecked())
        self._settings.setValue("tailscale_ip", self._tailscale_ip.text())
        self._settings.setValue("enable_sunshine", self._enable_sunshine.isChecked())
        self._settings.setValue("sunshine_port", self._sunshine_port.value())
        self._settings.setValue("enable_wol", self._enable_wol.isChecked())
        self._settings.setValue("show_notifications", self._show_notifications.isChecked())
        self._settings.setValue("animations", self._animations.isChecked())
        self._settings.setValue("auto_check_updates", self._auto_check_updates.isChecked())
        self._settings.setValue("check_interval", self._check_interval.value())

        # Repassar configuração de auto-start do agente para o gerenciador
        if self._agent_manager:
            self._agent_manager.save_agent_settings(self._agent_auto_start.isChecked())

        # Aplicar configurações que exigem reinício do agente
        QMessageBox.information(self, "Configurações Salvas", "As configurações foram salvas. Algumas alterações exigem reinício do agente.")

    def _reset_settings(self) -> None:
        reply = QMessageBox.question(
            self,
            "Restaurar Padrões",
            "Tem certeza que deseja restaurar todas as configurações para os valores padrão?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._settings.clear()
            self._load_settings()

    def _check_updates(self) -> None:
        QMessageBox.information(self, "Atualizações", "Verificação de atualizações - Em desenvolvimento")


# =============================================================================
# LOGS PAGE
# =============================================================================

class LogsPage(QWidget):
    """Página de logs e diagnósticos."""

    def __init__(self, ipc_client: IpcClient, parent: QWidget | None = None):
        super().__init__(parent)
        self._ipc_client = ipc_client
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("Logs e Diagnósticos")
        title.setProperty("AetherTitle", "true")
        header_layout.addWidget(title)

        header_layout.addStretch()

        self._clear_btn = QPushButton("Limpar")
        self._clear_btn.setProperty("AetherGhost", "true")
        self._clear_btn.clicked.connect(self._clear_logs)
        header_layout.addWidget(self._clear_btn)

        self._export_btn = QPushButton("Exportar")
        self._export_btn.setProperty("AetherGhost", "true")
        header_layout.addWidget(self._export_btn)

        layout.addLayout(header_layout)

        # Filtros
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Nível:"))

        from PySide6.QtWidgets import QComboBox
        self._level_filter = QComboBox()
        self._level_filter.addItems(["Todos", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
        filter_layout.addWidget(self._level_filter)

        filter_layout.addWidget(QLabel("Buscar:"))
        from PySide6.QtWidgets import QLineEdit
        self._search_filter = QLineEdit()
        self._search_filter.setPlaceholderText("Filtrar mensagens...")
        filter_layout.addWidget(self._search_filter, 1)

        layout.addLayout(filter_layout)

        # Log view
        self._log_view = AetherLogView()
        layout.addWidget(self._log_view)

        # Info de versão
        version_frame = QFrame()
        version_frame.setProperty("AetherCard", "true")
        version_layout = QVBoxLayout(version_frame)
        version_layout.setContentsMargins(16, 12, 16, 16)
        version_layout.setSpacing(8)

        version_title = QLabel("Informações de Versão")
        version_title.setProperty("AetherSubtitle", "true")
        version_layout.addWidget(version_title)

        self._version_info = QLabel()
        self._version_info.setProperty("AetherSecondary", "true")
        version_layout.addWidget(self._version_info)

        layout.addWidget(version_frame)

    def _clear_logs(self) -> None:
        self._log_view.clear()

    def add_log(self, level: str, message: str) -> None:
        self._log_view.append_log(level, message)


# =============================================================================
# MAIN WINDOW
# =============================================================================

class MainWindow(QMainWindow):
    """Janela principal do Aether Host Desktop UI."""

    def __init__(self, pipe_name: str = r"\\.\pipe\aether-host"):
        super().__init__()
        self._pipe_name = pipe_name
        self._ipc_client = IpcClient(pipe_name)
        self._agent_manager = HostAgentManager(self)  # Gerenciador do Host Agent
        self._tray_icon: Optional[QSystemTrayIcon] = None
        self._updater: Optional[PeriodicUpdater] = None
        self._close_to_tray = True
        self._minimize_to_tray = True

        self._setup_window()
        self._setup_ui()
        self._setup_tray()
        self._connect_signals()
        self._connect_agent_signals()
        self._load_window_state()

        # Auto-iniciar agente se configurado
        if self._agent_manager._auto_start:
            QTimer.singleShot(500, self._agent_manager.start_agent)

        # Conectar ao IPC do agente
        QTimer.singleShot(1000, self._ipc_client.connect)

    def _setup_window(self) -> None:
        self.setWindowTitle("Aether Host")
        self.setMinimumSize(1200, 720)
        self.resize(1400, 800)

        # Ícone
        self.setWindowIcon(create_tray_icon())

        # Remover frame nativo para estilo customizado (opcional)
        # self.setWindowFlags(Qt.WindowType.FramelessWindowHint)

    def _setup_ui(self) -> None:
        # Widget central com sidebar + conteúdo
        central = QWidget()
        self.setCentralWidget(central)

        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Sidebar
        self._sidebar = AetherSidebar()
        self._sidebar.navigation_changed.connect(self._on_navigation_changed)
        layout.addWidget(self._sidebar)

        # Área de conteúdo (stacked widget)
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background-color: transparent; border: none;")

        # Páginas
        self._dashboard = DashboardPage(self._ipc_client)
        self._catalog = CatalogPage(self._ipc_client)
        self._sessions = SessionsPage(self._ipc_client)
        self._settings = SettingsPage(self._ipc_client, self._agent_manager)
        self._logs = LogsPage(self._ipc_client)

        self._stack.addWidget(self._dashboard)      # 0
        self._stack.addWidget(self._catalog)        # 1
        self._stack.addWidget(self._sessions)       # 2
        self._stack.addWidget(self._settings)       # 3
        self._stack.addWidget(self._logs)           # 4

        layout.addWidget(self._stack, 1)

        # Status bar
        self._status_bar = self.statusBar()
        self._status_bar.setStyleSheet(f"""
            QStatusBar {{
                background-color: #0D1117;
                color: #8B949E;
                border-top: 1px solid #30363D;
            }}
        """)

        self._status_version = QLabel("Aether Host 0.1.0-fase4.0")
        self._status_version.setProperty("AetherMuted", "true")
        self._status_bar.addPermanentWidget(self._status_version)

        self._status_ipc = QLabel("IPC: Desconectado")
        self._status_ipc.setProperty("AetherMuted", "true")
        self._status_bar.addPermanentWidget(self._status_ipc)

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self._tray_icon = QSystemTrayIcon(self)
        self._tray_icon.setIcon(create_tray_icon())
        self._tray_icon.setToolTip("Aether Host")

        # Menu da bandeja
        tray_menu = QMenu()

        show_action = QAction("Mostrar", self)
        show_action.triggered.connect(self.show_normal)
        tray_menu.addAction(show_action)

        hide_action = QAction("Ocultar", self)
        hide_action.triggered.connect(self.hide)
        tray_menu.addAction(hide_action)

        tray_menu.addSeparator()

        # Status do agente no menu
        self._tray_status_action = QAction("Agente: Desconectado", self)
        self._tray_status_action.setEnabled(False)
        tray_menu.addAction(self._tray_status_action)

        tray_menu.addSeparator()

        quit_action = QAction("Sair", self)
        quit_action.triggered.connect(self._quit_application)
        tray_menu.addAction(quit_action)

        self._tray_icon.setContextMenu(tray_menu)
        self._tray_icon.activated.connect(self._on_tray_activated)
        self._tray_icon.show()

    def _connect_signals(self) -> None:
        self._ipc_client.connected.connect(self._on_ipc_connected)
        self._ipc_client.disconnected.connect(self._on_ipc_disconnected)
        self._ipc_client.error_occurred.connect(self._on_ipc_error)

    def _connect_agent_signals(self) -> None:
        """Conecta sinais do HostAgentManager à UI."""
        self._agent_manager.agent_started.connect(self._on_agent_started)
        self._agent_manager.agent_stopped.connect(self._on_agent_stopped)
        self._agent_manager.agent_status_changed.connect(self._on_agent_status_changed)

    def _on_agent_started(self) -> None:
        """Callback quando agente inicia."""
        self._sidebar.set_connection_status("connecting")
        self._status_ipc.setText("IPC: Conectando ao agente...")
        self._status_ipc.setProperty("AetherStatus", "warning")
        self._status_ipc.style().unpolish(self._status_ipc)
        self._status_ipc.style().polish(self._status_ipc)

        if self._tray_icon:
            self._tray_status_action.setText("Agente: Iniciando...")

    def _on_agent_stopped(self, reason: str) -> None:
        """Callback quando agente para."""
        self._sidebar.set_connection_status("disconnected")
        self._status_ipc.setText(f"IPC: Agente parado ({reason})")
        self._status_ipc.setProperty("AetherStatus", "offline")
        self._status_ipc.style().unpolish(self._status_ipc)
        self._status_ipc.style().polish(self._status_ipc)

        if self._tray_icon:
            self._tray_status_action.setText(f"Agente: Parado ({reason})")

    def _on_agent_status_changed(self, status: str, message: str) -> None:
        """Callback de mudança de status do agente."""
        self._logs.add_log("INFO", f"[Agent] {message}")

    def _on_navigation_changed(self, item_id: str) -> None:
        page_map = {
            "dashboard": 0,
            "catalog": 1,
            "sessions": 2,
            "settings": 3,
            "logs": 4,
        }
        if item_id in page_map:
            self._stack.setCurrentIndex(page_map[item_id])
            if item_id == "catalog":
                self._catalog._refresh()
            elif item_id == "sessions":
                self._sessions._refresh()

    def _on_ipc_connected(self) -> None:
        self._sidebar.set_connection_status("connected")
        self._status_ipc.setText("IPC: Conectado")
        self._status_ipc.setProperty("AetherStatus", "online")
        self._status_ipc.style().unpolish(self._status_ipc)
        self._status_ipc.style().polish(self._status_ipc)

        if self._tray_icon:
            self._tray_status_action.setText("Agente: Conectado")

        # Iniciar atualizações periódicas
        self._updater = PeriodicUpdater(self._ipc_client, interval=5.0)
        self._updater.start()

        # Refresh inicial
        self._ipc_client.health_check(lambda h: None)
        self._ipc_client.list_catalog(lambda c: None)
        self._ipc_client.list_sessions(lambda s: None)

    def _on_ipc_disconnected(self, reason: str) -> None:
        self._sidebar.set_connection_status("disconnected")
        self._status_ipc.setText(f"IPC: Desconectado ({reason})")
        self._status_ipc.setProperty("AetherStatus", "offline")
        self._status_ipc.style().unpolish(self._status_ipc)
        self._status_ipc.style().polish(self._status_ipc)

        if self._tray_icon:
            self._tray_status_action.setText(f"Agente: Desconectado ({reason})")

        if self._updater:
            self._updater.stop()
            self._updater = None

    def _on_ipc_error(self, message: str) -> None:
        self._logs.add_log("ERROR", message)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_normal()

    def show_normal(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def _quit_application(self) -> None:
        self._close_to_tray = False
        self._minimize_to_tray = False
        # Parar o agente se foi auto-iniciado por esta instância da UI
        if self._agent_manager and self._agent_manager.is_agent_running():
            self._agent_manager.stop_agent()
        if self._tray_icon:
            self._tray_icon.hide()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        settings = QSettings("Aether", "Host")
        self._close_to_tray = settings.value("close_to_tray", True, type=bool)
        self._minimize_to_tray = settings.value("minimize_tray", True, type=bool)

        if self._close_to_tray and self._tray_icon and self._tray_icon.isVisible():
            event.ignore()
            self.hide()
            if self._tray_icon:
                self._tray_icon.showMessage(
                    "Aether Host",
                    "Aplicativo minimizado para a bandeja. Clique duas vezes para restaurar.",
                    QSystemTrayIcon.MessageIcon.Information,
                    3000
                )
        else:
            self._save_window_state()
            if self._updater:
                self._updater.stop()
            if self._tray_icon:
                self._tray_icon.hide()
            self._ipc_client.disconnect()
            event.accept()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._save_window_state()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._load_window_state()

    def _save_window_state(self) -> None:
        settings = QSettings("Aether", "Host")
        settings.setValue("geometry", self.saveGeometry())
        settings.setValue("windowState", self.saveState())

    def _load_window_state(self) -> None:
        settings = QSettings("Aether", "Host")
        geometry = settings.value("geometry")
        state = settings.value("windowState")
        if geometry:
            self.restoreGeometry(geometry)
        if state:
            self.restoreState(state)


# =============================================================================
# ENTRY POINT
# =============================================================================

def main() -> int:
    from PySide6.QtWidgets import QApplication

    print("DEBUG: Creating QApplication", flush=True)
    app = QApplication(sys.argv)
    app.setApplicationName("Aether Host")
    app.setApplicationVersion("0.1.0-fase4.0")
    app.setOrganizationName("Aether")
    app.setOrganizationDomain("aether.local")

    # Aplicar tema
    print("DEBUG: Applying theme", flush=True)
    apply_aether_theme(app)

    # Verificar se já existe instância rodando (single instance)
    # TODO: Implementar single instance com shared memory ou local socket

    # Criar e mostrar janela principal
    pipe_name = r"\\.\pipe\aether-host"
    # Permitir override via command line
    for arg in sys.argv[1:]:
        if arg.startswith("--pipe="):
            pipe_name = arg.split("=", 1)[1]

    print("DEBUG: Creating MainWindow", flush=True)
    window = MainWindow(pipe_name)

    # Verificar se deve iniciar minimizado
    print("DEBUG: Checking settings", flush=True)
    settings = QSettings("Aether", "Host")
    if settings.value("start_minimized", False, type=bool):
        print("DEBUG: Hiding window", flush=True)
        window.hide()
    else:
        print("DEBUG: Showing window", flush=True)
        window.show()

    print("DEBUG: Calling app.exec()", flush=True)
    result = app.exec()
    print(f"DEBUG: app.exec() returned {result}", flush=True)
    return result


if __name__ == "__main__":
    sys.exit(main())