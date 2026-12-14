# -*- mode: python ; coding: utf-8 -*-

import os
import sys
from pathlib import Path

# Base paths
HOST_DIR = Path(r"C:\Users\Luiggi\Desktop\ㅤㅤ\Aplicativos\Aether\host")
DESKTOP_UI_DIR = HOST_DIR / "aether_host" / "desktop_ui"
SPEC_DIR = HOST_DIR

# PyInstaller configuration
block_cipher = None

# Data files to include
datas = [
    # allowlist.json for catalog
    (str(HOST_DIR / "allowlist.json"), "."),
    # Any additional data files
]

# Hidden imports for PyInstaller
hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtSvg",
    "aether_host",
    "aether_host.config",
    "aether_host.catalog",
    "aether_host.models",
    "aether_host.readiness",
    "aether_host.metrics",
    "aether_host.process_manager",
    "aether_host.conpty_manager",
    "aether_host.ipc_server",
    "aether_host.main",
    "aether_host.desktop_ui",
    "aether_host.desktop_ui.styles",
    "aether_host.desktop_ui.widgets",
    "aether_host.desktop_ui.ipc_client",
    "aether_host.desktop_ui.main_window",
    "win32api",
    "win32con",
    "win32file",
    "win32security",
    "win32event",
    "win32pipe",
    "pywintypes",
    "ctypes",
    "json",
    "struct",
    "threading",
    "uuid",
    "base64",
    "dataclasses",
    "enum",
    "pathlib",
    "queue",
    "collections",
    "functools",
    "contextlib",
    "typing",
]

# Analysis
a = Analysis(
    [str(DESKTOP_UI_DIR / "main.py")],
    pathex=[str(HOST_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "numpy",
        "pandas",
        "scipy",
        "PIL",
        "cv2",
        "pytest",
        "unittest",
        "doctest",
        "pdb",
        "pydoc",
        "xmlrpc",
        "ftplib",
        "poplib",
        "imaplib",
        "nntplib",
        "smtplib",
        "telnetlib",
        "sqlite3",
        "csv",
        "configparser",
        "tabnanny",
        "pyclbr",
        "compileall",
        "py_compile",
        "symtable",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Filter out test files and other unnecessary files
a.datas = [x for x in a.datas if 'test' not in x[0].lower() and '__pycache__' not in x[0]]
a.binaries = [x for x in a.binaries if 'test' not in x[0].lower()]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# One-file executable (replaces COLLECT to avoid directory cleanup issues)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="AetherHost",
    debug=True,  # Enable debug for troubleshooting
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # Enable console for debug output
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(DESKTOP_UI_DIR / "assets" / "icon.ico") if (DESKTOP_UI_DIR / "assets" / "icon.ico").exists() else None,
)