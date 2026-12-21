#!/usr/bin/env python3
"""Read-only, authenticated metrics API for Luiggi Cloud on Termux."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import http.server
import json
import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

AGENT_VERSION = "1.3.0"
API_PREFIX = "/api/v1"
AUTH_WINDOW_SECONDS = 120
MAX_NONCES = 4096


def read_text(path: str, limit: int = 4096) -> str | None:
    try:
        with open(path, "r", encoding="utf-8") as stream:
            return stream.read(limit).strip()
    except (OSError, UnicodeError):
        return None


def property_value(name: str) -> str | None:
    try:
        result = subprocess.run(
            ["getprop", name], capture_output=True, text=True, timeout=1, check=False
        )
        value = result.stdout.strip()
        return value or None
    except (OSError, subprocess.SubprocessError):
        return None


def persistent_device_id(config_dir: Path) -> str:
    config_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = config_dir / "device-id"
    current = read_text(str(path), 80)
    if current and len(current) < 80:
        return current
    value = str(uuid.uuid4())
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write(value + "\n")
        return value
    except FileExistsError:
        return read_text(str(path), 80) or value


def load_or_create_key(path: Path) -> bytes:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raw = read_text(str(path), 256)
        if raw is None:
            raise RuntimeError("Cannot read the API key file")
        try:
            key = bytes.fromhex(raw)
        except ValueError as error:
            raise RuntimeError("The API key file is malformed") from error
        if len(key) != 32:
            raise RuntimeError("The API key must contain 32 random bytes")
        return key
    key = secrets.token_bytes(32)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write(key.hex() + "\n")
    return key


def signature_for_request(key: bytes, timestamp: str, nonce: str, method: str, path: str) -> str:
    message = f"{timestamp}\n{nonce}\n{method}\n{path}".encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def signature_for_response(key: bytes, timestamp: str, nonce: str, body: bytes) -> str:
    digest = hashlib.sha256(body).hexdigest()
    message = f"{timestamp}\n{nonce}\n{digest}".encode("ascii")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


class RequestAuthenticator:
    def __init__(self, key: bytes, clock=time.time):
        self._key = key
        self._clock = clock
        self._lock = threading.Lock()
        self._used_nonces: dict[str, int] = {}

    def verify(self, headers: Any, method: str, path: str) -> tuple[bool, str, str]:
        timestamp = headers.get("X-Luiggi-Timestamp", "")
        nonce = headers.get("X-Luiggi-Nonce", "")
        supplied = headers.get("X-Luiggi-Signature", "")
        try:
            timestamp_number = int(timestamp)
        except ValueError:
            return False, timestamp, nonce
        now = int(self._clock())
        if abs(now - timestamp_number) > AUTH_WINDOW_SECONDS:
            return False, timestamp, nonce
        if not (16 <= len(nonce) <= 64) or any(c not in "0123456789abcdef" for c in nonce.lower()):
            return False, timestamp, nonce
        expected = signature_for_request(self._key, timestamp, nonce, method, path)
        if len(supplied) != 64 or not hmac.compare_digest(expected, supplied.lower()):
            return False, timestamp, nonce
        with self._lock:
            self._used_nonces = {n: expiry for n, expiry in self._used_nonces.items() if expiry >= now}
            if nonce in self._used_nonces or len(self._used_nonces) >= MAX_NONCES:
                return False, timestamp, nonce
            self._used_nonces[nonce] = now + AUTH_WINDOW_SECONDS
        return True, timestamp, nonce


class CpuSampler:
    def __init__(self):
        self._previous: tuple[int, int] | None = None

    def read(self) -> float | None:
        line = read_text("/proc/stat", 512)
        if not line:
            return None
        try:
            fields = line.split()
            if fields[0] != "cpu" or len(fields) < 5:
                return None
            values = [int(item) for item in fields[1:]]
        except (ValueError, IndexError):
            return None
        total = sum(values)
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        previous = self._previous
        self._previous = (total, idle)
        if previous is None:
            return None
        total_delta = total - previous[0]
        idle_delta = idle - previous[1]
        if total_delta <= 0:
            return None
        return round(max(0.0, min(100.0, (total_delta - idle_delta) * 100.0 / total_delta)), 1)


def read_memory() -> dict[str, int | None]:
    values: dict[str, int] = {}
    text = read_text("/proc/meminfo", 65536)
    if text:
        for line in text.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].rstrip(":") in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
                try:
                    values[parts[0].rstrip(":")] = int(parts[1]) * 1024
                except ValueError:
                    pass
    return {
        "memoryTotalBytes": values.get("MemTotal"),
        "memoryAvailableBytes": values.get("MemAvailable"),
        "swapTotalBytes": values.get("SwapTotal"),
        "swapFreeBytes": values.get("SwapFree"),
    }


def read_storage() -> dict[str, int | None]:
    try:
        usage = shutil.disk_usage(Path.home())
        return {"storageTotalBytes": usage.total, "storageAvailableBytes": usage.free}
    except OSError:
        return {"storageTotalBytes": None, "storageAvailableBytes": None}


def run_termux_api(command: str) -> Any | None:
    try:
        result = subprocess.run([command], capture_output=True, text=True, timeout=3, check=False)
        if result.returncode == 0:
            return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
    return None


def read_battery() -> dict[str, Any]:
    data = run_termux_api("termux-battery-status")
    if not isinstance(data, dict):
        return {"batteryPercent": None, "batteryTemperatureC": None, "batteryVoltageMv": None, "batteryHealth": None, "isCharging": None}
    status = str(data.get("status", "")).lower()
    health = data.get("health")
    try:
        temp = float(data["temperature"]) if data.get("temperature") is not None else None
        # termux-api reports Celsius; reject values outside a physical range.
        if temp is not None and not (-20 <= temp <= 100):
            temp = None
    except (TypeError, ValueError):
        temp = None
    try:
        voltage = int(data["voltage"]) if data.get("voltage") is not None else None
    except (TypeError, ValueError):
        voltage = None
    try:
        percent = int(data["percentage"]) if data.get("percentage") is not None else None
        if percent is not None and not (0 <= percent <= 100):
            percent = None
    except (TypeError, ValueError):
        percent = None
    charging = True if status in ("charging", "full") else False if status == "discharging" else None
    return {"batteryPercent": percent, "batteryTemperatureC": temp, "batteryVoltageMv": voltage, "batteryHealth": health, "isCharging": charging}


def read_cpu_temperature() -> float | None:
    root = Path("/sys/class/thermal")
    try:
        zones = sorted(root.glob("thermal_zone*"))
    except OSError:
        return None
    for zone in zones:
        kind = read_text(str(zone / "type"), 128)
        raw_text = read_text(str(zone / "temp"), 64)
        if not kind or not raw_text or not any(key in kind.lower() for key in ("cpu", "soc", "ap_thermal")):
            continue
        try:
            raw = float(raw_text)
            celsius = raw / 1000.0 if abs(raw) > 1000 else raw
        except ValueError:
            continue
        if -20 <= celsius <= 150:
            return round(celsius, 1)
    return None


def read_system() -> dict[str, Any]:
    try:
        uptime = time.clock_gettime(time.CLOCK_BOOTTIME)
    except (AttributeError, OSError):
        try:
            uptime = float((read_text("/proc/uptime", 128) or "").split()[0])
        except (ValueError, IndexError):
            uptime = None
    local_ip = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.connect(("192.0.2.1", 9))
            local_ip = udp.getsockname()[0]
    except OSError:
        pass
    wifi = run_termux_api("termux-wifi-connectioninfo")
    rssi = None
    if isinstance(wifi, dict):
        try:
            rssi = int(wifi["rssi"])
        except (KeyError, TypeError, ValueError):
            pass
    load = None
    try:
        load = float((read_text("/proc/loadavg", 256) or "").split()[0])
    except (ValueError, IndexError):
        pass
    return {
        "uptimeSeconds": int(uptime) if uptime is not None and uptime >= 0 else None,
        "localIpAddress": local_ip,
        "networkType": "Wi-Fi" if isinstance(wifi, dict) else None,
        "wifiSignalDbm": rssi,
        "internetValidated": None,
        "systemLoad1m": load,
        "cpuTemperatureC": read_cpu_temperature(),
    }


def check_http(host: str, port: int, path: str, timeout: float = 2.5) -> dict[str, Any]:
    address = f"http://{host}:{port}{path}"
    started = time.monotonic()
    request = urllib.request.Request(address, method="GET", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            code = response.status
        status = "ONLINE" if 200 <= code < 300 else "OFFLINE" if code >= 500 else "DEGRADED"
        detail = f"HTTP {code}"
    except urllib.error.HTTPError as error:
        code = error.code
        status = "OFFLINE" if code >= 500 else "DEGRADED"
        detail = f"HTTP {code}"
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        reason = getattr(error, "reason", error)
        status = "OFFLINE" if isinstance(reason, ConnectionRefusedError) else "CONNECTION_ERROR"
        detail = str(reason)[:160]
        code = None
    return {"key": "n8n", "name": "n8n", "address": f"localhost:{port}{path}", "status": status, "checkedAt": int(time.time() * 1000), "responseMillis": int((time.monotonic() - started) * 1000), "detail": detail, "httpCode": code}


def check_tcp(host: str, port: int, timeout: float = 2.5) -> dict[str, Any]:
    started = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            status, detail = "ONLINE", "Porta TCP acessível"
    except ConnectionRefusedError as error:
        status, detail = "OFFLINE", str(error)[:160]
    except (TimeoutError, OSError) as error:
        status, detail = "CONNECTION_ERROR", str(error)[:160]
    return {"key": "ssh", "name": "SSH", "address": f"localhost:{port}", "status": status, "checkedAt": int(time.time() * 1000), "responseMillis": int((time.monotonic() - started) * 1000), "detail": detail}


class DeviceCollector:
    def __init__(self, config_dir: Path, n8n_port: int = 5680, ssh_port: int = 8022):
        self.device_id = persistent_device_id(config_dir)
        self.n8n_port = n8n_port
        self.ssh_port = ssh_port
        self.cpu = CpuSampler()
        self._service_cache: list[dict[str, Any]] = []
        self._service_cache_at = 0.0
        self._service_lock = threading.Lock()
        self.service_discovery_millis: int | None = None

    def identity(self) -> dict[str, Any]:
        model = property_value("ro.product.model")
        manufacturer = property_value("ro.product.manufacturer")
        release = property_value("ro.build.version.release")
        return {
            "id": self.device_id,
            "name": " ".join(part for part in (manufacturer, model) if part) or "Android host",
            "manufacturer": manufacturer,
            "model": model,
            "osRelease": release,
            "agentVersion": AGENT_VERSION,
        }

    def metrics(self) -> dict[str, Any]:
        values = {**read_memory(), **read_storage(), **read_battery()}
        # A delta requires two /proc/stat samples. Take the second sample here
        # so the first request after the agent starts also returns real CPU data.
        cpu = self.cpu.read()
        if cpu is None:
            time.sleep(0.08)
            cpu = self.cpu.read()
        values["cpuUsagePercent"] = cpu
        values["serviceDiscoveryMillis"] = self.service_discovery_millis
        return values

    def system(self) -> dict[str, Any]:
        return read_system()

    def services(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        with self._service_lock:
            if self._service_cache and now - self._service_cache_at < 15:
                return [dict(item) for item in self._service_cache]
            started = time.monotonic()
            self._service_cache = self._discover_services()
            self._service_cache_at = time.monotonic()
            self.service_discovery_millis = int((self._service_cache_at - started) * 1000)
            return [dict(item) for item in self._service_cache]

    def _discover_services(self) -> list[dict[str, Any]]:
        now = int(time.time() * 1000)
        found: dict[str, dict[str, Any]] = {}
        uid = getattr(os, "getuid", lambda: -1)()
        proc = Path("/proc")
        try:
            entries = list(proc.iterdir())
        except OSError:
            entries = []
        for entry in entries:
            if not entry.name.isdigit():
                continue
            try:
                status_text = read_text(str(entry / "status"), 8192) or ""
                uid_line = next(line for line in status_text.splitlines() if line.startswith("Uid:"))
                if int(uid_line.split()[1]) != uid:
                    continue
                raw = (entry / "cmdline").read_bytes()[:1024].split(b"\0")
                command = next((part.decode("utf-8", "replace") for part in raw if part), "")
                name = Path(command).name or (read_text(str(entry / "comm"), 128) or "process")
                if not name or name in ("sh", "bash", "zsh"):
                    continue
                key = "process-" + hashlib.sha1(name.lower().encode()).hexdigest()[:12]
                install_path = command if command.startswith((str(Path.home()), os.environ.get("PREFIX", "/termux"))) else None
                found[key] = {"key": key, "id": key, "name": name, "category": "process", "status": "ONLINE", "discoverySource": "process", "pid": int(entry.name), "installPath": install_path, "port": None, "checkedAt": now, "responseMillis": None, "detail": "Processo do usuário Termux visível ao agente", "cpuUsagePercent": None, "memoryBytes": None}
            except (OSError, StopIteration, ValueError, PermissionError):
                continue

        # Package names are metadata only; package contents/configuration are never read.
        try:
            result = subprocess.run(["dpkg-query", "-W", "-f=${binary:Package}\\t${db:Status-Status}\\n"], capture_output=True, text=True, timeout=2, check=False)
            for line in result.stdout.splitlines():
                package, _, state = line.partition("\t")
                if state != "installed" or not package:
                    continue
                key = "package-" + hashlib.sha1(package.lower().encode()).hexdigest()[:12]
                found.setdefault(key, {"key": key, "id": key, "name": package, "category": "package", "status": "OFFLINE", "discoverySource": "installed-package", "pid": None, "installPath": None, "port": None, "checkedAt": now, "responseMillis": None, "detail": "Pacote instalado; nenhum processo correspondente visível", "cpuUsagePercent": None, "memoryBytes": None})
        except (OSError, subprocess.SubprocessError):
            pass

        found["termux-agent"] = {"key": "termux-agent", "id": "termux-agent", "name": "Luiggi Cloud Agent", "category": "agent", "status": "ONLINE", "discoverySource": "self", "pid": os.getpid(), "installPath": str(Path(__file__).resolve()), "port": None, "checkedAt": now, "responseMillis": 0, "detail": f"Agente v{AGENT_VERSION} respondeu", "cpuUsagePercent": None, "memoryBytes": None}
        return sorted(found.values(), key=lambda item: (item["status"] != "ONLINE", item["name"].lower()))


def envelope(identity: dict[str, Any], collected_at: int, **data: Any) -> dict[str, Any]:
    return {"source": "android-host", "device": identity, "collectedAt": collected_at, **data}


class AgentRequestHandler(http.server.BaseHTTPRequestHandler):
    server_version = "LuiggiCloudAgent/1.2"
    sys_version = ""

    def log_message(self, _format: str, *_args: Any) -> None:
        # Do not write request headers or signatures to Termux logs.
        return

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if self.path != path:
            self._write_json(400, {"error": "invalid_path"})
            return
        ok, timestamp, nonce = self.server.authenticator.verify(self.headers, "GET", path)  # type: ignore[attr-defined]
        if not ok:
            self._write_json(401, {"error": "unauthorized"})
            return
        collector: DeviceCollector = self.server.collector  # type: ignore[attr-defined]
        identity = collector.identity()
        collected_at = int(time.time() * 1000)
        if path == f"{API_PREFIX}/health":
            payload = envelope(identity, collected_at, status="ONLINE", apiVersion="v1")
        elif path == f"{API_PREFIX}/metrics":
            payload = envelope(identity, collected_at, metrics=collector.metrics(), system=collector.system(), services=collector.services())
        elif path == f"{API_PREFIX}/services":
            payload = envelope(identity, collected_at, services=collector.services())
        elif path == f"{API_PREFIX}/system":
            payload = envelope(identity, collected_at, system=collector.system())
        else:
            self._write_signed_json(404, {"error": "not_found"}, timestamp, nonce)
            return
        self._write_signed_json(200, payload, timestamp, nonce)

    def _write_json(self, code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=True, sort_keys=True).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _write_signed_json(self, code: int, payload: dict[str, Any], timestamp: str, nonce: str) -> None:
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=True, sort_keys=True).encode("utf-8")
        key: bytes = self.server.key  # type: ignore[attr-defined]
        response_signature = signature_for_response(key, timestamp, nonce, body)
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Luiggi-Timestamp", timestamp)
        self.send_header("X-Luiggi-Nonce", nonce)
        self.send_header("X-Luiggi-Signature", response_signature)
        self.end_headers()
        self.wfile.write(body)


class AgentHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], key: bytes, collector: DeviceCollector):
        super().__init__(address, AgentRequestHandler)
        self.key = key
        self.authenticator = RequestAuthenticator(key)
        self.collector = collector


def main() -> None:
    parser = argparse.ArgumentParser(description="Luiggi Cloud read-only Termux agent")
    parser.add_argument("--bind", default=os.environ.get("LUIGGI_CLOUD_BIND", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("LUIGGI_CLOUD_PORT", "0")))
    parser.add_argument("--config-dir", type=Path, default=Path(os.environ.get("LUIGGI_CLOUD_CONFIG", Path.home() / ".config/luiggi-cloud")))
    parser.add_argument("--n8n-port", type=int, default=int(os.environ.get("LUIGGI_N8N_PORT", "5680")))
    parser.add_argument("--ssh-port", type=int, default=int(os.environ.get("LUIGGI_SSH_PORT", "8022")))
    args = parser.parse_args()
    key_path = args.config_dir / "agent.key"
    key = load_or_create_key(key_path)
    collector = DeviceCollector(args.config_dir, args.n8n_port, args.ssh_port)
    server = AgentHTTPServer((args.bind, args.port), key, collector)
    zeroconf = None
    service_info = None
    try:
        from zeroconf import ServiceInfo, Zeroconf
        local_ip = collector.system().get("localIpAddress")
        if local_ip:
            zeroconf = Zeroconf()
            service_info = ServiceInfo(
                "_luiggi-cloud._tcp.local.",
                f"Luiggi Cloud {collector.device_id}._luiggi-cloud._tcp.local.",
                addresses=[socket.inet_aton(local_ip)],
                port=server.server_address[1],
                properties={b"id": collector.device_id.encode(), b"name": collector.identity()["name"].encode("utf-8", "replace"), b"agentVersion": AGENT_VERSION.encode()},
                server=f"luiggi-cloud-{collector.device_id}.local.",
            )
            zeroconf.register_service(service_info)
    except (ImportError, OSError, ValueError) as error:
        if zeroconf:
            zeroconf.close()
        zeroconf = None
        print(f"mDNS discovery unavailable ({type(error).__name__}); manual connection remains available", flush=True)
    print(f"Luiggi Cloud Agent v{AGENT_VERSION} listening on {args.bind}:{server.server_address[1]}", flush=True)
    print(f"Pairing key stored in {key_path} (copy it into the client app; do not share it)", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if zeroconf:
            if service_info:
                zeroconf.unregister_service(service_info)
            zeroconf.close()


if __name__ == "__main__":
    main()
