from __future__ import annotations

import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(label: str, fn) -> bool:
    try:
        detail = fn()
        print(f"PASS {label}: {detail}")
        return True
    except Exception as exc:
        print(f"FAIL {label}: {exc}")
        return False


def main() -> int:
    os.chdir(ROOT)
    python = sys.executable
    results = []
    results.append(check("Python", lambda: sys.version.split()[0]))

    def dependencies():
        import fastapi, httpx, pydantic, yaml, pytest, uvicorn
        return f"FastAPI {fastapi.__version__}, Uvicorn {uvicorn.__version__}, Pydantic {pydantic.__version__}, PyYAML {yaml.__version__}, pytest {pytest.__version__}, HTTPX {httpx.__version__}"
    results.append(check("dependencies", dependencies))

    from flowengine.config import Settings
    from flowengine.core import Application
    from flowengine.storage import DatabaseManager

    def config_check():
        settings = Settings.load()
        for path in (settings.database_path.parent, settings.log_path.parent):
            path.mkdir(parents=True, exist_ok=True)
            if not os.access(path, os.W_OK):
                raise PermissionError(path)
        return "settings valid; DB/log parent directories writable"
    results.append(check("configuration/permissions", config_check))

    with tempfile.TemporaryDirectory(prefix="flowengine-diagnostic-") as directory:
        db_path = Path(directory) / "diag.sqlite"
        def sqlite_check():
            with DatabaseManager(db_path) as db:
                mode = db.connection.execute("PRAGMA journal_mode").fetchone()[0]
                db.connection.execute("CREATE TABLE diagnostic (value TEXT)")
                with db.transaction() as conn:
                    conn.execute("INSERT INTO diagnostic VALUES ('ok')")
                return f"SQLite {sqlite3.sqlite_version}; journal={mode}; persisted={db.connection.execute('SELECT value FROM diagnostic').fetchone()[0]}"
        results.append(check("SQLite/WAL/persistence", sqlite_check))

        process = subprocess.Popen([python, "manage.py", "start"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 20
            health_ok = False
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=1) as response:
                        health_ok = response.status == 200
                        break
                except (urllib.error.URLError, TimeoutError, OSError):
                    time.sleep(0.2)
            results.append(check("startup/health", lambda: "HTTP 200" if health_ok else (_ for _ in ()).throw(RuntimeError("service did not become healthy"))))
            if health_ok:
                process.send_signal(signal.SIGTERM)
                try:
                    process.wait(timeout=10)
                    results.append(check("SIGTERM graceful shutdown", lambda: f"exit={process.returncode}" if process.returncode == 0 else (_ for _ in ()).throw(RuntimeError(f"exit={process.returncode}"))))
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait()
                    results.append(False)
                    print("FAIL SIGTERM graceful shutdown: timeout")
            else:
                process.terminate(); process.wait(timeout=5)
        finally:
            if process.poll() is None:
                process.kill(); process.wait()

    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
