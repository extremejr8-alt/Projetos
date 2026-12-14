"""
Testes do Catálogo Allowlisted do Aether Host — Fase 3.2
Cobertura completa per v7 spec: item_id, path, allowed_args, CatalogItemPublic, CatalogManager, load_allowlist, error handling, edge cases.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from aether_host.catalog import (
    CatalogManager,
    CatalogItemPublic,
    CatalogError,
    _ExecutionConfig,
    load_allowlist,
)
from aether_host.validators import (
    ValidationError,
    validate_item_id as _validate_item_id,
    validate_windows_path as _validate_windows_path,
    validate_allowed_args as _validate_allowed_args,
    expand_percent_vars_only as _expand_percent_vars_only,
    _has_reserved_name,
    _classify_reserved_name,
)
from aether_host.models import CatalogItem, ItemType, ModelError


class TestValidateItemId(unittest.TestCase):
    """Testes de validação de item_id."""

    def test_valid_item_id_simple(self):
        """Aceita item_id simples válido."""
        self.assertEqual(_validate_item_id("test", "item_id"), "test")

    def test_valid_item_id_with_hyphens(self):
        """Aceita item_id com hífens internos."""
        self.assertEqual(_validate_item_id("cmd-terminal", "item_id"), "cmd-terminal")

    def test_valid_item_id_alphanumeric(self):
        """Aceita item_id alfanumérico."""
        self.assertEqual(_validate_item_id("item123", "item_id"), "item123")

    def test_valid_item_id_max_length(self):
        """Aceita item_id com 64 caracteres."""
        long_id = "a" + "b" * 62 + "c"
        self.assertEqual(_validate_item_id(long_id, "item_id"), long_id)

    def test_reject_empty_item_id(self):
        """Rejeita item_id vazio."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_item_id("", "item_id")
        self.assertIn("1-64 caracteres", str(ctx.exception))

    def test_reject_item_id_too_long(self):
        """Rejeita item_id com mais de 64 caracteres."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_item_id("a" * 65, "item_id")
        self.assertIn("1-64 caracteres", str(ctx.exception))

    def test_reject_uppercase_item_id(self):
        """Rejeita item_id com maiúsculas."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_item_id("Test", "item_id")
        self.assertIn("[a-z0-9-]", str(ctx.exception))

    def test_reject_item_id_starting_with_hyphen(self):
        """Rejeita item_id iniciando com hífen."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_item_id("-test", "item_id")
        self.assertIn("não iniciar/terminar com hífen", str(ctx.exception))

    def test_reject_item_id_ending_with_hyphen(self):
        """Rejeita item_id terminando com hífen."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_item_id("test-", "item_id")
        self.assertIn("não iniciar/terminar com hífen", str(ctx.exception))

    def test_reject_item_id_special_chars(self):
        """Rejeita item_id com caracteres especiais."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_item_id("test_item", "item_id")
        self.assertIn("[a-z0-9-]", str(ctx.exception))

    def test_reject_non_string_item_id(self):
        """Rejeita item_id não-string."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_item_id(123, "item_id")
        self.assertIn("deve ser string", str(ctx.exception))

    def test_field_name_in_error_message(self):
        """Mensagem de erro inclui field_name."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_item_id("", "custom_field")
        self.assertIn("custom_field", str(ctx.exception))


class TestExpandPercentVarsOnly(unittest.TestCase):
    """Testes de expansão exclusiva de %VAR%."""

    def test_expand_simple_var(self):
        """Expande variável simples %VAR%."""
        os.environ["TEST_VAR"] = "C:\\Windows"
        try:
            result = _expand_percent_vars_only("%TEST_VAR%\\System32")
            self.assertEqual(result, "C:\\Windows\\System32")
        finally:
            del os.environ["TEST_VAR"]

    def test_expand_multiple_vars(self):
        """Expande múltiplas variáveis."""
        os.environ["DRIVE"] = "C:"
        os.environ["PATH_PART"] = "Windows\\System32"
        try:
            result = _expand_percent_vars_only("%DRIVE%\\%PATH_PART%")
            self.assertEqual(result, "C:\\Windows\\System32")
        finally:
            del os.environ["DRIVE"]
            del os.environ["PATH_PART"]

    def test_reject_dollar_var(self):
        """Rejeita sintaxe $VAR."""
        with self.assertRaises(ValidationError) as ctx:
            _expand_percent_vars_only("$HOME/path")
        self.assertIn("$VAR", str(ctx.exception))

    def test_reject_brace_var(self):
        """Rejeita sintaxe ${VAR}."""
        with self.assertRaises(ValidationError) as ctx:
            _expand_percent_vars_only("${HOME}/path")
        self.assertIn("${VAR}", str(ctx.exception))

    def test_reject_empty_var(self):
        """Rejeita variável vazia %%."""
        with self.assertRaises(ValidationError) as ctx:
            _expand_percent_vars_only("C:\\%%\\path")
        self.assertIn("malformada", str(ctx.exception))

    def test_reject_undefined_var(self):
        """Rejeita variável não definida."""
        with self.assertRaises(ValidationError) as ctx:
            _expand_percent_vars_only("%UNDEFINED_VAR%\\path")
        self.assertIn("não definida", str(ctx.exception))

    def test_reject_unclosed_percent(self):
        """Rejeita % não fechado."""
        os.environ["TEST"] = "value"
        try:
            with self.assertRaises(ValidationError) as ctx:
                _expand_percent_vars_only("C:\\%TEST\\path")
            self.assertIn("malformada", str(ctx.exception))
        finally:
            del os.environ["TEST"]


class TestValidateWindowsPath(unittest.TestCase):
    """Testes de validação de caminhos Windows."""

    def test_valid_absolute_path(self):
        """Aceita caminho absoluto válido."""
        result = _validate_windows_path(r"C:\Windows\System32", "executable")
        self.assertEqual(result, r"C:\Windows\System32")

    def test_valid_path_with_forward_slash(self):
        """Aceita caminho com forward slash (normalizado)."""
        result = _validate_windows_path(r"C:/Windows/System32", "executable")
        self.assertEqual(result, r"C:\Windows\System32")

    def test_valid_path_with_percent_var(self):
        """Aceita caminho com %VAR% expandido."""
        os.environ["SYSTEMROOT"] = r"C:\Windows"
        try:
            result = _validate_windows_path(r"%SYSTEMROOT%\System32", "executable")
            self.assertEqual(result, r"C:\Windows\System32")
        finally:
            del os.environ["SYSTEMROOT"]

    def test_allow_empty_when_allowed(self):
        """Permite string vazia quando allow_empty=True."""
        result = _validate_windows_path("", "working_dir", allow_empty=True)
        self.assertEqual(result, "")

    def test_reject_empty_when_not_allowed(self):
        """Rejeita string vazia quando allow_empty=False."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path("", "executable", allow_empty=False)
        self.assertIn("não pode ser vazio", str(ctx.exception))

    def test_reject_non_string(self):
        """Rejeita não-string."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(123, "executable")
        self.assertIn("deve ser string", str(ctx.exception))

    def test_reject_unc_path(self):
        """Rejeita caminho UNC."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"\\server\share\path", "executable")
        self.assertIn("UNC", str(ctx.exception))

    def test_reject_device_namespace(self):
        """Rejeita device namespace \\\\.\\."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"\\.\pipe\test", "executable")
        self.assertIn("device namespaces", str(ctx.exception))

    def test_reject_extended_length(self):
        """Rejeita extended-length \\\\?\\."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"\\?\C:\path", "executable")
        self.assertIn("extended-length", str(ctx.exception))

    def test_reject_ads(self):
        """Rejeita Alternate Data Streams."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\path\file:stream", "executable")
        self.assertIn("Alternate Data Streams", str(ctx.exception))

    def test_reject_invalid_chars(self):
        """Rejeita caracteres inválidos."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\path<>", "executable")
        self.assertIn("caracteres inválidos", str(ctx.exception))

    def test_reject_control_chars(self):
        """Rejeita caracteres de controle."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path("C:\\path\\" + chr(0), "executable")
        self.assertIn("caracteres inválidos", str(ctx.exception))

    def test_reject_trailing_space(self):
        """Rejeita segmento terminando em espaço."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\path \file", "executable")
        self.assertIn("espaço ou ponto", str(ctx.exception))

    def test_reject_trailing_dot(self):
        """Rejeita segmento terminando em ponto."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\path.\file", "executable")
        self.assertIn("espaço ou ponto", str(ctx.exception))

    def test_reject_reserved_name_con(self):
        """Rejeita nome reservado CON."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\CON", "executable")
        self.assertIn("nome reservado", str(ctx.exception))

    def test_reject_reserved_name_prn(self):
        """Rejeita nome reservado PRN."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\PRN.exe", "executable")
        self.assertIn("nome reservado", str(ctx.exception))

    def test_reject_reserved_name_aux(self):
        """Rejeita nome reservado AUX."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\AUX.log", "executable")
        self.assertIn("nome reservado", str(ctx.exception))

    def test_reject_reserved_name_nul(self):
        """Rejeita nome reservado NUL."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\NUL.txt", "executable")
        self.assertIn("nome reservado", str(ctx.exception))

    def test_reject_reserved_name_com1(self):
        """Rejeita nome reservado COM1."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\COM1", "executable")
        self.assertIn("nome reservado", str(ctx.exception))

    def test_reject_reserved_name_lpt1(self):
        """Rejeita nome reservado LPT1."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\LPT1", "executable")
        self.assertIn("nome reservado", str(ctx.exception))

    def test_reject_console_alias_conin(self):
        """Rejeita alias de console CONIN$."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\CONIN$", "executable")
        self.assertIn("nome reservado", str(ctx.exception))

    def test_reject_console_alias_conout(self):
        """Rejeita alias de console CONOUT$."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"C:\CONOUT$.log", "executable")
        self.assertIn("nome reservado", str(ctx.exception))

    def test_reject_relative_path(self):
        """Rejeita caminho relativo."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"..\path", "executable")
        self.assertIn("caminho absoluto local", str(ctx.exception))

    def test_reject_no_drive_letter(self):
        """Rejeita caminho sem letra de unidade."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"\Windows\System32", "executable")
        self.assertIn("caminho absoluto local", str(ctx.exception))

    def test_reject_non_ascii_drive_letter(self):
        """Rejeita letra de unidade não-ASCII."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_windows_path(r"С:\Windows", "executable")  # Cyrillic C
        self.assertIn("caminho absoluto local", str(ctx.exception))

    def test_normalizes_path(self):
        """Normaliza caminho no final."""
        result = _validate_windows_path(r"C:\Windows\..\Windows\System32", "executable")
        self.assertEqual(result, r"C:\Windows\System32")


