from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from flowengine.integrations.credentials.provider import (
    CredentialProvider,
    CredentialRef,
    CredentialValue,
    CredentialMetadata,
    CredentialNotFound,
    DecryptionError,
    KeyVersionMismatch,
    MasterKeyNotConfigured,
)

# Scrypt parameters (OWASP recommended for password hashing)
# Production defaults (RFC 7914 / OWASP recommended)
_SCRYPT_N_DEFAULT = 32768
_SCRYPT_R_DEFAULT = 8
_SCRYPT_P_DEFAULT = 1

SCRYPT_DKLEN = 32  # derived key length (256 bits for AES-256)

# Default production values (used when env vars not set)
SCRYPT_N = _SCRYPT_N_DEFAULT
SCRYPT_R = _SCRYPT_R_DEFAULT
SCRYPT_P = _SCRYPT_P_DEFAULT

# Track if Scrypt warnings have been emitted (once per process)
_SCRYPT_WARNINGS_EMITTED = False


class _Environment:
    """Runtime environment identification."""
    PRODUCTION = "production"
    TEST = "test"
    DEVELOPMENT = "development"
    
    _value: str | None = None
    
    @classmethod
    def get(cls) -> str:
        """Get the current environment (cached)."""
        if cls._value is None:
            cls._value = os.environ.get("FLOWENGINE_ENV", cls.PRODUCTION).lower()
        return cls._value
    
    @classmethod
    def is_production(cls) -> bool:
        return cls.get() == cls.PRODUCTION
    
    @classmethod
    def is_test(cls) -> bool:
        return cls.get() == cls.TEST
    
    @classmethod
    def is_development(cls) -> bool:
        return cls.get() == cls.DEVELOPMENT
    
    @classmethod
    def allows_test_mode(cls) -> bool:
        """Check if test mode (reduced Scrypt params) is allowed."""
        return cls.is_test() or cls.is_development()
    
    @classmethod
    def reset(cls) -> None:
        """Reset cached value (for testing)."""
        cls._value = None


def _is_test_mode() -> bool:
    """Check if test mode is enabled (reads env var at call time).
    
    Test mode allows reduced Scrypt parameters with warnings.
    Only permitted in test or development environments.
    In production, this always returns False and setting the env var is an error.
    """
    if _Environment.is_production():
        # In production, test mode is explicitly forbidden
        if os.environ.get("FLOWENGINE_CREDENTIALS_TEST_MODE") == "1":
            raise ValueError(
                "FLOWENGINE_CREDENTIALS_TEST_MODE=1 is not allowed in production. "
                "Set FLOWENGINE_ENV=test for testing environments."
            )
        return False
    # In test/development, check the test mode flag
    return os.environ.get("FLOWENGINE_CREDENTIALS_TEST_MODE") == "1"

# AES-GCM parameters
AESGCM_KEY_SIZE = 32  # 256 bits
AESGCM_NONCE_SIZE = 12  # 96 bits (recommended for GCM)


def _parse_positive_int(name: str, value: str, default: int, min_val: int = 1) -> int:
    """Parse positive integer from env var with validation."""
    try:
        parsed = int(value)
        if parsed < min_val:
            raise ValueError(f"{name} must be >= {min_val}, got {parsed}")
        return parsed
    except ValueError as e:
        if "must be >=" in str(e):
            raise
        raise ValueError(f"{name} must be a positive integer, got '{value}'") from e


