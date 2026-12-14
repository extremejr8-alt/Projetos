"""
Testes do ponto de entrada principal — Fase 3.1
Inicialização, health check, encerramento.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class TestMain(unittest.TestCase):
    """Testes de integração do main.py via subprocess."""

    def setUp(self):
        self.host_dir = Path(__file__).parent.parent
        self.python = sys.executable

    def run_host(self, args: list[str], input_data: str | None = None, timeout: float = 10.0) -> subprocess.CompletedProcess:
        """Executa o host via subprocess using module syntax."""
        cmd = [self.python, "-m", "aether_host.main"] + args
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            input=input_data,
            timeout=timeout,
            cwd=str(self.host_dir),
        )

    def test_version_flag(self):
        """Flag --version funciona."""
        result = self.run_host(["--version"])
        self.assertEqual(result.returncode, 0)
        self.assertIn("0.1.0-fase3.6", result.stdout)

    def test_help_flag(self):
        """Flag --help funciona."""
        result = self.run_host(["--help"])
        self.assertEqual(result.returncode, 0)
        self.assertIn("Aether Host", result.stdout)

    def test_create_config(self):
        """Criação de arquivo de configuração."""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            path = f.name

        try:
            result = self.run_host(["--create-config", path])
            self.assertEqual(result.returncode, 0)
            # Verificar que arquivo foi criado e é válido
            with open(path, "r") as f:
                config = json.load(f)
            self.assertEqual(config["pipe_name"], r"\\.\pipe\aether-host")
            self.assertEqual(config["max_sessions"], 16)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_validate_config_valid(self):
        """Validação de configuração válida."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"pipe_name": r"\\.\pipe\test", "max_sessions": 8}, f)
            f.flush()
            path = f.name

        try:
            result = self.run_host(["--validate-config", path])
            self.assertEqual(result.returncode, 0)
            self.assertIn("válida", result.stdout.lower())
        finally:
            Path(path).unlink(missing_ok=True)

    def test_validate_config_invalid(self):
        """Validação rejeita configuração inválida."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"pipe_name": "invalid"}, f)
            f.flush()
            path = f.name

        try:
            result = self.run_host(["--validate-config", path, "--config", path])
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("erro", result.stderr.lower())
        finally:
            Path(path).unlink(missing_ok=True)

    def test_health_check(self):
        """Health check único funciona."""
        result = self.run_host(["--health-check"])
        self.assertEqual(result.returncode, 0)
        # Deve imprimir JSON do health
        self.assertIn("state", result.stdout)
        self.assertIn("ready", result.stdout.lower())

    def test_start_stop_no_args(self):
        """Inicialização e encerramento via terminate."""
        # Executar em background e terminar
        import time

        proc = subprocess.Popen(
            [self.python, "-u", "-m", "aether_host.main"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(self.host_dir),
            bufsize=1,
        )

        try:
            # Aguardar inicialização
            time.sleep(0.8)
            # Terminar processo
            proc.terminate()
            stdout, stderr = proc.communicate(timeout=5.0)
            # Terminate resulta em returncode negativo no Windows
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("iniciado", stdout.lower())
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
            self.fail(f"Timeout: {stdout} {stderr}")


if __name__ == "__main__":
    unittest.main()