class TestValidateAllowedArgs(unittest.TestCase):
    """Testes de validação de allowed_args."""

    def test_valid_empty_args(self):
        """Aceita tupla vazia."""
        _validate_allowed_args(())

    def test_valid_single_arg(self):
        """Aceita argumento único."""
        _validate_allowed_args(("--flag",))

    def test_valid_multiple_args(self):
        """Aceita múltiplos argumentos."""
        _validate_allowed_args(("--port", "8080", "--host", "localhost"))

    def test_valid_max_args(self):
        """Aceita máximo de 32 argumentos."""
        args = tuple(f"--arg{i}" for i in range(32))
        _validate_allowed_args(args)

    def test_reject_non_tuple(self):
        """Rejeita não-tupla."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_allowed_args(["--flag"])
        self.assertIn("deve ser tupla", str(ctx.exception))

    def test_reject_too_many_args(self):
        """Rejeita mais de 32 argumentos."""
        args = tuple(f"--arg{i}" for i in range(33))
        with self.assertRaises(ValidationError) as ctx:
            _validate_allowed_args(args)
        self.assertIn("máximo 32", str(ctx.exception))

    def test_reject_non_string_arg(self):
        """Rejeita argumento não-string."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_allowed_args(("--flag", 123))
        self.assertIn("deve ser string", str(ctx.exception))

    def test_reject_empty_arg(self):
        """Rejeita argumento vazio."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_allowed_args(("--flag", ""))
        self.assertIn("vazios não são permitidos", str(ctx.exception))

    def test_reject_arg_too_long(self):
        """Rejeita argumento excedendo 1024 chars."""
        long_arg = "a" * 1025
        with self.assertRaises(ValidationError) as ctx:
            _validate_allowed_args((long_arg,))
        self.assertIn("1024 caracteres", str(ctx.exception))

    def test_reject_duplicate_args(self):
        """Rejeita argumentos duplicados."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_allowed_args(("--flag", "--flag"))
        self.assertIn("duplicados não são permitidos", str(ctx.exception))

    def test_reject_control_chars_in_arg(self):
        """Rejeita caracteres de controle em argumento."""
        with self.assertRaises(ValidationError) as ctx:
            _validate_allowed_args(("--flag\x00",))
        self.assertIn("caracteres de controle", str(ctx.exception))

    def test_reject_total_length_exceeded(self):
        """Rejeita comprimento total excedendo 8192."""
        args = tuple("a" * 300 + str(i) for i in range(28))  # 8400+ total, unique
        with self.assertRaises(ValidationError) as ctx:
            _validate_allowed_args(args)
        self.assertIn("comprimento total excede 8192", str(ctx.exception))


