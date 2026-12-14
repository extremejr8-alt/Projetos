"""
Widgets personalizados do Aether Host Desktop UI.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QRect, QPoint, Signal, QPropertyAnimation, QEasingCurve, QSize
from PySide6.QtGui import QPainter, QColor, QFont, QPen, QBrush, QLinearGradient, QPixmap, QIcon
from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame, QProgressBar,
    QGraphicsDropShadowEffect, QSizePolicy, QToolTip,
    QPushButton, QLineEdit, QSpinBox, QComboBox, QCheckBox,
    QPlainTextEdit, QScrollArea, QGridLayout
)

from aether_host.desktop_ui.styles import (
    AETHER_BLACK, AETHER_NAVY, AETHER_DARK_BG, AETHER_CARD_BG,
    AETHER_BORDER, AETHER_BORDER_LIGHT, AETHER_ELECTRIC_BLUE, AETHER_PURPLE,
    AETHER_GREEN, AETHER_AMBER, AETHER_RED, AETHER_PINK, AETHER_CYAN,
    AETHER_TEXT_PRIMARY, AETHER_TEXT_SECONDARY, AETHER_TEXT_MUTED,
    AETHER_ONLINE, AETHER_OFFLINE, AETHER_WARNING, AETHER_DEGRADED,
)

# Export for use in methods that reference them
__all_colors__ = {
    'AETHER_ELECTRIC_BLUE': AETHER_ELECTRIC_BLUE,
    'AETHER_PURPLE': AETHER_PURPLE,
    'AETHER_CYAN': AETHER_CYAN,
    'AETHER_AMBER': AETHER_AMBER,
    'AETHER_PINK': AETHER_PINK,
    'AETHER_GREEN': AETHER_GREEN,
    'AETHER_RED': AETHER_RED,
    'AETHER_TEXT_SECONDARY': AETHER_TEXT_SECONDARY,
    'AETHER_TEXT_MUTED': AETHER_TEXT_MUTED,
    'AETHER_BORDER': AETHER_BORDER,
    'AETHER_BORDER_LIGHT': AETHER_BORDER_LIGHT,
    'AETHER_BLACK': AETHER_BLACK,
    'AETHER_NAVY': AETHER_NAVY,
    'AETHER_DARK_BG': AETHER_DARK_BG,
    'AETHER_CARD_BG': AETHER_CARD_BG,
    'AETHER_ONLINE': AETHER_ONLINE,
    'AETHER_OFFLINE': AETHER_OFFLINE,
    'AETHER_WARNING': AETHER_WARNING,
    'AETHER_DEGRADED': AETHER_DEGRADED,
}


# =============================================================================
# STATUS INDICATOR (LED animado)
# =============================================================================

class AetherStatusIndicator(QWidget):
    """Indicador de status tipo LED com animação de pulso."""

    def __init__(self, size: int = 12, parent: QWidget | None = None):
        super().__init__(parent)
        self._size = size
        self._status = "offline"  # online, offline, warning, degraded, connecting
        self._pulse = False
        self.setFixedSize(size, size)

        # Timer para animação de pulso
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(1000)
        self._pulse_timer.timeout.connect(self._toggle_pulse)

    @property
    def status(self) -> str:
        return self._status

    @status.setter
    def status(self, value: str) -> None:
        if value != self._status:
            self._status = value
            self._update_pulse_timer()
            self.update()

    def _update_pulse_timer(self) -> None:
        """Atualiza timer de pulso baseado no status."""
        if self._status in ("online", "connecting"):
            self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._pulse = False
            self.update()

    def _toggle_pulse(self) -> None:
        self._pulse = not self._pulse
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Cor base do status
        if self._status == "online":
            base_color = AETHER_GREEN
        elif self._status == "connecting":
            base_color = AETHER_CYAN
        elif self._status == "warning":
            base_color = AETHER_AMBER
        elif self._status == "degraded":
            base_color = AETHER_PURPLE
        else:  # offline
            base_color = AETHER_OFFLINE

        # Calcular cor com pulso
        if self._pulse and self._status in ("online", "connecting"):
            # Brilho máximo no pulso
            color = base_color
        else:
            # Opacidade reduzida
            color = QColor(base_color)
            color.setAlpha(180)

        # Desenhar círculo
        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.setBrush(QBrush(color))
        painter.setPen(QPen(QColor(base_color).darker(150), 1))
        painter.drawEllipse(rect)

        # Brilho interno (glow) quando online
        if self._status == "online" and self._pulse:
            glow_rect = rect.adjusted(2, 2, -2, -2)
            glow_color = QColor(base_color)
            glow_color.setAlpha(100)
            painter.setBrush(QBrush(glow_color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(glow_rect)


# =============================================================================
# METRIC CARD
# =============================================================================

class AetherMetricCard(QFrame):
    """Card de métrica com título, valor e tendência."""

    def __init__(self, title: str, value: str = "—", unit: str = "",
                 trend: str = "", trend_up: bool = True,
                 accent_color: QColor | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("AetherMetricCard")
        self.setProperty("AetherCard", "true")

        self._title = title
        self._value = value
        self._unit = unit
        self._trend = trend
        self._trend_up = trend_up
        self._accent_color = accent_color or AETHER_ELECTRIC_BLUE

        self._setup_ui()
        self._apply_shadow()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)

        # Título
        self._title_label = QLabel(self._title)
        self._title_label.setProperty("AetherSecondary", "true")
        self._title_label.setFont(QFont("Segoe UI", 8, QFont.Weight.Medium))
        layout.addWidget(self._title_label)

        # Valor + unidade
        value_layout = QHBoxLayout()
        value_layout.setSpacing(4)

        self._value_label = QLabel(self._value)
        self._value_label.setFont(QFont("Segoe UI", 20, QFont.Weight.DemiBold))
        self._value_label.setStyleSheet(f"color: {self._accent_color.name()};")
        value_layout.addWidget(self._value_label)

        if self._unit:
            self._unit_label = QLabel(self._unit)
            self._unit_label.setProperty("AetherMuted", "true")
            self._unit_label.setFont(QFont("Segoe UI", 10))
            value_layout.addWidget(self._unit_label)

        value_layout.addStretch()
        layout.addLayout(value_layout)

        # Tendência
        if self._trend:
            self._trend_label = QLabel(self._trend)
            self._trend_label.setFont(QFont("Segoe UI", 8))
            trend_color = AETHER_GREEN if self._trend_up else AETHER_RED
            self._trend_label.setStyleSheet(f"color: {trend_color.name()};")
            layout.addWidget(self._trend_label)

    def _apply_shadow(self) -> None:
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 2)
        shadow.setColor(QColor(0, 0, 0, 60))
        self.setGraphicsEffect(shadow)

    def update_value(self, value: str, trend: str = "", trend_up: bool = True) -> None:
        """Atualiza valor e tendência."""
        self._value = value
        self._value_label.setText(value)
        if trend:
            self._trend = trend
            self._trend_up = trend_up
            if hasattr(self, '_trend_label'):
                self._trend_label.setText(trend)
                trend_color = AETHER_GREEN if trend_up else AETHER_RED
                self._trend_label.setStyleSheet(f"color: {trend_color.name()};")

    def set_accent_color(self, color: QColor) -> None:
        self._accent_color = color
        self._value_label.setStyleSheet(f"color: {color.name()};")

    def enterEvent(self, event) -> None:
        self.setStyleSheet("border-color: " + AETHER_BORDER_LIGHT.name() + ";")
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.setStyleSheet("border-color: " + AETHER_BORDER.name() + ";")
        super().leaveEvent(event)


# =============================================================================
# SESSION ROW (para lista de sessões)
# =============================================================================

class AetherSessionRow(QFrame):
    """Linha representando uma sessão na lista."""

    clicked = Signal(str)  # session_id
    attach_requested = Signal(str)
    terminate_requested = Signal(str, bool)  # session_id, force

    def __init__(self, session_data: dict, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("AetherSessionRow")
        self.setFixedHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._session_id = session_data.get("session_id", "")
        self._item_id = session_data.get("item_id", "")
        self._state = session_data.get("state", "unknown")
        self._pid = session_data.get("pid", 0)
        self._type = session_data.get("type", "unknown")
        self._cols = session_data.get("cols", 80)
        self._rows = session_data.get("rows", 24)
        self._client_attached = session_data.get("client_attached", False)

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        # Status indicator
        self._status_indicator = AetherStatusIndicator(10)
        self._update_status_indicator()
        layout.addWidget(self._status_indicator)

        # Info principal
        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)

        # Session ID + tipo
        top_layout = QHBoxLayout()
        top_layout.setSpacing(8)

        self._session_label = QLabel(self._session_id[:12] + "…" if len(self._session_id) > 12 else self._session_id)
        self._session_label.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        top_layout.addWidget(self._session_label)

        # Tipo badge
        self._type_label = QLabel(self._type.upper())
        self._type_label.setFont(QFont("Segoe UI", 7, QFont.Weight.Medium))
        self._type_label.setFixedHeight(16)
        self._type_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        type_colors = {
            "terminal": AETHER_ELECTRIC_BLUE,
            "process": AETHER_PURPLE,
            "web": AETHER_CYAN,
            "desktop": AETHER_AMBER,
            "game": AETHER_PINK,
        }
        type_color = type_colors.get(self._type, AETHER_TEXT_SECONDARY)
        self._type_label.setStyleSheet(f"""
            background-color: {type_color.name()}33;
            color: {type_color.name()};
            border-radius: 3px;
            padding: 0 6px;
        """)
        top_layout.addWidget(self._type_label)

        top_layout.addStretch()

        # PID
        if self._pid > 0:
            self._pid_label = QLabel(f"PID: {self._pid}")
            self._pid_label.setProperty("AetherMuted", "true")
            self._pid_label.setFont(QFont("Segoe UI", 7))
            top_layout.addWidget(self._pid_label)

        info_layout.addLayout(top_layout)

        # Item ID + dims
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(8)

        self._item_label = QLabel(self._item_id)
        self._item_label.setProperty("AetherSecondary", "true")
        self._item_label.setFont(QFont("Segoe UI", 8))
        bottom_layout.addWidget(self._item_label)

        # Dimensões se terminal
        if self._type == "terminal":
            self._dims_label = QLabel(f"{self._cols}×{self._rows}")
            self._dims_label.setProperty("AetherMuted", "true")
            self._dims_label.setFont(QFont("Segoe UI", 7))
            bottom_layout.addWidget(self._dims_label)

        bottom_layout.addStretch()

        # Attached indicator
        if self._client_attached:
            self._attached_label = QLabel("● Conectado")
            self._attached_label.setProperty("AetherStatus", "online")
            self._attached_label.setFont(QFont("Segoe UI", 7))
            bottom_layout.addWidget(self._attached_label)

        info_layout.addLayout(bottom_layout)
        layout.addLayout(info_layout, 1)

        # Ações
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(4)

        self._attach_btn = QPushButton("Anexar")
        self._attach_btn.setProperty("AetherGhost", "true")
        self._attach_btn.setFixedHeight(28)
        self._attach_btn.setFont(QFont("Segoe UI", 8))
        self._attach_btn.clicked.connect(lambda: self.attach_requested.emit(self._session_id))
        actions_layout.addWidget(self._attach_btn)

        self._terminate_btn = QPushButton("Encerrar")
        self._terminate_btn.setProperty("AetherDanger", "true")
        self._terminate_btn.setFixedHeight(28)
        self._terminate_btn.setFont(QFont("Segoe UI", 8))
        self._terminate_btn.clicked.connect(lambda: self.terminate_requested.emit(self._session_id, False))
        actions_layout.addWidget(self._terminate_btn)

        layout.addLayout(actions_layout)

    def _update_status_indicator(self) -> None:
        state_map = {
            "starting": "connecting",
            "running": "online",
            "exited": "offline",
            "error": "degraded",
        }
        self._status_indicator.status = state_map.get(self._state, "offline")

    def update_state(self, state: str, pid: int = 0, client_attached: bool = False) -> None:
        """Atualiza estado da sessão."""
        self._state = state
        if pid > 0:
            self._pid = pid
        self._client_attached = client_attached
        self._update_status_indicator()
        self._update_ui()

    def _update_ui(self) -> None:
        # Atualizar labels conforme necessário
        if hasattr(self, '_attached_label'):
            self._attached_label.setVisible(self._client_attached)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._session_id)
        super().mousePressEvent(event)


# =============================================================================
# CATALOG ITEM CARD
# =============================================================================

class AetherCatalogCard(QFrame):
    """Card representando um item do catálogo."""

    launch_requested = Signal(str)  # item_id
    configure_requested = Signal(str)

    def __init__(self, item_data: dict, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("AetherCatalogCard")
        self.setProperty("AetherCard", "true")
        self.setFixedHeight(120)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._item_id = item_data.get("item_id", "")
        self._item_type = item_data.get("item_type", "unknown")
        self._display_name = item_data.get("display_name", "")
        self._requires_confirmation = item_data.get("requires_confirmation", False)
        self._persistence_policy = item_data.get("persistence_policy", "ephemeral")

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(16)

        # Ícone por tipo
        self._icon_label = QLabel()
        self._icon_label.setFixedSize(48, 48)
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_label.setFont(QFont("Segoe UI", 20))
        type_icons = {
            "terminal": "💻",
            "web": "🌐",
            "desktop": "🖥️",
            "game": "🎮",
            "process": "⚙️",
        }
        self._icon_label.setText(type_icons.get(self._item_type, "📦"))
        layout.addWidget(self._icon_label)

        # Info
        info_layout = QVBoxLayout()
        info_layout.setSpacing(4)

        self._name_label = QLabel(self._display_name)
        self._name_label.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        info_layout.addWidget(self._name_label)

        self._id_label = QLabel(self._item_id)
        self._id_label.setProperty("AetherMuted", "true")
        self._id_label.setFont(QFont("Segoe UI", 8))
        info_layout.addWidget(self._id_label)

        # Badges
        badges_layout = QHBoxLayout()
        badges_layout.setSpacing(6)

        type_colors = {
            "terminal": AETHER_ELECTRIC_BLUE,
            "web": AETHER_CYAN,
            "desktop": AETHER_AMBER,
            "game": AETHER_PINK,
            "process": AETHER_PURPLE,
        }
        type_color = type_colors.get(self._item_type, AETHER_TEXT_SECONDARY)

        self._type_badge = QLabel(self._item_type.capitalize())
        self._type_badge.setFont(QFont("Segoe UI", 7, QFont.Weight.Medium))
        self._type_badge.setFixedHeight(18)
        self._type_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._type_badge.setStyleSheet(f"""
            background-color: {type_color.name()}33;
            color: {type_color.name()};
            border-radius: 3px;
            padding: 0 8px;
        """)
        badges_layout.addWidget(self._type_badge)

        if self._requires_confirmation:
            self._confirm_badge = QLabel("Confirmação")
            self._confirm_badge.setFont(QFont("Segoe UI", 7, QFont.Weight.Medium))
            self._confirm_badge.setFixedHeight(18)
            self._confirm_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._confirm_badge.setStyleSheet(f"""
                background-color: {AETHER_AMBER.name()}33;
                color: {AETHER_AMBER.name()};
                border-radius: 3px;
                padding: 0 8px;
            """)
            badges_layout.addWidget(self._confirm_badge)

        persistence_text = "Persistente" if self._persistence_policy == "persist" else "Efêmero"
        persistence_color = AETHER_GREEN if self._persistence_policy == "persist" else AETHER_TEXT_SECONDARY
        self._persistence_badge = QLabel(persistence_text)
        self._persistence_badge.setFont(QFont("Segoe UI", 7, QFont.Weight.Medium))
        self._persistence_badge.setFixedHeight(18)
        self._persistence_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._persistence_badge.setStyleSheet(f"""
            background-color: {persistence_color.name()}33;
            color: {persistence_color.name()};
            border-radius: 3px;
            padding: 0 8px;
        """)
        badges_layout.addWidget(self._persistence_badge)

        badges_layout.addStretch()
        info_layout.addLayout(badges_layout)
        info_layout.addStretch()

        layout.addLayout(info_layout, 1)

        # Botão de lançamento
        self._launch_btn = QPushButton("Iniciar")
        self._launch_btn.setProperty("AetherPrimary", "true")
        self._launch_btn.setFixedSize(80, 36)
        self._launch_btn.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        self._launch_btn.clicked.connect(lambda: self.launch_requested.emit(self._item_id))
        layout.addWidget(self._launch_btn)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            # Clique no card (fora do botão) -> configurar
            if not self._launch_btn.underMouse():
                self.configure_requested.emit(self._item_id)
        super().mousePressEvent(event)


# =============================================================================
# LOG VIEWER
# =============================================================================

class AetherLogView(QWidget):
    """Visualizador de logs com coloração por nível."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        from PySide6.QtWidgets import QPlainTextEdit
        self._text_edit = QPlainTextEdit()
        self._text_edit.setProperty("AetherLog", "true")
        self._text_edit.setReadOnly(True)
        self._text_edit.setMaximumBlockCount(10000)
        layout.addWidget(self._text_edit)

    def append_log(self, level: str, message: str, timestamp: str | None = None) -> None:
        """Adiciona entrada de log."""
        import datetime
        if timestamp is None:
            timestamp = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]

        level_colors = {
            "DEBUG": AETHER_TEXT_MUTED,
            "INFO": AETHER_ELECTRIC_BLUE,
            "WARNING": AETHER_AMBER,
            "ERROR": AETHER_RED,
            "CRITICAL": AETHER_PINK,
        }
        color = level_colors.get(level.upper(), AETHER_TEXT_PRIMARY)

        # Formatar com HTML para cores
        html = f'<span style="color:{AETHER_TEXT_MUTED.name()}">[{timestamp}]</span> '
        html += f'<span style="color:{color.name()};font-weight:bold">[{level.upper()}]</span> '
        html += f'<span style="color:{AETHER_TEXT_PRIMARY.name()}">{message}</span>'

        self._text_edit.appendHtml(html)

        # Auto-scroll
        scrollbar = self._text_edit.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def clear(self) -> None:
        self._text_edit.clear()


