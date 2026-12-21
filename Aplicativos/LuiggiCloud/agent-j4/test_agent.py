import hashlib
import hmac
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

import luiggi_cloud_agent as agent


class AgentAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.key = bytes(range(32))
        self.now = int(time.time())
        self.auth = agent.RequestAuthenticator(self.key)

    def headers(self, path="/api/v1/health", *, nonce="0123456789abcdef", timestamp=None, secret=None):
        stamp = str(self.now if timestamp is None else timestamp)
        key = self.key if secret is None else secret
        return {
            "X-Luiggi-Timestamp": stamp,
            "X-Luiggi-Nonce": nonce,
            "X-Luiggi-Signature": agent.signature_for_request(key, stamp, nonce, "GET", path),
        }

    def test_valid_signature_is_accepted_once(self):
        headers = self.headers()
        self.assertTrue(self.auth.verify(headers, "GET", "/api/v1/health")[0])
        self.assertFalse(self.auth.verify(headers, "GET", "/api/v1/health")[0])

    def test_bad_key_and_expired_timestamp_are_rejected(self):
        self.assertFalse(self.auth.verify(self.headers(secret=b"x" * 32), "GET", "/api/v1/health")[0])
        self.assertFalse(self.auth.verify(self.headers(nonce="abcdef0123456789", timestamp=self.now - 500), "GET", "/api/v1/health")[0])

    def test_response_signature_binds_nonce_and_body(self):
        body = b'{"source":"android-host"}'
        sig = agent.signature_for_response(self.key, str(self.now), "0123456789abcdef", body)
        expected = hmac.new(self.key, f"{self.now}\n0123456789abcdef\n{hashlib.sha256(body).hexdigest()}".encode(), hashlib.sha256).hexdigest()
        self.assertEqual(expected, sig)
        self.assertNotEqual(sig, agent.signature_for_response(self.key, str(self.now), "fedcba9876543210", body))


class AgentEndpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.key = b"k" * 32
        collector = agent.DeviceCollector(Path(self.temp.name))
        collector.identity = lambda: {"id": "test-device-id", "name": "Test Android", "model": "Test", "agentVersion": agent.AGENT_VERSION}
        collector.metrics = lambda: {"memoryTotalBytes": 1000, "cpuUsagePercent": None}
        collector.system = lambda: {"uptimeSeconds": 42, "localIpAddress": None}
        collector.services = lambda: [{"key": "termux-agent", "status": "ONLINE"}]
        self.server = agent.AgentHTTPServer(("127.0.0.1", 0), self.key, collector)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def get(self, path, nonce):
        timestamp = str(int(time.time()))
        signature = agent.signature_for_request(self.key, timestamp, nonce, "GET", path)
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            headers={"X-Luiggi-Timestamp": timestamp, "X-Luiggi-Nonce": nonce, "X-Luiggi-Signature": signature},
        )
        return urllib.request.urlopen(request, timeout=2)

    def test_metrics_identify_device_and_keep_unavailable_cpu_null(self):
        with self.get("/api/v1/metrics", "a" * 32) as response:
            body = response.read()
            payload = json.loads(body)
            self.assertEqual("android-host", payload["source"])
            self.assertEqual("test-device-id", payload["device"]["id"])
            self.assertIsNone(payload["metrics"]["cpuUsagePercent"])
            self.assertEqual(body, body)  # body is the exact byte sequence covered by the response HMAC
            expected = agent.signature_for_response(self.key, response.headers["X-Luiggi-Timestamp"], response.headers["X-Luiggi-Nonce"], body)
            self.assertEqual(expected, response.headers["X-Luiggi-Signature"])

    def test_api_requires_authentication_and_has_no_control_route(self):
        with self.assertRaises(Exception):
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/v1/health", timeout=2)
        with self.assertRaises(Exception):
            self.get("/api/v1/control", "b" * 32)


class GeneratedKeyTests(unittest.TestCase):
    def test_service_catalog_identifies_agent_and_discovery_metadata(self):
        with tempfile.TemporaryDirectory() as root:
            items = agent.DeviceCollector(Path(root)).services()
        service = next(item for item in items if item["key"] == "termux-agent")
        self.assertEqual("self", service["discoverySource"])
        self.assertEqual("ONLINE", service["status"])
        self.assertIn("id", service)
        self.assertIn("checkedAt", service)

    def test_service_catalog_scan_is_cached(self):
        with tempfile.TemporaryDirectory() as root:
            collector = agent.DeviceCollector(Path(root))
            calls = []
            collector._discover_services = lambda: calls.append(1) or [{"key": "sample"}]
            self.assertEqual("sample", collector.services()[0]["key"])
            self.assertEqual("sample", collector.services()[0]["key"])
            self.assertEqual(1, len(calls))

    def test_key_is_generated_once_and_private(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "agent.key"
            first = agent.load_or_create_key(path)
            second = agent.load_or_create_key(path)
            self.assertEqual(32, len(first))
            self.assertEqual(first, second)
            if os.name == "posix":
                self.assertEqual(0o600, path.stat().st_mode & 0o777)


if __name__ == "__main__":
    unittest.main()
