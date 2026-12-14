#!/usr/bin/env python3
"""
Aether Host Desktop UI - Entry Point
Executable entry point for PyInstaller build.
"""

import sys
import os

print("DEBUG: Starting main.py", flush=True)

# Add the host directory to path for imports
if getattr(sys, 'frozen', False):
    base_path = sys._MEIPASS
else:
    base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

sys.path.insert(0, base_path)

print("DEBUG: Importing main_window...", flush=True)
from aether_host.desktop_ui.main_window import main
print("DEBUG: Calling main()...", flush=True)

if __name__ == "__main__":
    exit_code = main()
    print(f"[DEBUG] main() returned {exit_code}", flush=True)
    sys.exit(exit_code)