class TestHasReservedName(unittest.TestCase):
    """Testes de detecção de nomes reservados."""

    def test_detect_con(self):
        """Detecta CON."""
        self.assertTrue(_has_reserved_name(r"C:\CON"))

    def test_detect_prn(self):
        """Detecta PRN."""
        self.assertTrue(_has_reserved_name(r"C:\path\PRN.exe"))

    def test_detect_aux(self):
        """Detecta AUX."""
        self.assertTrue(_has_reserved_name(r"C:\AUX.log"))

    def test_detect_nul(self):
        """Detecta NUL."""
        self.assertTrue(_has_reserved_name(r"C:\NUL.txt"))

    def test_detect_com1_to_com9(self):
        """Detecta COM1-COM9."""
        for i in range(1, 10):
            self.assertTrue(_has_reserved_name(f"C:\\COM{i}"))

    def test_detect_lpt1_to_lpt9(self):
        """Detecta LPT1-LPT9."""
        for i in range(1, 10):
            self.assertTrue(_has_reserved_name(f"C:\\LPT{i}"))

    def test_detect_conin(self):
        """Detecta CONIN$."""
        self.assertTrue(_has_reserved_name(r"C:\CONIN$"))

    def test_detect_conout(self):
        """Detecta CONOUT$."""
        self.assertTrue(_has_reserved_name(r"C:\CONOUT$.log"))

    def test_detect_with_extension(self):
        """Detecta nomes reservados com extensão."""
        self.assertTrue(_has_reserved_name(r"C:\CON.log.exe"))

    def test_detect_superscript_digits(self):
        """Detecta sobrescritos Unicode como dígitos."""
        self.assertTrue(_has_reserved_name(r"C:\COM¹"))  # ¹ = 1
        self.assertTrue(_has_reserved_name(r"C:\LPT²"))  # ² = 2

    def test_no_false_positive_normal(self):
        """Não detecta falso positivo em nomes normais."""
        self.assertFalse(_has_reserved_name(r"C:\Windows\System32"))
        self.assertFalse(_has_reserved_name(r"C:\Program Files\App"))
        self.assertFalse(_has_reserved_name(r"C:\Users\Test\Documents"))

    def test_no_false_positive_con_like(self):
        """Não detecta CON-like que não são reservados."""
        self.assertFalse(_has_reserved_name(r"C:\CONFIG"))
        self.assertFalse(_has_reserved_name(r"C:\CONTAINER"))
        self.assertFalse(_has_reserved_name(r"C:\CONNECT"))


