"""
Validadores centrais do Aether Host — Fase 3.1 + 3.2
Funções de validação puras, sem dependências circulares.
"""

from __future__ import annotations

import os
import re
import ntpath
from typing import Any


# =============================================================================
# CONSTANTES E LIMITES
# =============================================================================

# Limites para allowed_args
_MAX_ALLOWED_ARGS_COUNT = 32
_MAX_ALLOWED_ARG_LENGTH = 1024
_MAX_ALLOWED_ARGS_TOTAL_LENGTH = 8192
_FORBIDDEN_ARG_CHARS = frozenset(chr(i) for i in range(32))  # Controle 0-31 + NUL

# Pattern para %VAR% (sintaxe Windows cmd)
_PERCENT_VAR_PATTERN = re.compile(r"%([^%]+)%")

# item_id: lowercase alfanumérico + hífen, 1-64 chars, não inicia/termina com hífen
_ITEM_ID_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")

# Nomes reservados de ARQUIVOS (Microsoft Docs) — regra: TODAS extensões
_FILE_RESERVED_BASE = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})

# Aliases de CONSOLE — política Aether conservadora: rejeita com qualquer extensão
# NOTA: Não documentado Microsoft se extensões preservam dispositivo console
_CONSOLE_ALIASES = frozenset({"CONIN$", "CONOUT$"})

# Sobrescritos Unicode que Windows trata como dígitos
_SUPERSCRIPT_DIGITS = {"¹": "1", "²": "2", "³": "3"}


# =============================================================================
# EXCEÇÕES
# =============================================================================

class ValidationError(Exception):
    """Erro de validação semântica."""
    pass


# =============================================================================
# VALIDAÇÃO CENTRALIZADA DE item_id
# =============================================================================

def validate_item_id(value: str, field_name: str) -> str:
    """Valida identificador opaco do catálogo."""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} deve ser string")
    if not value or len(value) > 64:
        raise ValidationError(f"{field_name} deve ter 1-64 caracteres")
    if not _ITEM_ID_PATTERN.fullmatch(value):
        raise ValidationError(f"{field_name} deve conter apenas [a-z0-9-] e não iniciar/terminar com hífen")
    return value


# =============================================================================
# EXPANSÃO EXCLUSIVA DE %VAR%
# =============================================================================

def expand_percent_vars_only(path: str) -> str:
    """Expande APENAS variáveis no formato %VAR%. Rejeita $VAR e ${VAR}."""
    # Rejeitar apenas padrões de variável $VAR ou ${VAR} (não $ literal)
    # $VAR: cifrão seguido de letras/dígitos/_
    # ${VAR}: cifrão seguido de {, letras/dígitos/_, depois }
    if re.search(r"\$[A-Za-z_][A-Za-z0-9_]*", path) or re.search(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}", path):
        raise ValidationError("Variáveis no formato $VAR ou ${VAR} não são suportadas. Use apenas %VAR%.")

    def replace_var(match: re.Match) -> str:
        var_name = match.group(1)
        if not var_name:
            raise ValidationError("Variável de ambiente vazia (%%) não permitida")
        value = os.environ.get(var_name)
        if value is None:
            raise ValidationError(f"Variável de ambiente não definida: %{var_name}%")
        return value

    try:
        result = _PERCENT_VAR_PATTERN.sub(replace_var, path)
    except re.error as e:
        raise ValidationError(f"Erro na expansão de variáveis: {e}")

    # Verificar se sobrou algum % não fechado
    if "%" in result:
        raise ValidationError("Variável de ambiente malformada (%% não fechado)")

    return result


# =============================================================================
# VALIDAÇÃO DE CAMINHOS WINDOWS
# =============================================================================

def _split_windows_path(path: str) -> list[str]:
    """Divide caminho Windows em segmentos usando AMBOS separadores."""
    normalized = path.replace("/", "\\")
    # Remover drive letter e separador inicial (ex: "C:\")
    if len(normalized) >= 3 and normalized[1] == ":" and normalized[2] in ("\\", "/"):
        return normalized[3:].split("\\")
    return normalized.split("\\")