# =============================================================================
# SIDEBAR NAVIGATION
# =============================================================================

class AetherNavItem(QFrame):
    """Item de navegação na sidebar."""

    clicked = Signal(str)  # item_id

    def __init__(self, item_id: str, label: str, icon: str = "",
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("AetherNavItem")
        self._item_id = item_id
        self._selected = False

        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        if icon:
            self._icon = QLabel(icon)
            self._icon.setFont(QFont("Segoe UI", 16))
            self._icon.setFixedWidth(28)
            self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self._icon)

        self._label = QLabel(label)
        self._label.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        layout.addWidget(self._label)
        layout.addStretch()

        self._update_style()

    @property
    def selected(self) -> bool:
        return self._selected

    @selected.setter
    def selected(self, value: bool) -> None:
        if value != self._selected:
            self._selected = value
            self._update_style()

    def _update_style(self) -> None:
        if self._selected:
            self.setStyleSheet(f"""
                AetherNavItem {{
                    background-color: {AETHER_ELECTRIC_BLUE.name()}22;
                    border-left: 3px solid {AETHER_ELECTRIC_BLUE.name()};
                    border-radius: 0;
                }}
                AetherNavItem QLabel {{
                    color: {AETHER_ELECTRIC_BLUE.name()};
                }}
            """)
        else:
            self.setStyleSheet(f"""
                AetherNavItem {{
                    background-color: transparent;
                    border-left: 3px solid transparent;
                    border-radius: 0;
                }}
                AetherNavItem QLabel {{
                    color: {AETHER_TEXT_SECONDARY.name()};
                }}
                AetherNavItem:hover {{
                    background-color: {AETHER_BORDER.name()};
                }}
                AetherNavItem:hover QLabel {{
                    color: {AETHER_TEXT_PRIMARY.name()};
                }}
            """)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._item_id)
        super().mousePressEvent(event)