def _validate_scrypt_params(n: int, r: int, p: int, *, allow_reduced: bool) -> None:
    """Validate Scrypt parameters.
    
    Args:
        n: CPU/memory cost parameter
        r: Block size parameter
        p: Parallelization parameter
        allow_reduced: If True (test mode), allow values below defaults with warning.
                      If False (production), reject any non-default values.
    """
    global _SCRYPT_WARNINGS_EMITTED
    
    # N validation
    if n <= 1:
        raise ValueError("SCRYPT_N must be > 1")
    if n & (n - 1) != 0:
        raise ValueError("SCRYPT_N must be a power of 2")
    if n >= (1 << 64):
        raise ValueError("SCRYPT_N must be < 2^64")
    if n < _SCRYPT_N_DEFAULT and not allow_reduced:
        raise ValueError(
            f"SCRYPT_N={n} is below production default ({_SCRYPT_N_DEFAULT}). "
            f"Set FLOWENGINE_CREDENTIALS_TEST_MODE=1 to allow reduced parameters for testing."
        )
    if n < _SCRYPT_N_DEFAULT and allow_reduced and not _SCRYPT_WARNINGS_EMITTED:
        import warnings
        warnings.warn(
            f"SCRYPT_N={n} is below production default ({_SCRYPT_N_DEFAULT}). "
            f"This reduces security and should ONLY be used for testing.",
            UserWarning,
            stacklevel=3,
        )

    # R validation
    if r < 1:
        raise ValueError("SCRYPT_R must be >= 1")
    if r > 65535:
        raise ValueError("SCRYPT_R must be <= 65535")
    if r != _SCRYPT_R_DEFAULT and not allow_reduced:
        raise ValueError(
            f"SCRYPT_R={r} differs from production default ({_SCRYPT_R_DEFAULT}). "
            f"Set FLOWENGINE_CREDENTIALS_TEST_MODE=1 to allow non-default parameters for testing."
        )
    if r != _SCRYPT_R_DEFAULT and allow_reduced and not _SCRYPT_WARNINGS_EMITTED:
        import warnings
        warnings.warn(
            f"SCRYPT_R={r} differs from production default ({_SCRYPT_R_DEFAULT}). "
            f"This should ONLY be used for testing.",
            UserWarning,
            stacklevel=3,
        )

    # P validation
    if p < 1:
        raise ValueError("SCRYPT_P must be >= 1")
    if p > 65535:
        raise ValueError("SCRYPT_P must be <= 65535")
    if p != _SCRYPT_P_DEFAULT and not allow_reduced:
        raise ValueError(
            f"SCRYPT_P={p} differs from production default ({_SCRYPT_P_DEFAULT}). "
            f"Set FLOWENGINE_CREDENTIALS_TEST_MODE=1 to allow non-default parameters for testing."
        )
    if p != _SCRYPT_P_DEFAULT and allow_reduced and not _SCRYPT_WARNINGS_EMITTED:
        import warnings
        warnings.warn(
            f"SCRYPT_P={p} differs from production default ({_SCRYPT_P_DEFAULT}). "
            f"This should ONLY be used for testing.",
            UserWarning,
            stacklevel=3,
        )
    
    if allow_reduced and (n < _SCRYPT_N_DEFAULT or r != _SCRYPT_R_DEFAULT or p != _SCRYPT_P_DEFAULT):
        _SCRYPT_WARNINGS_EMITTED = True


