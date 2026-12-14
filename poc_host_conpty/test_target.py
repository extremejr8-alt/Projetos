"""Controlled interactive console target used exclusively by Stage 3 PoC tests."""

from __future__ import annotations

import os
import signal
import sys
import time


def main() -> int:
    # Ensure unbuffered UTF-8 line-oriented/interactive behavior under ConPTY.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    mode = sys.argv[1] if len(sys.argv) > 1 else "interactive"
    if mode == "burst":
        count = int(sys.argv[2]) if len(sys.argv) > 2 else 500
        for i in range(count):
            sys.stdout.write(f"BURST_LINE_{i:04d}_" + ("X" * 40) + "\n")
        sys.stdout.flush()
        return 0

    if mode == "crash":
        sys.stdout.write("CRASHING_NOW\n")
        sys.stdout.flush()
        return 42

    sys.stdout.write(f"READY pid={os.getpid()}\n")
    sys.stdout.flush()
    while True:
        try:
            line = sys.stdin.readline()
        except KeyboardInterrupt:
            sys.stdout.write("SIGINT_CAUGHT\n")
            sys.stdout.flush()
            continue
        if not line:
            break
        text = line.rstrip("\r\n")
        if text == "QUIT":
            sys.stdout.write("BYE\n")
            sys.stdout.flush()
            break
        if text == "SIZE":
            cols, rows = os.get_terminal_size()
            sys.stdout.write(f"TERM_SIZE={cols}x{rows}\n")
            sys.stdout.flush()
            continue
        if text.startswith("BURST "):
            n = int(text.split(" ", 1)[1])
            for i in range(n):
                sys.stdout.write(f"LINE_{i:04d}_" + ("A" * 32) + "\n")
            sys.stdout.flush()
            continue
        if text.startswith("STREAM "):
            parts = text.split(" ")
            n = int(parts[1])
            delay_s = int(parts[2]) / 1000.0 if len(parts) > 2 else 0.005
            for i in range(n):
                sys.stdout.write(f"STREAM_SEQ_{i:04d}\n")
                sys.stdout.flush()
                time.sleep(delay_s)
            sys.stdout.write("STREAM_DONE\n")
            sys.stdout.flush()
            continue
        sys.stdout.write(f"ECHO:{text}\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    raise SystemExit(main())
