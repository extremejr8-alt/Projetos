"""
Estilos e tema visual do Aether Host Desktop UI.
Identidade visual: escura, preto/azul-marinho, azul elétrico e roxo, brilhos discretos.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette, QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QWidget

# =============================================================================
# PALETA DE CORES - Aether Identity
# =============================================================================

# Cores base
AETHER_BLACK = QColor("#0A0A0F")           # Fundo principal - quase preto
AETHER_NAVY = QColor("#0D1117")            # Azul-marinho profundo
AETHER_DARK_BG = QColor("#161B22")         # Fundo de painéis/cards
AETHER_CARD_BG = QColor("#1C2128")         # Fundo de cards elevados
AETHER_BORDER = QColor("#30363D")          # Bordas sutis
AETHER_BORDER_LIGHT = QColor("#484F58")    # Bordas hover/focus

# Cores de destaque (brand)
AETHER_ELECTRIC_BLUE = QColor("#00D4FF")   # Azul elétrico - primary accent
AETHER_PURPLE = QColor("#A855F7")          # Roxo - secondary accent
AETHER_CYAN = QColor("#22D3EE")            # Ciano - tertiary
AETHER_GREEN = QColor("#10B981")           # Verde - success/online
AETHER_AMBER = QColor("#F59E0B")           # Âmbar - warning
AETHER_RED = QColor("#EF4444")             # Vermelho - error/offline
AETHER_PINK = QColor("#F472B6")            # Rosa - highlight

# Texto
AETHER_TEXT_PRIMARY = QColor("#E6EDF3")    # Texto principal
AETHER_TEXT_SECONDARY = QColor("#8B949E")  # Texto secundário
AETHER_TEXT_MUTED = QColor("#6E7681")      # Texto desabilitado/muted
AETHER_TEXT_ON_ACCENT = QColor("#0A0A0F")  # Texto sobre accent

# Estados
AETHER_ONLINE = AETHER_GREEN
AETHER_OFFLINE = AETHER_RED
AETHER_WARNING = AETHER_AMBER
AETHER_DEGRADED = AETHER_PURPLE

# Gradientes (para uso em QSS)
GRADIENT_PRIMARY = "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00D4FF, stop:1 #A855F7)"
GRADIENT_CARD = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1C2128, stop:1 #161B22)"
GRADIENT_HOVER = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #21262D, stop:1 #1C2128)"


# =============================================================================
# FONTS
# =============================================================================

def setup_fonts(app: QApplication) -> None:
    """Configura fontes do aplicativo."""
    # Fonte padrão do sistema Windows (Segoe UI) ou fallback
    font = QFont("Segoe UI", 9)
    font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    app.setFont(font)

    # Fonte mono para logs/código
    mono_font = QFont("Cascadia Code", 9)
    if not QFontDatabase().hasFamily("Cascadia Code"):
        mono_font = QFont("Consolas", 9)
    if not QFontDatabase().hasFamily("Consolas"):
        mono_font = QFont("Monospace", 9)
    mono_font.setStyleHint(QFont.StyleHint.Monospace)


# =============================================================================
# PALETA QPALETTE (para widgets nativos)
# =============================================================================

def create_aether_palette() -> QPalette:
    """Cria QPalette com cores do tema Aether."""
    palette = QPalette()

    # Cores principais
    palette.setColor(QPalette.ColorRole.Window, AETHER_DARK_BG)
    palette.setColor(QPalette.ColorRole.WindowText, AETHER_TEXT_PRIMARY)
    palette.setColor(QPalette.ColorRole.Base, AETHER_BLACK)
    palette.setColor(QPalette.ColorRole.AlternateBase, AETHER_NAVY)
    palette.setColor(QPalette.ColorRole.ToolTipBase, AETHER_CARD_BG)
    palette.setColor(QPalette.ColorRole.ToolTipText, AETHER_TEXT_PRIMARY)
    palette.setColor(QPalette.ColorRole.Text, AETHER_TEXT_PRIMARY)
    palette.setColor(QPalette.ColorRole.Button, AETHER_CARD_BG)
    palette.setColor(QPalette.ColorRole.ButtonText, AETHER_TEXT_PRIMARY)
    palette.setColor(QPalette.ColorRole.BrightText, AETHER_ELECTRIC_BLUE)
    palette.setColor(QPalette.ColorRole.Link, AETHER_ELECTRIC_BLUE)
    palette.setColor(QPalette.ColorRole.Highlight, AETHER_ELECTRIC_BLUE)
    palette.setColor(QPalette.ColorRole.HighlightedText, AETHER_TEXT_ON_ACCENT)

    # Disabled
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, AETHER_TEXT_MUTED)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, AETHER_TEXT_MUTED)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, AETHER_TEXT_MUTED)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight, AETHER_BORDER)

    return palette


# =============================================================================
# STYLESHEETS QSS
# =============================================================================

GLOBAL_QSS = f"""
/* ============================================================================
   AETHER HOST DESKTOP UI - GLOBAL STYLESHEET
   ============================================================================ */