class TestClassifyReservedName(unittest.TestCase):
    """Testes de classificação de nomes reservados."""

    def test_classify_file_reserved(self):
        """Classifica nomes reservados de arquivo."""
        self.assertEqual(_classify_reserved_name(r"C:\CON"), "file")
        self.assertEqual(_classify_reserved_name(r"C:\PRN.exe"), "file")

    def test_classify_console_alias(self):
        """Classifica aliases de console."""
        self.assertEqual(_classify_reserved_name(r"C:\CONIN$"), "console")
        self.assertEqual(_classify_reserved_name(r"C:\CONOUT$.log"), "console")

    def test_classify_none(self):
        """Classifica como none para nomes normais."""
        self.assertEqual(_classify_reserved_name(r"C:\Windows"), "none")
        self.assertEqual(_classify_reserved_name(r"C:\Program Files"), "none")


class TestCatalogItemPublic(unittest.TestCase):
    """Testes do DTO público CatalogItemPublic."""

    def test_from_internal(self):
        """Constrói DTO a partir de modelo interno."""
        internal = CatalogItem(
            item_id="test-item",
            item_type=ItemType.TERMINAL,
            display_name="Test Terminal",
            executable=r"C:\Windows\System32\cmd.exe",
            allowed_args=("/Q",),
            working_dir=r"C:\Users\Test",
            requires_confirmation=True,
            persistence_policy="persist",
        )
        public = CatalogItemPublic.from_internal(internal)

        self.assertEqual(public.item_id, "test-item")
        self.assertEqual(public.item_type, ItemType.TERMINAL)
        self.assertEqual(public.display_name, "Test Terminal")
        self.assertTrue(public.requires_confirmation)
        self.assertEqual(public.persistence_policy, "persist")

    def test_no_executable_in_public(self):
        """DTO público NÃO contém executable."""
        internal = CatalogItem(
            item_id="test",
            item_type=ItemType.WEB,
            display_name="Test",
            executable=r"C:\app.exe",
            allowed_args=(),
            working_dir="",
            requires_confirmation=False,
            persistence_policy="ephemeral",
        )
        public = CatalogItemPublic.from_internal(internal)
        # Verificar que não tem campo executable
        self.assertFalse(hasattr(public, "executable"))
        self.assertFalse(hasattr(public, "allowed_args"))
        self.assertFalse(hasattr(public, "working_dir"))

    def test_no_allowed_args_in_public(self):
        """DTO público NÃO contém allowed_args."""
        internal = CatalogItem(
            item_id="test",
            item_type=ItemType.WEB,
            display_name="Test",
            executable=r"C:\app.exe",
            allowed_args=("--port", "8080"),
            working_dir=r"C:\App",
            requires_confirmation=False,
            persistence_policy="ephemeral",
        )
        public = CatalogItemPublic.from_internal(internal)
        self.assertFalse(hasattr(public, "allowed_args"))

    def test_no_working_dir_in_public(self):
        """DTO público NÃO contém working_dir."""
        internal = CatalogItem(
            item_id="test",
            item_type=ItemType.WEB,
            display_name="Test",
            executable=r"C:\app.exe",
            allowed_args=(),
            working_dir=r"C:\App",
            requires_confirmation=False,
            persistence_policy="ephemeral",
        )
        public = CatalogItemPublic.from_internal(internal)
        self.assertFalse(hasattr(public, "working_dir"))