def _normalize_reserved_name(name: str) -> str:
    """Normaliza sobrescritos ¹²³ para dígitos ASCII para comparação."""
    result = []
    for ch in name:
        result.append(_SUPERSCRIPT_DIGITS.get(ch, ch))
    return "".join(result).upper()


def _has_reserved_name(path: str) -> bool:
    """Verifica nomes reservados Windows 10 + política Aether para aliases console."""
    segments = _split_windows_path(path)

    for seg in segments:
        if not seg:
            continue

        # Separar nome-base da PRIMEIRA extensão
        # Windows trata CON.log.exe como CON (nome-base antes do primeiro ponto)
        dot_idx = seg.find(".")
        if dot_idx >= 0:
            name_base = seg[:dot_idx]
        else:
            name_base = seg

        # Remover espaços trailing do nome-base (Windows ignora)
        name_base = name_base.rstrip(" ")

        # Normalizar sobrescritos
        name_base_norm = _normalize_reserved_name(name_base)

        # Verificar nomes reservados de arquivo
        if name_base_norm in _FILE_RESERVED_BASE:
            return True

        # Verificar aliases de console (política conservadora Aether)
        # CONIN$ e CONOUT$ são rejeitados mesmo com extensões
        if name_base_norm in _CONSOLE_ALIASES:
            return True

        # Verificar se o segmento completo (sem extensão) é CONIN$ ou CONOUT$ com sobrescritos
        # Ex: CONIN$.log -> name_base = "CONIN$" -> normalizado = "CONIN$"

    return False


def _classify_reserved_name(path: str) -> str:
    """Classifica categoria do nome reservado (apenas diagnósticos/testes)."""
    segments = _split_windows_path(path)

    for seg in segments:
        if not seg:
            continue

        dot_idx = seg.find(".")
        if dot_idx >= 0:
            name_base = seg[:dot_idx]
        else:
            name_base = seg

        name_base = name_base.rstrip(" ")
        name_base_norm = _normalize_reserved_name(name_base)

        if name_base_norm in _FILE_RESERVED_BASE:
            return "file"
        if name_base_norm in _CONSOLE_ALIASES:
            return "console"

    return "none"


def _has_ads(path: str) -> bool:
    """Detecta Alternate Data Streams (dois-pontos em segmentos após drive letter)."""
    if len(path) <= 3:
        return False
    # Verificar a partir do 4º caractere (após "C:\")
    rest = path[3:] if len(path) >= 3 and path[1] == ":" else path
    # ADS tem formato "arquivo:stream" - dois-pontos não pode ser o separador de drive
    for seg in rest.split("\\"):
        if ":" in seg:
            return True
    return False


def _has_invalid_chars(path: str) -> bool:
    """Verifica caracteres inválidos Windows e controle/NUL."""
    # Caracteres inválidos em segmentos: < > | " * ? e controle 0-31 + NUL
    invalid_chars = frozenset('<>|"*?') | frozenset(chr(i) for i in range(32))
    segments = _split_windows_path(path)
    for seg in segments:
        for ch in seg:
            if ch in invalid_chars:
                return True
    return False


def _has_trailing_space_or_dot(path: str) -> bool:
    """Verifica segmentos terminados em espaço ou ponto."""
    segments = _split_windows_path(path)
    for seg in segments:
        if seg.endswith(" ") or seg.endswith("."):
            return True
    return False


def _is_absolute_local_drive_path(path: str) -> bool:
    """Verifica se é caminho absoluto Windows LOCAL com letra de unidade ASCII."""
    if len(path) < 3:
        return False
    if not (path[0].isalpha() and path[0].isascii()):
        return False
    if path[1] != ":":
        return False
    if path[2] not in ("\\", "/"):
        return False
    return True