def _get_scrypt_params() -> tuple[int, int, int, str]:
    """Get validated Scrypt parameters based on runtime environment.

    Environment behavior (controlled by FLOWENGINE_ENV):
    
    PRODUCTION (default):
      - FLOWENGINE_CREDENTIALS_TEST_MODE=1 is REJECTED
      - FLOWENGINE_SCRYPT_* env vars are IGNORED; production defaults used
      - If SCRYPT_* env vars set with non-default values, ValueError raised
    
    TEST:
      - FLOWENGINE_CREDENTIALS_TEST_MODE=1 is ALLOWED (and implied)
      - SCRYPT_* env vars can override defaults with reduced parameters
      - Warnings emitted for non-production values
    
    DEVELOPMENT:
      - FLOWENGINE_CREDENTIALS_TEST_MODE=1 is ALLOWED
      - SCRYPT_* env vars can override defaults with reduced parameters
      - Warnings emitted for non-production values

    Returns (N, R, P, KDF_PARAMS_JSON).
    """
    raw_n = os.environ.get("FLOWENGINE_SCRYPT_N")
    raw_r = os.environ.get("FLOWENGINE_SCRYPT_R")
    raw_p = os.environ.get("FLOWENGINE_SCRYPT_P")

    # Check if test mode (reduced params) is allowed in current environment
    test_mode_allowed = _Environment.allows_test_mode()
    test_mode_enabled = _is_test_mode()  # This also validates production rejection

    # In production or when test mode not enabled: use production defaults
    if not test_mode_enabled:
        if raw_n is not None or raw_r is not None or raw_p is not None:
            # Env vars set but test mode not enabled - validate they match defaults exactly
            n = _parse_positive_int("FLOWENGINE_SCRYPT_N", raw_n or str(_SCRYPT_N_DEFAULT), _SCRYPT_N_DEFAULT, 2) if raw_n else _SCRYPT_N_DEFAULT
            r = _parse_positive_int("FLOWENGINE_SCRYPT_R", raw_r or str(_SCRYPT_R_DEFAULT), _SCRYPT_R_DEFAULT) if raw_r else _SCRYPT_R_DEFAULT
            p = _parse_positive_int("FLOWENGINE_SCRYPT_P", raw_p or str(_SCRYPT_P_DEFAULT), _SCRYPT_P_DEFAULT) if raw_p else _SCRYPT_P_DEFAULT
            _validate_scrypt_params(n, r, p, allow_reduced=False)
        n, r, p = _SCRYPT_N_DEFAULT, _SCRYPT_R_DEFAULT, _SCRYPT_P_DEFAULT
    else:
        # Test mode enabled (only possible in test/development environments)
        # Allow overrides with validation
        if raw_n is not None:
            n = _parse_positive_int("FLOWENGINE_SCRYPT_N", raw_n, _SCRYPT_N_DEFAULT, 2)
        else:
            n = _SCRYPT_N_DEFAULT
        if raw_r is not None:
            r = _parse_positive_int("FLOWENGINE_SCRYPT_R", raw_r, _SCRYPT_R_DEFAULT)
        else:
            r = _SCRYPT_R_DEFAULT
        if raw_p is not None:
            p = _parse_positive_int("FLOWENGINE_SCRYPT_P", raw_p, _SCRYPT_P_DEFAULT)
        else:
            p = _SCRYPT_P_DEFAULT
        _validate_scrypt_params(n, r, p, allow_reduced=True)

    kdf_params_json = json.dumps(
        {"algorithm": "scrypt", "n": n, "r": r, "p": p},
        separators=(",", ":"),
    )
    return n, r, p, kdf_params_json


def _get_kdf_params_json() -> str:
    """Get KDF params JSON for storage (uses current env var values)."""
    _, _, _, kdf_params_json = _get_scrypt_params()
    return kdf_params_json


def _make_aad(*parts: str) -> bytes:
    """Create Additional Authenticated Data from string parts.
    
    Uses a delimiter that cannot appear in the parts (namespace/name are validated
    to only contain alphanumeric, underscore, hyphen).
    """
    return "|".join(parts).encode("utf-8")


def _derive_wrapping_key(master_key: str, salt: bytes, n: int | None = None, r: int | None = None, p: int | None = None) -> bytes:
    """Derive wrapping key from master key using Scrypt.

    This key is used to encrypt/decrypt the KEK (Key Encryption Key).
    
    If n, r, p are provided, use them (for historical key decryption).
    Otherwise, use current runtime parameters.
    """
    if n is None or r is None or p is None:
        n, r, p, _ = _get_scrypt_params()
    return hashlib.scrypt(
        master_key.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=SCRYPT_DKLEN,
    )


def _encrypt_aesgcm(key: bytes, plaintext: bytes, nonce: bytes, aad: bytes | None = None) -> bytes:
    """Encrypt plaintext with AES-256-GCM."""
    aesgcm = AESGCM(key)
    return aesgcm.encrypt(nonce, plaintext, aad)


