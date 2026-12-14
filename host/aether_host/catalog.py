"""
Catálogo Allowlisted do Aether Host — Fase 3.2
Carregamento, validação e acesso controlado a itens autorizados.
"""

from __future__ import annotations

import json
import os
import re
import ntpath
from dataclasses import dataclass, fields
from pathlib import Path
from types import MappingProxyType
from typing import Any

from aether_host.models import CatalogItem, ItemType, ModelError
from aether_host.validators import (
    ValidationError,
    validate_item_id as _validate_item_id,
    expand_percent_vars_only as _expand_percent_vars_only,
    validate_windows_path as _validate_windows_path,
    validate_allowed_args as _validate_allowed_args,
    _has_reserved_name,
    _classify_reserved_name,
    _has_ads,
    _has_invalid_chars,
    _has_trailing_space_or_dot,
    _is_absolute_local_drive_path,
    _split_windows_path,
    _normalize_reserved_name,
    _PERCENT_VAR_PATTERN,
    _SUPERSCRIPT_DIGITS,
    _FILE_RESERVED_BASE,
    _CONSOLE_ALIASES,
)


# =============================================================================
# EXCEÇÕES
# =============================================================================

class CatalogError(Exception):
    """Erro base: I/O, JSON, schema raiz, limite de arquivo."""
    pass


# =============================================================================
# CONSTANTES E LIMITES
# =============================================================================

MAX_ALLOWLIST_SIZE = 1024 * 1024  # 1 MiB

# Limites para allowed_args (também definidos em validators.py)
_MAX_ALLOWED_ARGS_COUNT = 32
_MAX_ALLOWED_ARG_LENGTH = 1024
_MAX_ALLOWED_ARGS_TOTAL_LENGTH = 8192
_FORBIDDEN_ARG_CHARS = frozenset(chr(i) for i in range(32))  # Controle 0-31 + NUL


# =============================================================================
# CATALOGITEM PÚBLICO (DTO)
# =============================================================================

@dataclass(frozen=True)
class CatalogItemPublic:
    """DTO PÚBLICO exposto ao cliente via IPC/API. NÃO contém configurações execução."""

    item_id: str
    item_type: ItemType
    display_name: str
    requires_confirmation: bool
    persistence_policy: str

    @classmethod
    def from_internal(cls, internal: "CatalogItem") -> "CatalogItemPublic":
        """Constrói DTO público partir modelo interno."""
        return cls(
            item_id=internal.item_id,
            item_type=internal.item_type,
            display_name=internal.display_name,
            requires_confirmation=internal.requires_confirmation,
            persistence_policy=internal.persistence_policy,
        )


# =============================================================================
# EXECUTION CONFIG (INTERNO)
# =============================================================================

class _ExecutionConfig:
    """Configuração interna para execução — NÃO exposta ao cliente, NÃO serializada em IPC."""

    __slots__ = ("executable", "args", "working_dir")

    def __init__(self, executable: str, args: tuple[str, ...], working_dir: str) -> None:
        self.executable = executable
        self.args = args
        self.working_dir = working_dir

    def __repr__(self) -> str:
        return f"_ExecutionConfig(executable={self.executable!r}, args={self.args!r}, working_dir={self.working_dir!r})"


# =============================================================================
# CATALOG (IMUTÁVEL)
# =============================================================================

@dataclass(frozen=True)
class Catalog:
    """Catálogo imutável de itens allowlisted."""

    version: int
    items: MappingProxyType[str, CatalogItem]

    def __post_init__(self) -> None:
        """Garante invariantes da construção direta."""
        if type(self.version) is not int:
            raise ValidationError("version deve ser inteiro exato (type int, não bool, não subclass)")
        if self.version != 1:
            raise ValidationError("version deve ser exatamente 1")

        if not isinstance(self.items, MappingProxyType):
            raise ValidationError("items deve ser MappingProxyType")

        # Verificar consistência chaves == item_id
        for key, item in self.items.items():
            if key != item.item_id:
                raise ValidationError(f"Chave do catálogo '{key}' difere de item_id '{item.item_id}'")
            if not isinstance(item, CatalogItem):
                raise ValidationError(f"Item '{key}' não é instância de CatalogItem")
            # Validar item_id novamente
            _validate_item_id(item.item_id, "item_id")


# =============================================================================
# CATALOG MANAGER
# =============================================================================