class TestExecutionConfig(unittest.TestCase):
    """Testes de _ExecutionConfig (interno)."""

    def test_creation(self):
        """Criação básica."""
        config = _ExecutionConfig(
            executable=r"C:\app.exe",
            args=("--flag", "--value"),
            working_dir=r"C:\App",
        )
        self.assertEqual(config.executable, r"C:\app.exe")
        self.assertEqual(config.args, ("--flag", "--value"))
        self.assertEqual(config.working_dir, r"C:\App")

    def test_repr(self):
        """Representação string."""
        config = _ExecutionConfig(
            executable=r"C:\app.exe",
            args=("--flag",),
            working_dir=r"C:\App",
        )
        repr_str = repr(config)
        self.assertIn("app.exe", repr_str)
        self.assertIn("--flag", repr_str)
        self.assertIn("App", repr_str)


class TestCatalogManagerLoadAllowlist(unittest.TestCase):
    """Testes de carregamento de allowlist via CatalogManager."""

    def create_temp_allowlist(self, content: dict) -> str:
        """Cria arquivo allowlist temporário."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(content, f)
            return f.name

    def test_load_valid_allowlist(self):
        """Carrega allowlist válida."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "cmd-terminal",
                    "type": "terminal",
                    "display_name": "Command Prompt",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "allowed_args": ["/Q"],
                    "working_dir": r"C:\Users\Test",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            self.assertEqual(manager.version, 1)
            self.assertEqual(len(manager.list_items()), 1)
        finally:
            os.unlink(path)

    def test_load_multiple_items(self):
        """Carrega múltiplos itens."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "cmd-terminal",
                    "type": "terminal",
                    "display_name": "Command Prompt",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                },
                {
                    "item_id": "9router",
                    "type": "web",
                    "display_name": "9Router",
                    "executable": r"C:\Program Files\9Router\9router.exe",
                    "requires_confirmation": False,
                    "persistence_policy": "ephemeral",
                },
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            items = manager.list_items()
            self.assertEqual(len(items), 2)
            self.assertEqual(items[0].item_id, "9router")  # ordem alfabética
            self.assertEqual(items[1].item_id, "cmd-terminal")
        finally:
            os.unlink(path)

    def test_get_item_existing(self):
        """Retorna item existente."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "test-item",
                    "type": "terminal",
                    "display_name": "Test",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            item = manager.get_item("test-item")
            self.assertIsNotNone(item)
            self.assertEqual(item.item_id, "test-item")
            self.assertEqual(item.item_type, ItemType.TERMINAL)
        finally:
            os.unlink(path)

    def test_get_item_nonexistent(self):
        """Retorna None para item inexistente."""
        content = {
            "version": 1,
            "items": [],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            item = manager.get_item("nonexistent")
            self.assertIsNone(item)
        finally:
            os.unlink(path)

    def test_get_item_case_sensitive(self):
        """Comparação case-sensitive."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "test-item",
                    "type": "terminal",
                    "display_name": "Test",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            self.assertIsNone(manager.get_item("TEST-ITEM"))
            self.assertIsNone(manager.get_item("Test-Item"))
        finally:
            os.unlink(path)

    def test_reject_file_over_1mib(self):
        """Rejeita arquivo > 1 MiB."""
        # Each item ~200 bytes, need ~5000 items to exceed 1 MiB
        large_content = {
            "version": 1,
            "items": [
                {
                    "item_id": f"item{i}",
                    "type": "terminal",
                    "display_name": "Test" + "x" * 100,  # larger display_name
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "allowed_args": ["--arg" + "x" * 200],
                    "working_dir": r"C:\Windows\System32",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
                for i in range(5000)
            ],
        }
        path = self.create_temp_allowlist(large_content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("1 MiB", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_invalid_utf8(self):
        """Rejeita arquivo não-UTF-8."""
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".json", delete=False) as f:
            f.write(b"\xff\xfe")  # BOM UTF-16
            path = f.name
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("UTF-8", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_invalid_json(self):
        """Rejeita JSON malformado."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            f.write("{ invalid json }")
            path = f.name
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("JSON inválido", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_non_dict_root(self):
        """Rejeita raiz não-objeto."""
        content = ["item1", "item2"]
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("objeto JSON", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_missing_version(self):
        """Rejeita version ausente."""
        content = {"items": []}
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("version", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_missing_items(self):
        """Rejeita items ausente."""
        content = {"version": 1}
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("items", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_unknown_root_fields(self):
        """Rejeita campos desconhecidos no root."""
        content = {"version": 1, "items": [], "unknown": "field"}
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("Campos desconhecidos", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_version_not_int(self):
        """Rejeita version não-int."""
        content = {"version": "1", "items": []}
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("inteiro exato", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_version_not_1(self):
        """Rejeita version != 1."""
        content = {"version": 2, "items": []}
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("exatamente 1", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_items_not_list(self):
        """Rejeita items não-lista."""
        content = {"version": 1, "items": {}}
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("deve ser uma lista", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_item_not_dict(self):
        """Rejeita item não-objeto."""
        content = {"version": 1, "items": ["not-an-object"]}
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("deve ser um objeto", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_duplicate_item_id(self):
        """Rejeita item_id duplicado."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "duplicate",
                    "type": "terminal",
                    "display_name": "Test 1",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                },
                {
                    "item_id": "duplicate",
                    "type": "web",
                    "display_name": "Test 2",
                    "executable": r"C:\app.exe",
                    "requires_confirmation": False,
                    "persistence_policy": "ephemeral",
                },
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("duplicado", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_reject_invalid_item(self):
        """Rejeita item inválido com erro contextual."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "Invalid_ID",  # maiúsculas inválidas
                    "type": "terminal",
                    "display_name": "Test",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("Item 0", str(ctx.exception))
            self.assertIn("[a-z0-9-]", str(ctx.exception))
        finally:
            os.unlink(path)


class TestCatalogManagerInternalAPI(unittest.TestCase):
    """Testes da API interna do CatalogManager."""

    def create_temp_allowlist(self, content: dict) -> str:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(content, f)
            return f.name

    def test_get_item_internal(self):
        """Retorna modelo interno completo."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "test-item",
                    "type": "terminal",
                    "display_name": "Test",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "allowed_args": ["/Q"],
                    "working_dir": r"C:\Users\Test",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            internal = manager._get_item_internal("test-item")
            self.assertIsNotNone(internal)
            self.assertEqual(internal.item_id, "test-item")
            self.assertEqual(internal.allowed_args, ("/Q",))
            self.assertEqual(internal.working_dir, r"C:\Users\Test")
        finally:
            os.unlink(path)

    def test_get_item_internal_nonexistent(self):
        """Retorna None para item inexistente."""
        content = {"version": 1, "items": []}
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            internal = manager._get_item_internal("nonexistent")
            self.assertIsNone(internal)
        finally:
            os.unlink(path)

    def test_get_execution_config_internal(self):
        """Retorna _ExecutionConfig com dados de execução."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "test-item",
                    "type": "terminal",
                    "display_name": "Test",
                    "executable": r"C:\app.exe",
                    "allowed_args": ["--flag", "--value"],
                    "working_dir": r"C:\App",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            exec_config = manager._get_execution_config_internal("test-item")
            self.assertIsInstance(exec_config, _ExecutionConfig)
            self.assertEqual(exec_config.executable, r"C:\app.exe")
            self.assertEqual(exec_config.args, ("--flag", "--value"))
            self.assertEqual(exec_config.working_dir, r"C:\App")
        finally:
            os.unlink(path)

    def test_get_execution_config_internal_missing(self):
        """Levanta CatalogError para item inexistente."""
        content = {"version": 1, "items": []}
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            with self.assertRaises(CatalogError) as ctx:
                manager._get_execution_config_internal("nonexistent")
            self.assertIn("não encontrado", str(ctx.exception))
        finally:
            os.unlink(path)


class TestLoadAllowlistStandalone(unittest.TestCase):
    """Testes da função standalone load_allowlist."""

    def create_temp_allowlist(self, content: dict) -> str:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(content, f)
            return f.name

    def test_load_allowlist_returns_manager(self):
        """Retorna instância de CatalogManager."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "test",
                    "type": "terminal",
                    "display_name": "Test",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = load_allowlist(path)
            self.assertIsInstance(manager, CatalogManager)
            self.assertEqual(manager.version, 1)
        finally:
            os.unlink(path)


class TestCatalogImmutable(unittest.TestCase):
    """Testes de imutabilidade do Catalog."""

    def test_items_is_mapping_proxy(self):
        """items é MappingProxyType imutável."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "test",
                    "type": "terminal",
                    "display_name": "Test",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            from types import MappingProxyType
            self.assertIsInstance(manager._catalog.items, MappingProxyType)
        finally:
            os.unlink(path)

    def create_temp_allowlist(self, content: dict) -> str:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(content, f)
            return f.name


class TestCatalogEdgeCases(unittest.TestCase):
    """Testes de casos de borda."""

    def create_temp_allowlist(self, content: dict) -> str:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(content, f)
            return f.name

    def test_item_with_all_optional_fields(self):
        """Item com todos os campos opcionais preenchidos."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "full-item",
                    "type": "desktop",
                    "display_name": "Full App",
                    "executable": r"C:\App\app.exe",
                    "allowed_args": ["--arg1", "--arg2"],
                    "working_dir": r"C:\App",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            item = manager.get_item("full-item")
            self.assertEqual(item.display_name, "Full App")
            internal = manager._get_item_internal("full-item")
            self.assertEqual(internal.allowed_args, ("--arg1", "--arg2"))
            self.assertEqual(internal.working_dir, r"C:\App")
        finally:
            os.unlink(path)

    def test_item_minimal_fields(self):
        """Item apenas com campos obrigatórios + required fields."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "minimal",
                    "type": "web",
                    "display_name": "Minimal",
                    "executable": r"C:\App\app.exe",
                    "requires_confirmation": False,
                    "persistence_policy": "ephemeral",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            item = manager.get_item("minimal")
            self.assertEqual(item.item_type, ItemType.WEB)
            internal = manager._get_item_internal("minimal")
            self.assertEqual(internal.allowed_args, ())
            self.assertEqual(internal.working_dir, "")
        finally:
            os.unlink(path)

    def test_item_type_game(self):
        """Tipo game é aceito."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "game-item",
                    "type": "game",
                    "display_name": "Game",
                    "executable": r"C:\Games\game.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "ephemeral",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            item = manager.get_item("game-item")
            self.assertEqual(item.item_type, ItemType.GAME)
        finally:
            os.unlink(path)

    def test_item_type_desktop(self):
        """Tipo desktop é aceito."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "desktop-item",
                    "type": "desktop",
                    "display_name": "Desktop App",
                    "executable": r"C:\App\app.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            item = manager.get_item("desktop-item")
            self.assertEqual(item.item_type, ItemType.DESKTOP)
        finally:
            os.unlink(path)

    def test_terminal_requires_confirmation_true(self):
        """Terminal exige requires_confirmation=True."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "terminal-ok",
                    "type": "terminal",
                    "display_name": "Terminal OK",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": True,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            self.assertIsNotNone(manager.get_item("terminal-ok"))
        finally:
            os.unlink(path)

    def test_terminal_rejects_requires_confirmation_false(self):
        """Terminal rejeita requires_confirmation=False."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "terminal-bad",
                    "type": "terminal",
                    "display_name": "Terminal Bad",
                    "executable": r"C:\Windows\System32\cmd.exe",
                    "requires_confirmation": False,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("exigem requires_confirmation=true", str(ctx.exception))
        finally:
            os.unlink(path)

    def test_persist_policy(self):
        """Policy persist aceita."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "persist-item",
                    "type": "web",
                    "display_name": "Persist",
                    "executable": r"C:\App\app.exe",
                    "requires_confirmation": False,
                    "persistence_policy": "persist",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            item = manager.get_item("persist-item")
            self.assertEqual(item.persistence_policy, "persist")
        finally:
            os.unlink(path)

    def test_ephemeral_policy(self):
        """Policy ephemeral aceita."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "ephemeral-item",
                    "type": "web",
                    "display_name": "Ephemeral",
                    "executable": r"C:\App\app.exe",
                    "requires_confirmation": False,
                    "persistence_policy": "ephemeral",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            manager = CatalogManager(path)
            item = manager.get_item("ephemeral-item")
            self.assertEqual(item.persistence_policy, "ephemeral")
        finally:
            os.unlink(path)

    def test_reject_invalid_persistence_policy(self):
        """Rejeita persistence_policy inválida."""
        content = {
            "version": 1,
            "items": [
                {
                    "item_id": "bad-policy",
                    "type": "web",
                    "display_name": "Bad Policy",
                    "executable": r"C:\App\app.exe",
                    "requires_confirmation": False,
                    "persistence_policy": "invalid",
                }
            ],
        }
        path = self.create_temp_allowlist(content)
        try:
            with self.assertRaises(CatalogError) as ctx:
                CatalogManager(path)
            self.assertIn("'ephemeral', 'persist'", str(ctx.exception))
        finally:
            os.unlink(path)


class TestCatalogErrorHierarchy(unittest.TestCase):
    """Testes de hierarquia de erros."""

    def test_catalog_error_base(self):
        """CatalogError é exceção base."""
        self.assertTrue(issubclass(CatalogError, Exception))

    def test_validation_error_base(self):
        """ValidationError é exceção base."""
        self.assertTrue(issubclass(ValidationError, Exception))

    def test_model_error_base(self):
        """ModelError é exceção base."""
        from aether_host.models import ModelError
        self.assertTrue(issubclass(ModelError, Exception))


if __name__ == "__main__":
    unittest.main()