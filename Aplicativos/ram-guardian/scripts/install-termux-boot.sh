#!/data/data/com.termux/files/usr/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
mkdir -p "$HOME/.termux/boot"
ln -sf "$root/scripts/ram-guardian-start.sh" "$HOME/.termux/boot/ram-guardian"
printf '%s\n' "Installed opt-in Termux:Boot link"
