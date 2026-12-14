"""
Aether Host Desktop UI — Fase 4
Interface gráfica nativa Windows para gerenciamento do Aether Host Agent.
"""

from __future__ import annotations

from aether_host.desktop_ui.ipc_client import IpcClient, SessionInfo, CatalogItem, HealthInfo
from aether_host.desktop_ui.styles import apply_aether_theme, get_color, AETHER_ELECTRIC_BLUE
from aether_host.desktop_ui.widgets import (
    AetherSidebar, AetherStatusIndicator, AetherMetricCard,
    AetherSessionRow, AetherCatalogCard, AetherLogView,
    create_tray_icon,
)
from aether_host.desktop_ui.main_window import MainWindow

__version__ = "0.1.0-fase4.0"
__all__ = [
    "MainWindow",
    "IpcClient",
    "SessionInfo",
    "CatalogItem",
    "HealthInfo",
    "apply_aether_theme",
    "get_color",
    "AETHER_ELECTRIC_BLUE",
    "AetherSidebar",
    "AetherStatusIndicator",
    "AetherMetricCard",
    "AetherSessionRow",
    "AetherCatalogCard",
    "AetherLogView",
    "create_tray_icon",
]