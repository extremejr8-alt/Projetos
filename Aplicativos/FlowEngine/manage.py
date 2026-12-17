from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

import uvicorn

from flowengine import __version__
from flowengine.api import create_app
from flowengine.core import Application


def service_status(base_url: str, timeout: float = 2.0) -> tuple[str, str]:
    url = base_url.rstrip("/") + "/health"
    try:
        with urlopen(url, timeout=timeout) as response:
            try:
                body = response.read()
                data = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                return "PARTIAL", "Health endpoint returned invalid JSON"
            if response.status == 200 and isinstance(data, dict) and data.get("status") == "ok" and data.get("state") == "RUNNING":
                try:
                    info_url = base_url.rstrip("/") + "/api/v1/system/info"
                    with urlopen(info_url, timeout=timeout) as info_response:
                        info = json.loads(info_response.read())
                    if info_response.status != 200 or not isinstance(info, dict) or info.get("state") != "RUNNING" or not info.get("name") or not info.get("version"):
                        return "PARTIAL", "Health is healthy but system info is unavailable or inconsistent"
                except (HTTPError, URLError, TimeoutError, OSError, ValueError):
                    return "PARTIAL", "Health responds but system info endpoint failed"
                return "ACTIVE", "Service is healthy"
            return "PARTIAL", f"Health endpoint returned HTTP {response.status}"
    except HTTPError as exc:
        return "PARTIAL", f"Health endpoint returned HTTP {exc.code}"
    except (URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, ConnectionRefusedError):
            return "UNAVAILABLE", "Service is not listening"
        if isinstance(reason, OSError) and getattr(reason, "errno", None) in (111, 61, 10061):
            return "UNAVAILABLE", "Service is not listening"
        return "ERROR", f"Connection error: {reason}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FlowEngine management")
    parser.add_argument("command", choices=("start", "check", "status", "version", "worker"))
    parser.add_argument("--url", help="Service base URL for status (default: configured API address)")
    parser.add_argument("--config", help="Path to settings.yaml")
    parser.add_argument("--base-dir", help="Base directory for configuration")
    args = parser.parse_args(argv)
    if args.command == "version":
        print(__version__)
        return 0
    if args.command == "worker":
        from flowengine.worker import WorkerProcess

        return WorkerProcess(args.config, base_dir=args.base_dir).run()
    if args.command == "status":
        if args.url:
            base_url = args.url
        else:
            from flowengine.config import Settings

            settings = Settings.load()
            host = "127.0.0.1" if settings.api.host in ("0.0.0.0", "::") else settings.api.host
            base_url = f"http://{host}:{settings.api.port}"
        state, detail = service_status(base_url)
        print(f"{state}: {detail}")
        return 0 if state == "ACTIVE" else 1

    app = Application()
    try:
        app.start()
        if args.command == "check":
            if not app.check():
                print("UNAVAILABLE: health check failed", file=sys.stderr)
                return 1
            print("OK")
            return 0

        settings = app.settings
        uvicorn_server = uvicorn.Server(uvicorn.Config(
            create_app(app),
            host=settings.api.host,
            port=settings.api.port,
            lifespan="on",
            log_config=None,
        ))
        original_handlers = {}

        def request_shutdown(signum, _frame):
            logging.getLogger("flowengine").info("Sinal %s recebido; solicitando encerramento", signum)
            uvicorn_server.should_exit = True

        for sig in (signal.SIGTERM, signal.SIGINT):
            original_handlers[sig] = signal.signal(sig, request_shutdown)
        try:
            uvicorn_server.run()
        finally:
            for sig, handler in original_handlers.items():
                signal.signal(sig, handler)
        return 0
    except Exception as exc:
        logging.getLogger("flowengine.cli").exception("Comando %s falhou", args.command)
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    finally:
        app.stop()


if __name__ == "__main__":
    raise SystemExit(main())