/* ---- Base ---- */
QWidget {{
    background-color: {AETHER_DARK_BG.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
    font-family: "Segoe UI", "Cascadia Code", "Consolas", sans-serif;
    font-size: 9pt;
}}

/* ---- Main Window ---- */
QMainWindow {{
    background-color: {AETHER_BLACK.name()};
    border: none;
}}

QMainWindow::separator {{
    background-color: {AETHER_BORDER.name()};
    width: 1px;
    height: 1px;
}}

/* ---- Cards / Panels ---- */
AetherCard, QFrame[AetherCard="true"] {{
    background-color: {AETHER_CARD_BG.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 8px;
}}

AetherCard:hover {{
    border-color: {AETHER_BORDER_LIGHT.name()};
}}

/* ---- Group Box ---- */
QGroupBox {{
    background-color: transparent;
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 8px;
    margin-top: 12px;
    padding-top: 12px;
    font-weight: 600;
    color: {AETHER_TEXT_PRIMARY.name()};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 8px;
    left: 12px;
    color: {AETHER_ELECTRIC_BLUE.name()};
    background-color: {AETHER_DARK_BG.name()};
}}

/* ---- Buttons ---- */
QPushButton {{
    background-color: {AETHER_CARD_BG.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
    min-height: 20px;
}}

QPushButton:hover {{
    background-color: {AETHER_BORDER.name()};
    border-color: {AETHER_BORDER_LIGHT.name()};
}}

QPushButton:pressed {{
    background-color: {AETHER_BORDER_LIGHT.name()};
}}

QPushButton:disabled {{
    background-color: {AETHER_NAVY.name()};
    color: {AETHER_TEXT_MUTED.name()};
    border-color: {AETHER_BORDER.name()};
}}

/* Primary Button */
QPushButton[AetherPrimary="true"] {{
    background-color: {AETHER_ELECTRIC_BLUE.name()};
    color: {AETHER_TEXT_ON_ACCENT.name()};
    border: none;
}}

QPushButton[AetherPrimary="true"]:hover {{
    background-color: #00B8E6;
}}

QPushButton[AetherPrimary="true"]:pressed {{
    background-color: #009CC7;
}}

/* Danger Button */
QPushButton[AetherDanger="true"] {{
    background-color: {AETHER_RED.name()};
    color: white;
    border: none;
}}

QPushButton[AetherDanger="true"]:hover {{
    background-color: #DC2626;
}}

/* Ghost Button */
QPushButton[AetherGhost="true"] {{
    background-color: transparent;
    border: 1px solid transparent;
}}

QPushButton[AetherGhost="true"]:hover {{
    background-color: {AETHER_BORDER.name()};
    border-color: {AETHER_BORDER.name()};
}}

/* ---- Line Edit / Inputs ---- */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {AETHER_BLACK.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 6px;
    padding: 8px 12px;
    selection-background-color: {AETHER_ELECTRIC_BLUE.name()};
    selection-color: {AETHER_TEXT_ON_ACCENT.name()};
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border-color: {AETHER_ELECTRIC_BLUE.name()};
    background-color: {AETHER_DARK_BG.name()};
}}

QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
    background-color: {AETHER_NAVY.name()};
    color: {AETHER_TEXT_MUTED.name()};
    border-color: {AETHER_BORDER.name()};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
    background-color: transparent;
}}