class CatalogManager:
    """Gerenciador do catálogo allowlisted.

    API pública (cliente/IPC):
    - get_item() -> CatalogItemPublic
    - list_items() -> tuple[CatalogItemPublic, ...]
    - version -> int

    API interna (Host components):
    - _get_execution_config_internal() -> _ExecutionConfig
    - _get_item_internal() -> CatalogItem
    """

    def __init__(self, allowlist_path: str) -> None:
        """Carrega e valida catálogo completo."""
        self._catalog = self._load_catalog(allowlist_path)

    def _load_catalog(self, allowlist_path: str) -> Catalog:
        """Carrega arquivo com limite efetivo de 1 MiB."""
        # Ler no máximo 1 MiB + 1 byte
        try:
            with open(allowlist_path, "rb") as f:
                data = f.read(MAX_ALLOWLIST_SIZE + 1)
        except OSError as e:
            raise CatalogError(f"Erro lendo {allowlist_path}: {e}") from e

        if len(data) > MAX_ALLOWLIST_SIZE:
            raise CatalogError(f"Arquivo de allowlist excede {MAX_ALLOWLIST_SIZE} bytes (1 MiB)")

        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError as e:
            raise CatalogError(f"Arquivo de allowlist não é UTF-8 válido: {e}") from e

        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as e:
            raise CatalogError(f"JSON inválido no allowlist: {e}") from e

        # Validar schema raiz
        if not isinstance(parsed, dict):
            raise CatalogError("Allowlist deve ser um objeto JSON")

        # Campos obrigatórios
        if "version" not in parsed:
            raise CatalogError("Campo 'version' obrigatório ausente")
        if "items" not in parsed:
            raise CatalogError("Campo 'items' obrigatório ausente")

        # Rejeitar campos desconhecidos no root
        allowed_root = {"version", "items"}
        unknown = set(parsed.keys()) - allowed_root
        if unknown:
            raise CatalogError(f"Campos desconhecidos no allowlist: {sorted(unknown)}")

        # Validar version
        version = parsed["version"]
        if type(version) is not int:
            raise CatalogError("version deve ser inteiro exato (type int, não bool, não subclass)")
        if version != 1:
            raise CatalogError("version deve ser exatamente 1")

        # Validar items
        items_list = parsed["items"]
        if not isinstance(items_list, list):
            raise CatalogError("'items' deve ser uma lista")

        items_dict = {}
        for idx, item_data in enumerate(items_list):
            if not isinstance(item_data, dict):
                raise CatalogError(f"Item {idx}: deve ser um objeto")

            try:
                item = CatalogItem.from_dict(item_data)
            except ModelError as e:
                raise CatalogError(f"Item {idx} ({item_data.get('item_id', '?')}): {e}") from e

            if item.item_id in items_dict:
                raise CatalogError(f"item_id duplicado: {item.item_id}")

            items_dict[item.item_id] = item

        # Criar Catalog imutável
        return Catalog(
            version=version,
            items=MappingProxyType(items_dict),
        )

    # =========================================================================
    # API PÚBLICA (Cliente/IPC)
    # =========================================================================

    def get_item(self, item_id: str) -> CatalogItemPublic | None:
        """Retorna DTO PÚBLICO por ID opaco (comparação exata, case-sensitive) ou None."""
        item = self._catalog.items.get(item_id)
        if item is None:
            return None
        return CatalogItemPublic.from_internal(item)

    def list_items(self) -> tuple[CatalogItemPublic, ...]:
        """Retorna tupla imutável de DTOs PÚBLICOS de todos itens (ordem: item_id sort)."""
        sorted_items = sorted(self._catalog.items.values(), key=lambda x: x.item_id)
        return tuple(CatalogItemPublic.from_internal(item) for item in sorted_items)

    @property
    def version(self) -> int:
        """Versão do schema (sempre 1 na Fase 3.2)."""
        return self._catalog.version

    # =========================================================================
    # API INTERNA (Host components: Process Manager, ConPTY Manager, Session Lifecycle)
    # =========================================================================

    def _get_item_internal(self, item_id: str) -> CatalogItem | None:
        """Retorna modelo INTERNO completo (ou None)."""
        return self._catalog.items.get(item_id)

    def _get_execution_config_internal(self, item_id: str) -> _ExecutionConfig:
        """USO INTERNO DO HOST (prefixo _ = convenção Python, não barreira de segurança)."""
        item = self._catalog.items.get(item_id)
        if item is None:
            raise CatalogError(f"Item não encontrado: {item_id}")
        return _ExecutionConfig(
            executable=item.executable,
            args=item.allowed_args,
            working_dir=item.working_dir,
        )


# =============================================================================
# CARREGAMENTO DE ARQUIVO ALLOWLIST (função standalone para uso direto se necessário)
# =============================================================================

def load_allowlist(allowlist_path: str) -> CatalogManager:
    """Carrega catálogo a partir de arquivo allowlist.json."""
    return CatalogManager(allowlist_path)