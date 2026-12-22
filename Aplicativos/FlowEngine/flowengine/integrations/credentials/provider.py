from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


class CredentialsError(Exception):
    """Base exception for credentials errors."""

    pass


class MasterKeyNotConfigured(CredentialsError):
    """Raised when FLOWENGINE_CREDENTIALS_MASTER_KEY is not set."""

    def __init__(self) -> None:
        super().__init__(
            "Master key not configured. Set FLOWENGINE_CREDENTIALS_MASTER_KEY environment variable."
        )


class DecryptionError(CredentialsError):
    """Raised when decryption fails (wrong key, corrupted ciphertext, etc.)."""

    def __init__(self, message: str = "Decryption failed") -> None:
        super().__init__(message)


class KeyVersionMismatch(CredentialsError):
    """Raised when credential key version is incompatible."""

    def __init__(self, expected: int, found: int) -> None:
        super().__init__(
            f"Key version mismatch: expected {expected}, found {found}. "
            f"Rotate keys or re-encrypt credentials."
        )


class CredentialNotFound(CredentialsError):
    """Raised when a credential reference is not found."""

    def __init__(self, namespace: str, name: str) -> None:
        super().__init__(f"Credential not found: {namespace}/{name}")
        self.namespace = namespace
        self.name = name


@dataclass(frozen=True, slots=True)
class CredentialRef:
    """Reference to a stored credential."""

    namespace: str
    name: str
    version: Optional[str] = None  # for future key rotation support


@dataclass(frozen=True, slots=True)
class CredentialMetadata:
    """Credential metadata (without decrypted value)."""

    namespace: str
    name: str
    type: str
    key_version: int
    expires_at: Optional[str]
    metadata: dict[str, Any]
    created_at: str
    updated_at: str

    def __repr__(self) -> str:
        return f"CredentialMetadata(namespace={self.namespace}, name={self.name}, type={self.type})"

    def __str__(self) -> str:
        return self.__repr__()


@dataclass(frozen=True, slots=True)
class CredentialValue:
    """Decrypted credential value (never logged)."""

    type: str  # "bearer", "basic", "api_key", "oauth2", "custom"
    value: dict[str, Any]
    expires_at: Optional[str] = None  # ISO8601
    metadata: dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:
        return "[REDACTED]"

    def __str__(self) -> str:
        return "[REDACTED]"


class CredentialProvider(ABC):
    """Abstract base class for credential providers."""

    @abstractmethod
    def get(self, ref: CredentialRef) -> CredentialValue:
        """Retrieve and decrypt a credential by reference."""
        ...

    @abstractmethod
    def get_metadata(self, ref: CredentialRef) -> CredentialMetadata:
        """Retrieve credential metadata without decrypting the value."""
        ...

    @abstractmethod
    def list_available(self) -> list[CredentialRef]:
        """List all available credential references (without values)."""
        ...

    @abstractmethod
    def validate_ref(self, ref: CredentialRef) -> bool:
        """Check if a credential reference exists."""
        ...

    @abstractmethod
    def create(
        self,
        ref: CredentialRef,
        cred_type: str,
        value: dict[str, Any],
        *,
        expires_at: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Store a new credential (encrypts value)."""
        ...

    @abstractmethod
    def update(
        self,
        ref: CredentialRef,
        value: dict[str, Any],
        *,
        expires_at: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Update an existing credential's value."""
        ...

    @abstractmethod
    def delete(self, ref: CredentialRef) -> bool:
        """Delete a credential. Returns True if deleted, False if not found."""
        ...

    @abstractmethod
    def rotate_kek(self) -> int:
        """
        Rotate the KEK by creating a new version encrypted with the CURRENT master key.

        Generates a new random KEK. Existing credentials are NOT re-encrypted.

        Returns the new key version.
        """
        ...

    @abstractmethod
    def migrate_master_key(self, new_master_key: str) -> None:
        """
        Migrate all KEKs to a new master key.

        Re-wraps ALL existing KEKs with the new master key.
        DEKs and credential values remain UNCHANGED.

        After migration, a provider with the new master key can access ALL credentials.
        """
        ...

    @abstractmethod
    def rotate_key(self, new_master_key: str) -> int:
        """
        @deprecated Use migrate_master_key() for master key migration or rotate_kek() for KEK rotation.

        Performs a full master key migration and returns the highest key version.
        """
        ...