QComboBox::down-arrow {{
    image: none;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid {AETHER_TEXT_SECONDARY.name()};
    margin-right: 8px;
}}

QComboBox QAbstractItemView {{
    background-color: {AETHER_CARD_BG.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 6px;
    selection-background-color: {AETHER_ELECTRIC_BLUE.name()};
    selection-color: {AETHER_TEXT_ON_ACCENT.name()};
    padding: 4px;
}}

QSpinBox::up-button, QSpinBox::down-button {{
    background-color: {AETHER_CARD_BG.name()};
    border: none;
    width: 20px;
    border-radius: 3px;
}}

QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
    background-color: {AETHER_BORDER.name()};
}}

/* ---- Labels ---- */
QLabel {{
    color: {AETHER_TEXT_PRIMARY.name()};
}}

QLabel[AetherSecondary="true"] {{
    color: {AETHER_TEXT_SECONDARY.name()};
}}

QLabel[AetherMuted="true"] {{
    color: {AETHER_TEXT_MUTED.name()};
}}

QLabel[AetherAccent="true"] {{
    color: {AETHER_ELECTRIC_BLUE.name()};
}}

QLabel[AetherTitle="true"] {{
    font-size: 14pt;
    font-weight: 600;
    color: {AETHER_TEXT_PRIMARY.name()};
}}

QLabel[AetherSubtitle="true"] {{
    font-size: 10pt;
    font-weight: 500;
    color: {AETHER_TEXT_SECONDARY.name()};
}}

/* ---- Status Indicators ---- */
QLabel[AetherStatus="online"] {{
    color: {AETHER_GREEN.name()};
    font-weight: 500;
}}

QLabel[AetherStatus="offline"] {{
    color: {AETHER_RED.name()};
    font-weight: 500;
}}

QLabel[AetherStatus="warning"] {{
    color: {AETHER_AMBER.name()};
    font-weight: 500;
}}

QLabel[AetherStatus="degraded"] {{
    color: {AETHER_PURPLE.name()};
    font-weight: 500;
}}

/* ---- Progress Bar ---- */
QProgressBar {{
    background-color: {AETHER_BLACK.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 6px;
    text-align: center;
    color: {AETHER_TEXT_PRIMARY.name()};
    height: 16px;
}}

QProgressBar::chunk {{
    background-color: {AETHER_ELECTRIC_BLUE.name()};
    border-radius: 5px;
}}

/* ---- Scroll Bars ---- */
QScrollBar:vertical {{
    background-color: {AETHER_BLACK.name()};
    width: 10px;
    border: none;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background-color: {AETHER_BORDER.name()};
    border-radius: 5px;
    min-height: 30px;
    margin: 2px;
}}

QScrollBar::handle:vertical:hover {{
    background-color: {AETHER_BORDER_LIGHT.name()};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
    background: none;
}}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}

QScrollBar:horizontal {{
    background-color: {AETHER_BLACK.name()};
    height: 10px;
    border: none;
    margin: 0;
}}

QScrollBar::handle:horizontal {{
    background-color: {AETHER_BORDER.name()};
    border-radius: 5px;
    min-width: 30px;
    margin: 2px;
}}

QScrollBar::handle:horizontal:hover {{
    background-color: {AETHER_BORDER_LIGHT.name()};
}}