def _decrypt_aesgcm(key: bytes, ciphertext: bytes, nonce: bytes, aad: bytes | None = None) -> bytes:
    """Decrypt ciphertext with AES-256-GCM."""
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ciphertext, aad)


class SQLiteCredentialProvider(CredentialProvider):
    """
    SQLite-backed credential provider with AES-256-GCM encryption.

    Encryption hierarchy:
    - Master Key (from env FLOWENGINE_CREDENTIALS_MASTER_KEY) + salt -> KDF (Scrypt) -> Wrapping Key
    - Wrapping Key encrypts KEK (Key Encryption Key) per key version
    - KEK encrypts DEK (Data Encryption Key) per credential
    - DEK encrypts the actual credential value
    - Nonces are unique per encryption operation
    - Key versioning allows rotation of KEK
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        lock: threading.RLock,
        master_key: Optional[str] = None,
    ) -> None:
        self._db = connection
        self._lock = lock
        self._master_key = master_key or os.environ.get("FLOWENGINE_CREDENTIALS_MASTER_KEY")
        if not self._master_key:
            raise MasterKeyNotConfigured()

        # Ensure we have an active KEK
        self._ensure_active_kek()

    def _ensure_active_kek(self) -> None:
        """Ensure there's an active KEK in credential_keys table."""
        with self._lock:
            row = self._db.execute(
                "SELECT key_id, kek_encrypted, kek_nonce, kdf_salt, kdf_params "
                "FROM credential_keys WHERE is_active = 1"
            ).fetchone()

        if row is None:
            # Create initial KEK
            self._create_initial_kek()
        else:
            # Verify we can decrypt the KEK
            self._verify_kek(row)

    def _create_initial_kek(self) -> None:
        """Create the initial KEK encrypted with wrapping key."""
        salt = secrets.token_bytes(16)
        wrapping_key = _derive_wrapping_key(self._master_key, salt)

        # Generate random KEK
        kek = secrets.token_bytes(AESGCM_KEY_SIZE)

        # Encrypt KEK with wrapping key (AAD binds to key_version=1)
        kek_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)
        kek_aad = _make_aad("kek", "1")
        kek_encrypted = _encrypt_aesgcm(wrapping_key, kek, kek_nonce, kek_aad)

        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        _, _, _, kdf_params_json = _get_scrypt_params()

        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                self._db.execute(
                    "INSERT INTO credential_keys "
                    "(key_id, kek_encrypted, kek_nonce, kdf_salt, kdf_params, is_active, created_at) "
                    "VALUES (?, ?, ?, ?, ?, 1, ?)",
                    (
                        1,
                        base64.b64encode(kek_encrypted).decode(),
                        base64.b64encode(kek_nonce).decode(),
                        base64.b64encode(salt).decode(),
                        kdf_params_json,
                        timestamp,
                    ),
                )
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise

    def _verify_kek(self, row: sqlite3.Row) -> None:
        """Verify we can decrypt the active KEK with current master key."""
        salt = base64.b64decode(row["kdf_salt"])
        kdf_params = json.loads(row["kdf_params"])
        n, r, p = kdf_params["n"], kdf_params["r"], kdf_params["p"]
        wrapping_key = _derive_wrapping_key(self._master_key, salt, n, r, p)
        kek_encrypted = base64.b64decode(row["kek_encrypted"])
        kek_nonce = base64.b64decode(row["kek_nonce"])
        key_id = row["key_id"]
        kek_aad = _make_aad("kek", str(key_id))

        try:
            _decrypt_aesgcm(wrapping_key, kek_encrypted, kek_nonce, kek_aad)
        except Exception as e:
            raise DecryptionError(
                f"Cannot decrypt active KEK (key_id={key_id}). "
                f"Master key may not match the key used to encrypt this KEK. "
                f"Ensure FLOWENGINE_CREDENTIALS_MASTER_KEY matches the active key version."
            ) from e

    def _get_active_kek(self) -> tuple[int, bytes]:
        """Get the active KEK version and decrypted KEK bytes."""
        with self._lock:
            row = self._db.execute(
                "SELECT key_id, kek_encrypted, kek_nonce, kdf_salt, kdf_params "
                "FROM credential_keys WHERE is_active = 1"
            ).fetchone()

        if row is None:
            raise DecryptionError("No active KEK found")

        salt = base64.b64decode(row["kdf_salt"])
        kdf_params = json.loads(row["kdf_params"])
        n, r, p = kdf_params["n"], kdf_params["r"], kdf_params["p"]
        wrapping_key = _derive_wrapping_key(self._master_key, salt, n, r, p)
        kek_encrypted = base64.b64decode(row["kek_encrypted"])
        kek_nonce = base64.b64decode(row["kek_nonce"])
        key_id = row["key_id"]
        kek_aad = _make_aad("kek", str(key_id))

        try:
            kek = _decrypt_aesgcm(wrapping_key, kek_encrypted, kek_nonce, kek_aad)
        except Exception as e:
            raise DecryptionError("Failed to decrypt active KEK") from e

        return row["key_id"], kek

    def _get_kek_by_version(self, key_version: int) -> bytes:
        """Get a specific KEK version (for decrypting old credentials)."""
        with self._lock:
            row = self._db.execute(
                "SELECT kek_encrypted, kek_nonce, kdf_salt, kdf_params "
                "FROM credential_keys WHERE key_id = ?",
                (key_version,),
            ).fetchone()

        if row is None:
            raise KeyVersionMismatch(expected=key_version, found=0)

        salt = base64.b64decode(row["kdf_salt"])
        kdf_params = json.loads(row["kdf_params"])
        n, r, p = kdf_params["n"], kdf_params["r"], kdf_params["p"]
        wrapping_key = _derive_wrapping_key(self._master_key, salt, n, r, p)
        kek_encrypted = base64.b64decode(row["kek_encrypted"])
        kek_nonce = base64.b64decode(row["kek_nonce"])
        kek_aad = _make_aad("kek", str(key_version))

        try:
            return _decrypt_aesgcm(wrapping_key, kek_encrypted, kek_nonce, kek_aad)
        except Exception as e:
            raise DecryptionError(f"Failed to decrypt KEK version {key_version}") from e

    def get(self, ref: CredentialRef) -> CredentialValue:
        with self._lock:
            row = self._db.execute(
                "SELECT namespace, name, type, dek_encrypted, dek_nonce, "
                "value_encrypted, value_nonce, key_version, expires_at, metadata "
                "FROM credentials WHERE namespace = ? AND name = ?",
                (ref.namespace, ref.name),
            ).fetchone()

        if row is None:
            raise CredentialNotFound(ref.namespace, ref.name)

        # Get the KEK for this credential's key version
        kek = self._get_kek_by_version(row["key_version"])

        # Decrypt DEK (AAD binds to credential identity + key_version)
        dek_encrypted = base64.b64decode(row["dek_encrypted"])
        dek_nonce = base64.b64decode(row["dek_nonce"])
        dek_aad = _make_aad("dek", ref.namespace, ref.name, str(row["key_version"]))

        try:
            dek = _decrypt_aesgcm(kek, dek_encrypted, dek_nonce, dek_aad)
        except Exception as e:
            raise DecryptionError("Failed to decrypt DEK") from e

        # Decrypt value (AAD binds to credential identity + key_version)
        value_encrypted = base64.b64decode(row["value_encrypted"])
        value_nonce = base64.b64decode(row["value_nonce"])
        value_aad = _make_aad("value", ref.namespace, ref.name, str(row["key_version"]))

        try:
            value_json = _decrypt_aesgcm(dek, value_encrypted, value_nonce, value_aad)
        except Exception as e:
            raise DecryptionError("Failed to decrypt credential value") from e

        value = json.loads(value_json.decode())

        metadata = {}
        if row["metadata"]:
            metadata = json.loads(row["metadata"])

        return CredentialValue(
            type=row["type"],
            value=value,
            expires_at=row["expires_at"],
            metadata=metadata,
        )

    def get_metadata(self, ref: CredentialRef) -> CredentialMetadata:
        """Retrieve credential metadata without decrypting the value."""
        with self._lock:
            row = self._db.execute(
                "SELECT namespace, name, type, key_version, expires_at, metadata, created_at, updated_at "
                "FROM credentials WHERE namespace = ? AND name = ?",
                (ref.namespace, ref.name),
            ).fetchone()

        if row is None:
            raise CredentialNotFound(ref.namespace, ref.name)

        metadata = {}
        if row["metadata"]:
            metadata = json.loads(row["metadata"])

        return CredentialMetadata(
            namespace=row["namespace"],
            name=row["name"],
            type=row["type"],
            key_version=row["key_version"],
            expires_at=row["expires_at"],
            metadata=metadata,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_available(self) -> list[CredentialRef]:
        with self._lock:
            rows = self._db.execute(
                "SELECT namespace, name FROM credentials ORDER BY namespace, name"
            ).fetchall()

        return [CredentialRef(namespace=r["namespace"], name=r["name"]) for r in rows]

    def validate_ref(self, ref: CredentialRef) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM credentials WHERE namespace = ? AND name = ?",
                (ref.namespace, ref.name),
            ).fetchone()
        return row is not None

    def create(
        self,
        ref: CredentialRef,
        cred_type: str,
        value: dict[str, Any],
        *,
        expires_at: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        key_version, kek = self._get_active_kek()

        # Generate DEK for this credential
        dek = secrets.token_bytes(AESGCM_KEY_SIZE)
        dek_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)

        # Encrypt DEK with KEK (AAD binds to credential identity + key_version)
        kek_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)
        dek_aad = _make_aad("dek", ref.namespace, ref.name, str(key_version))
        dek_encrypted = _encrypt_aesgcm(kek, dek, kek_nonce, dek_aad)

        # Encrypt value with DEK (AAD binds to credential identity + key_version)
        value_json = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
        value_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)
        value_aad = _make_aad("value", ref.namespace, ref.name, str(key_version))
        value_encrypted = _encrypt_aesgcm(dek, value_json, value_nonce, value_aad)

        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        metadata_json = json.dumps(metadata or {}, separators=(",", ":"))
        credential_id = f"{ref.namespace}/{ref.name}"

        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                self._db.execute(
                    "INSERT INTO credentials "
                    "(id, namespace, name, type, dek_encrypted, dek_nonce, "
                    "value_encrypted, value_nonce, key_version, expires_at, metadata, "
                    "created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        credential_id,
                        ref.namespace,
                        ref.name,
                        cred_type,
                        base64.b64encode(dek_encrypted).decode(),
                        base64.b64encode(kek_nonce).decode(),  # nonce used to encrypt DEK with KEK
                        base64.b64encode(value_encrypted).decode(),
                        base64.b64encode(value_nonce).decode(),  # nonce used to encrypt value with DEK
                        key_version,
                        expires_at,
                        metadata_json,
                        timestamp,
                        timestamp,
                    ),
                )
                self._db.commit()
            except sqlite3.IntegrityError:
                self._db.rollback()
                raise ValueError(f"Credential already exists: {credential_id}")
            except Exception:
                self._db.rollback()
                raise

    def update(
        self,
        ref: CredentialRef,
        value: dict[str, Any],
        *,
        expires_at: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        # First check if credential exists and get its key_version
        with self._lock:
            row = self._db.execute(
                "SELECT key_version, metadata FROM credentials WHERE namespace = ? AND name = ?",
                (ref.namespace, ref.name),
            ).fetchone()

        if row is None:
            raise CredentialNotFound(ref.namespace, ref.name)

        key_version = row["key_version"]
        existing_metadata = json.loads(row["metadata"]) if row["metadata"] else {}

        # Merge metadata
        merged_metadata = {**existing_metadata, **(metadata or {})}

        # Get KEK for this version (may be old version)
        kek = self._get_kek_by_version(key_version)

        # Generate new DEK for this update (key rotation per credential)
        dek = secrets.token_bytes(AESGCM_KEY_SIZE)
        dek_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)

        # Encrypt DEK with KEK (AAD binds to credential identity + key_version)
        kek_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)
        dek_aad = _make_aad("dek", ref.namespace, ref.name, str(key_version))
        dek_encrypted = _encrypt_aesgcm(kek, dek, kek_nonce, dek_aad)

        # Encrypt value with new DEK (AAD binds to credential identity + key_version)
        value_json = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
        value_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)
        value_aad = _make_aad("value", ref.namespace, ref.name, str(key_version))
        value_encrypted = _encrypt_aesgcm(dek, value_json, value_nonce, value_aad)

        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        metadata_json = json.dumps(merged_metadata, separators=(",", ":"))

        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                self._db.execute(
                    "UPDATE credentials SET "
                    "dek_encrypted = ?, dek_nonce = ?, "
                    "value_encrypted = ?, value_nonce = ?, "
                    "expires_at = ?, metadata = ?, updated_at = ? "
                    "WHERE namespace = ? AND name = ?",
                    (
                        base64.b64encode(dek_encrypted).decode(),
                        base64.b64encode(kek_nonce).decode(),  # nonce used to encrypt DEK with KEK
                        base64.b64encode(value_encrypted).decode(),
                        base64.b64encode(value_nonce).decode(),  # nonce used to encrypt value with DEK
                        expires_at,
                        metadata_json,
                        timestamp,
                        ref.namespace,
                        ref.name,
                    ),
                )
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise

    def delete(self, ref: CredentialRef) -> bool:
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                result = self._db.execute(
                    "DELETE FROM credentials WHERE namespace = ? AND name = ?",
                    (ref.namespace, ref.name),
                )
                self._db.commit()
                return result.rowcount > 0
            except Exception:
                self._db.rollback()
                raise

    def rotate_kek(self) -> int:
        """
        Rotate the KEK by creating a new version encrypted with the CURRENT master key.

        This generates a new random KEK and encrypts it with the current master key.
        Existing credentials are NOT re-encrypted. They will be re-encrypted
        lazily on next update (or via a separate migration job).

        Returns the new key version.
        """
        # Get next key_id first (needed for AAD)
        with self._lock:
            row = self._db.execute("SELECT COALESCE(MAX(key_id), 0) + 1 FROM credential_keys").fetchone()
        new_key_id = row[0] if row else 1

        # Derive wrapping key with CURRENT master key
        salt = secrets.token_bytes(16)
        wrapping_key = _derive_wrapping_key(self._master_key, salt)

        # Generate new KEK
        new_kek = secrets.token_bytes(AESGCM_KEY_SIZE)

        # Encrypt KEK with current wrapping key (AAD binds to new key_version)
        kek_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)
        kek_aad = _make_aad("kek", str(new_key_id))
        kek_encrypted = _encrypt_aesgcm(wrapping_key, new_kek, kek_nonce, kek_aad)

        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        _, _, _, kdf_params_json = _get_scrypt_params()

        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                # Deactivate old keys
                self._db.execute("UPDATE credential_keys SET is_active = 0")

                # Insert new active key
                self._db.execute(
                    "INSERT INTO credential_keys "
                    "(key_id, kek_encrypted, kek_nonce, kdf_salt, kdf_params, is_active, created_at, rotated_at) "
                    "VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                    (
                        new_key_id,
                        base64.b64encode(kek_encrypted).decode(),
                        base64.b64encode(kek_nonce).decode(),
                        base64.b64encode(salt).decode(),
                        kdf_params_json,
                        timestamp,
                        timestamp,
                    ),
                )
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise

        return new_key_id

    def migrate_master_key(self, new_master_key: str) -> None:
        """
        Migrate all KEKs to a new master key.

        This re-wraps ALL existing KEKs with the new master key:
        1. Decrypt each KEK with the OLD master key (using historical kdf_params)
        2. Re-encrypt each KEK with the NEW master key (new salt, current kdf_params)
        3. Update all key versions in a single atomic transaction
        4. DEKs and credential values remain UNCHANGED (same KEKs, new wrapping)

        After migration, a new provider initialized with the new master key
        can access ALL credentials (old and new).

        The old master key is NEVER stored in the database.
        """
        # Fetch all key versions with their encrypted KEKs and historical params
        with self._lock:
            rows = self._db.execute(
                "SELECT key_id, kek_encrypted, kek_nonce, kdf_salt, kdf_params "
                "FROM credential_keys ORDER BY key_id"
            ).fetchall()

        if not rows:
            raise DecryptionError("No key versions found to migrate")

        # Decrypt all KEKs with OLD master key using their historical params
        old_keks: dict[int, bytes] = {}
        for row in rows:
            key_id = row["key_id"]
            salt = base64.b64decode(row["kdf_salt"])
            kdf_params = json.loads(row["kdf_params"])
            n, r, p = kdf_params["n"], kdf_params["r"], kdf_params["p"]
            wrapping_key = _derive_wrapping_key(self._master_key, salt, n, r, p)
            kek_encrypted = base64.b64decode(row["kek_encrypted"])
            kek_nonce = base64.b64decode(row["kek_nonce"])
            kek_aad = _make_aad("kek", str(key_id))

            try:
                kek = _decrypt_aesgcm(wrapping_key, kek_encrypted, kek_nonce, kek_aad)
            except Exception as e:
                raise DecryptionError(f"Failed to decrypt KEK version {key_id} with old master key") from e

            old_keks[key_id] = kek

        # Prepare new wrapped KEKs with NEW master key
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        _, _, _, new_kdf_params_json = _get_scrypt_params()

        new_key_data = []
        for key_id, kek in old_keks.items():
            # New salt for each key version
            new_salt = secrets.token_bytes(16)
            new_wrapping_key = _derive_wrapping_key(new_master_key, new_salt)
            new_kek_nonce = secrets.token_bytes(AESGCM_NONCE_SIZE)
            new_kek_aad = _make_aad("kek", str(key_id))
            new_kek_encrypted = _encrypt_aesgcm(new_wrapping_key, kek, new_kek_nonce, new_kek_aad)

            new_key_data.append((
                key_id,
                base64.b64encode(new_kek_encrypted).decode(),
                base64.b64encode(new_kek_nonce).decode(),
                base64.b64encode(new_salt).decode(),
                new_kdf_params_json,
                timestamp,
            ))

        # Atomic update: replace all KEK wrappings in single transaction
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                for (key_id, kek_enc, kek_nonce, salt_b64, kdf_params_json, ts) in new_key_data:
                    self._db.execute(
                        "UPDATE credential_keys SET "
                        "kek_encrypted = ?, kek_nonce = ?, kdf_salt = ?, kdf_params = ?, rotated_at = ? "
                        "WHERE key_id = ?",
                        (kek_enc, kek_nonce, salt_b64, kdf_params_json, ts, key_id),
                    )
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise

    # Backward compatibility alias
    def rotate_key(self, new_master_key: str) -> int:
        """
        @deprecated Use migrate_master_key() for master key migration or rotate_kek() for KEK rotation.
        
        This method now performs a full master key migration (re-wrapping all KEKs)
        and returns the highest key version.
        """
        self.migrate_master_key(new_master_key)
        with self._lock:
            row = self._db.execute("SELECT MAX(key_id) FROM credential_keys").fetchone()
        return row[0] if row and row[0] else 1