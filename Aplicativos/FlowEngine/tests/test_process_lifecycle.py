from __future__ import annotations

import json
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flowengine.api import create_app
from flowengine.core import Application, LifecycleState
from manage import service_status

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_health(port: int, process: subprocess.Popen, timeout: float = 30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise AssertionError(f"service exited with {process.returncode}")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=0.5) as response:
                return response
        except Exception:
            time.sleep(0.1)
    raise TimeoutError("health endpoint did not become ready")


def test_status_active_partial_unavailable_and_connection_error():
    port = free_port()
    assert service_status(f"http://127.0.0.1:{port}")[0] == "UNAVAILABLE"

    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        response_body = b'{"status":"ok","state":"RUNNING"}'
        status_code = 200
        def do_GET(self):
            if self.path == "/api/v1/system/info":
                body = b'{"name":"FlowEngine","version":"0.1.0","state":"RUNNING"}'
            else:
                body = self.response_body
            self.send_response(self.status_code)
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        assert service_status(f"http://127.0.0.1:{port}")[0] == "ACTIVE"
        Handler.response_body = b"not-json"
        assert service_status(f"http://127.0.0.1:{port}")[0] == "PARTIAL"
        Handler.response_body = b'{"status":"ok","state":"RUNNING"}'
        Handler.status_code = 503
        assert service_status(f"http://127.0.0.1:{port}")[0] == "PARTIAL"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    assert service_status(f"http://127.0.0.1:{port}")[0] == "UNAVAILABLE"
    assert service_status("http://127.0.0.1:1", timeout=0.001)[0] in {"UNAVAILABLE", "ERROR"}


def test_status_health_only_is_partial():
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.endswith("/health"):
                body = b'{"status":"ok","state":"RUNNING"}'
            else:
                body = b'{"state":"RUNNING"}'
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        assert service_status(f"http://127.0.0.1:{server.server_port}")[0] == "PARTIAL"
    finally:
        server.shutdown(); thread.join(); server.server_close()


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_server_graceful_signal_shutdown(sig, tmp_path):
    port = free_port()
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "settings.yaml").write_text(
        f"api:\n  host: 127.0.0.1\n  port: {port}\nstorage:\n  sqlite_path: '{tmp_path / 'db.sqlite'}'\nlogging:\n  file_path: '{tmp_path / 'app.log'}'\n  config_path: '{config_dir / 'logging.yaml'}'\n  level: WARNING\n",
        encoding="utf-8",
    )
    (config_dir / "logging.yaml").write_text("logging:\n  level: WARNING\n", encoding="utf-8")
    env = {**__import__("os").environ, "FLOWENGINE_API_PORT": str(port), "FLOWENGINE_STORAGE_SQLITE_PATH": str(tmp_path / "db.sqlite"), "FLOWENGINE_LOGGING_FILE_PATH": str(tmp_path / "app.log"), "FLOWENGINE_LOGGING_LEVEL": "WARNING"}
    stdout_path = tmp_path / "server_stdout.log"
    stderr_path = tmp_path / "server_stderr.log"
    stdout_f = open(stdout_path, "w")
    stderr_f = open(stderr_path, "w")
    process = subprocess.Popen(
        [sys.executable, "manage.py", "start"], cwd=ROOT,
        env=env,
        stdout=stdout_f, stderr=stderr_f,
    )
    try:
        wait_health(port, process)
        process.send_signal(sig)
        assert process.wait(timeout=10) == 0
    finally:
        # Diagnostic: print server output if exited unexpectedly
        if process.poll() is not None and process.returncode != 0:
            try:
                stdout_f.close()
                stderr_f.close()
                with open(stdout_path) as f: out = f.read()
                with open(stderr_path) as f: err = f.read()
                if out: print("SERVER STDOUT:\n" + out)
                if err: print("SERVER STDERR:\n" + err)
            except:
                pass

        if process.poll() is None:
            process.kill()
            process.wait()
        else:
            try:
                stdout_f.close()
                stderr_f.close()
            except:
                pass


def test_shutdown_is_idempotent_and_closes_database(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text(f"storage:\n  sqlite_path: '{tmp_path / 'db.sqlite'}'\nlogging:\n  file_path: '{tmp_path / 'app.log'}'\n", encoding="utf-8")
    app = Application(config, base_dir=tmp_path)
    app.start()
    db = app.database
    app.stop()
    app.stop()
    assert app.state is LifecycleState.STOPPED
    assert app.database is None and db.connection is None


def test_shutdown_during_request_releases_resources(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text(f"storage:\n  sqlite_path: '{tmp_path / 'db.sqlite'}'\nlogging:\n  file_path: '{tmp_path / 'app.log'}'\n", encoding="utf-8")
    app = Application(config, base_dir=tmp_path)
    entered = threading.Event()
    release = threading.Event()
    api = create_app(app)

    @api.get("/slow")
    def slow():
        entered.set()
        release.wait(timeout=3)
        return {"ok": True}

    with TestClient(api) as client:
        result = {}
        request = threading.Thread(target=lambda: result.setdefault("response", client.get("/slow")))
        request.start()
        assert entered.wait(timeout=2)
        release.set()
        request.join(timeout=3)
        assert result["response"].status_code == 200
    assert app.state is LifecycleState.STOPPED
    assert app.database is None
