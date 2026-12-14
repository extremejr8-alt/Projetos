"""
Testes de configuração do Aether Host — Fase 3.1
Validação estrita, rejection de configurações inválidas.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aether_host.config import (
    load_config,
    HostConfig,
    ConfigError,
    create_default_config_file,
    DEFAULT_CONFIG,
)


class TestConfig(unittest.TestCase):
    """Testes de carregamento e validação de configuração."""

    def test_load_default_config(self):
        """Configuração padrão carrega sem arquivo."""
        config = load_config(None)
        self.assertIsInstance(config, HostConfig)
        self.assertEqual(config.pipe_name, DEFAULT_CONFIG["pipe_name"])
        self.assertEqual(config.max_sessions, DEFAULT_CONFIG["max_sessions"])
        self.assertEqual(config.session_buffer_bytes, DEFAULT_CONFIG["session_buffer_bytes"])
        self.assertEqual(config.log_level, DEFAULT_CONFIG["log_level"])

    def test_load_valid_config_file(self):
        """Arquivo de configuração válido carrega corretamente."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({
                "pipe_name": r"\\.\pipe\custom-host",
                "max_sessions": 8,
                "session_buffer_bytes": 32768,
                "log_level": "DEBUG",
            }, f)
            f.flush()
            path = f.name

        try:
            config = load_config(path)
            self.assertEqual(config.pipe_name, r"\\.\pipe\custom-host")
            self.assertEqual(config.max_sessions, 8)
            self.assertEqual(config.session_buffer_bytes, 32768)
            self.assertEqual(config.log_level, "DEBUG")
            # Valores não especificados devem vir dos defaults
            self.assertEqual(config.log_max_bytes, DEFAULT_CONFIG["log_max_bytes"])
        finally:
            Path(path).unlink()

    def test_reject_invalid_pipe_name(self):
        """Rejeita pipe_name sem prefixo correto."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"pipe_name": "invalid-pipe"}, f)
            f.flush()
            path = f.name

        try:
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("pipe_name deve começar", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_reject_invalid_pipe_name_chars(self):
        """Rejeita pipe_name com caracteres inválidos."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"pipe_name": r"\\.\pipe\invalid name!"}, f)
            f.flush()
            path = f.name

        try:
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("apenas [A-Za-z0-9_-]", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_reject_bool_for_int_field(self):
        """Rejeita booleano onde espera inteiro."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"max_sessions": True}, f)  # bool não é int
            f.flush()
            path = f.name

        try:
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("não pode ser booleano", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_reject_float_for_int_field(self):
        """Rejeita float onde espera inteiro."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"max_sessions": 16.5}, f)
            f.flush()
            path = f.name

        try:
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("deve ser inteiro", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_reject_out_of_bounds_max_sessions(self):
        """Rejeita max_sessions fora dos limites."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"max_sessions": 100}, f)
            f.flush()
            path = f.name

        try:
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("entre 1 e 64", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_reject_invalid_log_level(self):
        """Rejeita log_level inválido."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"log_level": "VERBOSE"}, f)
            f.flush()
            path = f.name

        try:
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("deve ser um de", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_reject_invalid_json(self):
        """Rejeita JSON malformado."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write("{ invalid json }")
            f.flush()
            path = f.name

        try:
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("JSON inválido", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_reject_non_dict_root(self):
        """Rejeita raiz não-objeto."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(["not", "a", "dict"], f)
            f.flush()
            path = f.name

        try:
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertIn("deve ser um objeto JSON", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_config_to_dict_roundtrip(self):
        """Serialização para dict preserva valores."""
        config = load_config(None)
        d = config.to_dict()
        self.assertEqual(d["pipe_name"], config.pipe_name)
        self.assertEqual(d["max_sessions"], config.max_sessions)

    def test_create_default_config_file(self):
        """Criação de arquivo de configuração padrão."""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            path = f.name

        try:
            create_default_config_file(path)
            # Verificar que pode ser carregado
            config = load_config(path)
            self.assertEqual(config.pipe_name, DEFAULT_CONFIG["pipe_name"])
        finally:
            Path(path).unlink()


if __name__ == "__main__":
    unittest.main()