class AetherSidebar(QWidget):
    """Sidebar de navegação principal."""

    navigation_changed = Signal(str)  # item_id

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedWidth(220)
        self._nav_items: dict[str, AetherNavItem] = {}
        self._current = ""
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header com logo
        header = QFrame()
        header.setFixedHeight(72)
        header.setStyleSheet(f"background-color: {AETHER_NAVY.name()}; border-bottom: 1px solid {AETHER_BORDER.name()};")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 12, 16, 12)

        logo = QLabel("AETHER")
        logo.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        logo.setStyleSheet(f"color: {AETHER_ELECTRIC_BLUE.name()};")
        header_layout.addWidget(logo)
        header_layout.addStretch()

        layout.addWidget(header)

        # Navigation items
        nav_items = [
            ("dashboard", "Dashboard", "🏠"),
            ("catalog", "Catálogo", "📦"),
            ("sessions", "Sessões", "💻"),
            ("processes", "Processos", "⚙️"),
            ("settings", "Configurações", "⚙️"),
            ("logs", "Logs", "📋"),
        ]

        nav_container = QWidget()
        nav_layout = QVBoxLayout(nav_container)
        nav_layout.setContentsMargins(8, 12, 8, 12)
        nav_layout.setSpacing(4)

        for item_id, label, icon in nav_items:
            item = AetherNavItem(item_id, label, icon)
            item.clicked.connect(self._on_nav_clicked)
            nav_layout.addWidget(item)
            self._nav_items[item_id] = item

        nav_layout.addStretch()
        layout.addWidget(nav_container)

        # Footer com status de conexão
        footer = QFrame()
        footer.setFixedHeight(60)
        footer.setStyleSheet(f"background-color: {AETHER_NAVY.name()}; border-top: 1px solid {AETHER_BORDER.name()};")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(12, 8, 12, 8)

        self._conn_status = AetherStatusIndicator(10)
        self._conn_status.status = "offline"
        footer_layout.addWidget(self._conn_status)

        self._conn_label = QLabel("Desconectado")
        self._conn_label.setProperty("AetherSecondary", "true")
        self._conn_label.setFont(QFont("Segoe UI", 8))
        footer_layout.addWidget(self._conn_label)
        footer_layout.addStretch()

        layout.addWidget(footer)

    def _on_nav_clicked(self, item_id: str) -> None:
        self.set_current(item_id)
        self.navigation_changed.emit(item_id)

    def set_current(self, item_id: str) -> None:
        if item_id in self._nav_items:
            if self._current:
                self._nav_items[self._current].selected = False
            self._nav_items[item_id].selected = True
            self._current = item_id

    def set_connection_status(self, status: str) -> None:
        """Atualiza status de conexão no footer."""
        status_map = {
            "connected": ("online", "Conectado"),
            "connecting": ("connecting", "Conectando..."),
            "disconnected": ("offline", "Desconectado"),
            "error": ("degraded", "Erro"),
        }
        indicator_status, label = status_map.get(status, ("offline", "Desconhecido"))
        self._conn_status.status = indicator_status
        self._conn_label.setText(label)


# =============================================================================
# SYSTEM TRAY
# =============================================================================

def create_tray_icon() -> QIcon:
    """Cria ícone para system tray."""
    # Criar pixmap programaticamente
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Fundo circular
    painter.setBrush(QBrush(AETHER_NAVY))
    painter.setPen(QPen(AETHER_ELECTRIC_BLUE, 2))
    painter.drawEllipse(2, 2, 28, 28)

    # Símbolo Aether
    painter.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
    painter.setPen(QPen(AETHER_ELECTRIC_BLUE))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "A")

    painter.end()
    return QIcon(pixmap)