def validate_windows_path(raw_path: str, field_name: str, allow_empty: bool = False) -> str:
    """Valida e resolve caminho Windows LOCAL ABSOLUTO com letra de unidade ASCII.

    Retorna o caminho expandido e normalizado.
    """
    if not isinstance(raw_path, str):
        raise ValidationError(f"{field_name} deve ser string")

    if allow_empty and not raw_path:
        return ""

    if not raw_path:
        raise ValidationError(f"{field_name} não pode ser vazio")

    # Rejeitar device namespace (\\.\pipe, \\.\COM1) - DEVE vir antes de UNC
    if raw_path.startswith("\\\\.\\"):
        raise ValidationError(f"{field_name}: device namespaces não são permitidos")

    # Rejeitar extended-length (\\?\)
    if raw_path.startswith("\\\\?\\"):
        raise ValidationError(f"{field_name}: caminhos extended-length não são permitidos")

    # Rejeitar UNC (\\server\share)
    if raw_path.startswith("\\\\"):
        raise ValidationError(f"{field_name}: caminhos UNC não são permitidos")

    # Expandir APENAS %VAR% (sintaxe Windows cmd)
    try:
        expanded = expand_percent_vars_only(raw_path)
    except ValidationError:
        raise

    # Normalizar primeiro (resolver .., etc.) antes de validar segmentos
    normalized = ntpath.normpath(expanded)

    # Verificar se é caminho absoluto local com drive letter ASCII
    if not _is_absolute_local_drive_path(normalized):
        raise ValidationError(f"{field_name}: deve ser caminho absoluto local (ex: C:\\path)")

    # Rejeitar ADS
    if _has_ads(normalized):
        raise ValidationError(f"{field_name}: Alternate Data Streams não são permitidos")

    # Rejeitar chars inválidos
    if _has_invalid_chars(normalized):
        raise ValidationError(f"{field_name}: contém caracteres inválidos")

    # Rejeitar trailing space/dot
    if _has_trailing_space_or_dot(normalized):
        raise ValidationError(f"{field_name}: segmentos não podem terminar em espaço ou ponto")

    # Rejeitar nomes reservados (sem normalizar o caminho)
    if _has_reserved_name(normalized):
        raise ValidationError(f"{field_name}: contém nome reservado do Windows")

    # Normalizar apenas no final
    normalized = ntpath.normpath(expanded)

    return normalized


# =============================================================================
# VALIDAÇÃO DE allowed_args
# =============================================================================

def validate_allowed_args(allowed_args: tuple[str, ...]) -> None:
    """Valida allowed_args com limites definidos."""
    if not isinstance(allowed_args, tuple):
        raise ValidationError("allowed_args deve ser tupla")

    if len(allowed_args) > _MAX_ALLOWED_ARGS_COUNT:
        raise ValidationError(f"allowed_args: máximo {_MAX_ALLOWED_ARGS_COUNT} argumentos permitidos")

    total_len = 0
    seen = set()
    for arg in allowed_args:
        if not isinstance(arg, str):
            raise ValidationError("allowed_args: cada argumento deve ser string")
        if not arg:
            raise ValidationError("allowed_args: argumentos vazios não são permitidos")
        if len(arg) > _MAX_ALLOWED_ARG_LENGTH:
            raise ValidationError(f"allowed_args: argumento excede {_MAX_ALLOWED_ARG_LENGTH} caracteres")
        total_len += len(arg)
        if arg in seen:
            raise ValidationError("allowed_args: argumentos duplicados não são permitidos")
        seen.add(arg)
        # Rejeitar NUL e caracteres de controle
        for ch in arg:
            if ord(ch) < 32:  # Controle + NUL
                raise ValidationError("allowed_args: caracteres de controle não são permitidos")

    if total_len > _MAX_ALLOWED_ARGS_TOTAL_LENGTH:
        raise ValidationError(f"allowed_args: comprimento total excede {_MAX_ALLOWED_ARGS_TOTAL_LENGTH} caracteres")


# =============================================================================
# VALIDAÇÃO DE BOOL ESTrita
# =============================================================================

def validate_bool(value: Any) -> bool:
    """Valida booleano exato (rejeita strings, ints, None)."""
    if isinstance(value, bool):
        return value
    raise ValidationError("valor deve ser booleano")