/* ---- Tables / Lists ---- */
QTableWidget, QTableView, QListWidget, QListView, QTreeWidget, QTreeView {{
    background-color: {AETHER_DARK_BG.name()};
    alternate-background-color: {AETHER_CARD_BG.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 6px;
    gridline-color: {AETHER_BORDER.name()};
    selection-background-color: {AETHER_ELECTRIC_BLUE.name()};
    selection-color: {AETHER_TEXT_ON_ACCENT.name()};
    outline: none;
}}

QTableWidget::item, QListWidget::item, QTreeWidget::item {{
    padding: 8px 12px;
    border: none;
}}

QTableWidget::item:selected, QListWidget::item:selected, QTreeWidget::item:selected {{
    background-color: {AETHER_ELECTRIC_BLUE.name()};
    color: {AETHER_TEXT_ON_ACCENT.name()};
}}

QHeaderView::section {{
    background-color: {AETHER_NAVY.name()};
    color: {AETHER_TEXT_SECONDARY.name()};
    padding: 8px 12px;
    border: none;
    border-right: 1px solid {AETHER_BORDER.name()};
    border-bottom: 1px solid {AETHER_BORDER.name()};
    font-weight: 600;
    font-size: 8pt;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}}

QHeaderView::section:last {{
    border-right: none;
}}

/* ---- Tabs ---- */
QTabWidget::pane {{
    background-color: {AETHER_DARK_BG.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 0 0 8px 8px;
    top: -1px;
}}

QTabBar::tab {{
    background-color: {AETHER_NAVY.name()};
    color: {AETHER_TEXT_SECONDARY.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-bottom: none;
    border-radius: 8px 8px 0 0;
    padding: 10px 20px;
    margin-right: 4px;
    font-weight: 500;
}}

QTabBar::tab:selected {{
    background-color: {AETHER_DARK_BG.name()};
    color: {AETHER_ELECTRIC_BLUE.name()};
    border-color: {AETHER_BORDER.name()};
    border-bottom: 2px solid {AETHER_ELECTRIC_BLUE.name()};
}}

QTabBar::tab:hover:!selected {{
    background-color: {AETHER_DARK_BG.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
}}

/* ---- Tool Tips ---- */
QToolTip {{
    background-color: {AETHER_CARD_BG.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 6px;
    padding: 8px 12px;
    font-size: 8pt;
}}

/* ---- Splitter ---- */
QSplitter::handle {{
    background-color: {AETHER_BORDER.name()};
    width: 2px;
    height: 2px;
}}

QSplitter::handle:hover {{
    background-color: {AETHER_ELECTRIC_BLUE.name()};
}}

/* ---- CheckBox / RadioButton ---- */
QCheckBox, QRadioButton {{
    color: {AETHER_TEXT_PRIMARY.name()};
    spacing: 8px;
}}

QCheckBox::indicator, QRadioButton::indicator {{
    width: 18px;
    height: 18px;
    border: 2px solid {AETHER_BORDER.name()};
    border-radius: 4px;
    background-color: {AETHER_BLACK.name()};
}}

QCheckBox::indicator:checked {{
    background-color: {AETHER_ELECTRIC_BLUE.name()};
    border-color: {AETHER_ELECTRIC_BLUE.name()};
    image: none;
}}

QRadioButton::indicator {{
    border-radius: 9px;
}}

QRadioButton::indicator:checked {{
    background-color: {AETHER_ELECTRIC_BLUE.name()};
    border-color: {AETHER_ELECTRIC_BLUE.name()};
}}

/* ---- Slider ---- */
QSlider::groove:horizontal {{
    background-color: {AETHER_BORDER.name()};
    height: 6px;
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background-color: {AETHER_ELECTRIC_BLUE.name()};
    width: 18px;
    height: 18px;
    border-radius: 9px;
    margin: -6px 0;
}}

QSlider::handle:horizontal:hover {{
    background-color: #00B8E6;
}}

/* ---- Dock Widget ---- */
QDockWidget {{
    background-color: {AETHER_DARK_BG.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
    border: 1px solid {AETHER_BORDER.name()};
    titlebar-close-icon: url(:/close.svg);
    titlebar-normal-icon: url(:/undock.svg);
}}

QDockWidget::title {{
    background-color: {AETHER_NAVY.name()};
    padding: 8px 12px;
    border-bottom: 1px solid {AETHER_BORDER.name()};
    font-weight: 600;
}}

/* ---- Menu Bar / Menu ---- */
QMenuBar {{
    background-color: {AETHER_NAVY.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
    border-bottom: 1px solid {AETHER_BORDER.name()};
    padding: 4px 8px;
}}

QMenuBar::item {{
    background-color: transparent;
    padding: 6px 12px;
    border-radius: 4px;
}}

QMenuBar::item:selected {{
    background-color: {AETHER_DARK_BG.name()};
}}

QMenu {{
    background-color: {AETHER_CARD_BG.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 8px;
    padding: 4px;
}}

QMenu::item {{
    padding: 8px 24px;
    border-radius: 4px;
}}

QMenu::item:selected {{
    background-color: {AETHER_ELECTRIC_BLUE.name()};
    color: {AETHER_TEXT_ON_ACCENT.name()};
}}

QMenu::separator {{
    height: 1px;
    background-color: {AETHER_BORDER.name()};
    margin: 4px 8px;
}}

/* ---- Status Bar ---- */
QStatusBar {{
    background-color: {AETHER_NAVY.name()};
    color: {AETHER_TEXT_SECONDARY.name()};
    border-top: 1px solid {AETHER_BORDER.name()};
    padding: 2px 8px;
}}

/* ---- Tool Bar ---- */
QToolBar {{
    background-color: {AETHER_NAVY.name()};
    border: none;
    border-bottom: 1px solid {AETHER_BORDER.name()};
    spacing: 4px;
    padding: 4px 8px;
}}

QToolBar::separator {{
    background-color: {AETHER_BORDER.name()};
    width: 1px;
    margin: 4px 8px;
}}

/* ---- Custom Widgets ---- */

/* AetherStatusIndicator - LED de status */
AetherStatusIndicator {{
    background-color: transparent;
    border: none;
}}

AetherStatusIndicator[status="online"] {{
    /* handled by paintEvent */
}}

AetherStatusIndicator[status="offline"] {{
}}

AetherStatusIndicator[status="warning"] {{
}}

AetherStatusIndicator[status="degraded"] {{
}}

/* AetherMetricCard - Card de métrica */
AetherMetricCard {{
    background-color: {AETHER_CARD_BG.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 8px;
}}

AetherMetricCard:hover {{
    border-color: {AETHER_BORDER_LIGHT.name()};
}}

/* AetherSessionRow - Linha de sessão na lista */
AetherSessionRow {{
    background-color: transparent;
    border: none;
}}

AetherSessionRow:hover {{
    background-color: {AETHER_BORDER.name()};
    border-radius: 4px;
}}

/* AetherLogView - Visualizador de logs */
AetherLogView, QPlainTextEdit[AetherLog="true"] {{
    background-color: {AETHER_BLACK.name()};
    color: {AETHER_TEXT_PRIMARY.name()};
    border: 1px solid {AETHER_BORDER.name()};
    border-radius: 6px;
    font-family: "Cascadia Code", "Consolas", "Monospace";
    font-size: 8.5pt;
    line-height: 1.5;
}}

/* Log levels colors */
AetherLogView .log-debug {{ color: {AETHER_TEXT_MUTED.name()}; }}
AetherLogView .log-info {{ color: {AETHER_ELECTRIC_BLUE.name()}; }}
AetherLogView .log-warning {{ color: {AETHER_AMBER.name()}; }}
AetherLogView .log-error {{ color: {AETHER_RED.name()}; }}
AetherLogView .log-critical {{ color: {AETHER_PINK.name()}; font-weight: bold; }}
"""


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def apply_aether_theme(app: QApplication) -> None:
    """Aplica tema completo ao aplicativo."""
    setup_fonts(app)
    app.setPalette(create_aether_palette())
    app.setStyleSheet(GLOBAL_QSS)


def get_color(name: str) -> QColor:
    """Obtém cor pelo nome."""
    colors = {
        "black": AETHER_BLACK,
        "navy": AETHER_NAVY,
        "dark_bg": AETHER_DARK_BG,
        "card_bg": AETHER_CARD_BG,
        "border": AETHER_BORDER,
        "border_light": AETHER_BORDER_LIGHT,
        "electric_blue": AETHER_ELECTRIC_BLUE,
        "purple": AETHER_PURPLE,
        "cyan": AETHER_CYAN,
        "green": AETHER_GREEN,
        "amber": AETHER_AMBER,
        "red": AETHER_RED,
        "pink": AETHER_PINK,
        "text_primary": AETHER_TEXT_PRIMARY,
        "text_secondary": AETHER_TEXT_SECONDARY,
        "text_muted": AETHER_TEXT_MUTED,
        "text_on_accent": AETHER_TEXT_ON_ACCENT,
        "online": AETHER_ONLINE,
        "offline": AETHER_OFFLINE,
        "warning": AETHER_WARNING,
        "degraded": AETHER_DEGRADED,
    }
    return colors.get(name, AETHER_TEXT_PRIMARY)