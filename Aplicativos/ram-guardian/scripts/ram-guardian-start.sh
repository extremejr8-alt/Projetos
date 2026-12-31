#!/data/data/com.termux/files/usr/bin/sh
cd "$(dirname "$0")/.." || exit 1
exec env PYTHONPATH=src python -m ram_guardian.main monitor
