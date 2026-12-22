from __future__ import annotations

from flowengine.config import Settings
from flowengine.integrations.credentials.provider import (
    CredentialProvider,
    CredentialRef,
    CredentialValue,
    CredentialsError,
    MasterKeyNotConfigured,
    DecryptionError,
    KeyVersionMismatch,
    CredentialNotFound,
)
from flowengine.integrations.credentials.sqlite_provider import SQLiteCredentialProvider
from flowengine.integrations.credentials.env_provider import EnvCredentialProvider

__all__ = [
    "CredentialProvider",
    "CredentialRef",
    "CredentialValue",
    "CredentialsError",
    "MasterKeyNotConfigured",
    "DecryptionError",
    "KeyVersionMismatch",
    "CredentialNotFound",
    "SQLiteCredentialProvider",
    "EnvCredentialProvider",
    "get_credential_provider",
]


def get_credential_provider(
    settings: Settings,
    db_connection: "sqlite3.Connection | None" = None,
    db_lock: "threading.RLock | None" = None,
) -> CredentialProvider:
    """
    Factory function to get the configured credential provider.

    Args:
        settings: Application settings
        db_connection: SQLite connection (required for SQLiteCredentialProvider)
        db_lock: Thread lock for database access (required for SQLiteCredentialProvider)

    Returns:
        CredentialProvider instance

    Raises:
        MasterKeyNotConfigured: If SQLite provider is selected but master key is not set
        ValueError: If invalid provider configuration
    """
    import threading
    import sqlite3

    # Check if master key is configured
    master_key = settings.credentials.master_key if hasattr(settings, "credentials") else None
    if master_key is None:
        import os
        master_key = os.environ.get("FLOWENGINE_CREDENTIALS_MASTER_KEY")

    provider_type = getattr(settings, "credentials_provider", "sqlite")

    if provider_type == "env" or (provider_type == "sqlite" and not master_key):
        # Fallback to env provider if no master key or explicitly requested
        return EnvCredentialProvider()

    if provider_type == "sqlite":
        if db_connection is None or db_lock is None:
            raise ValueError("SQLiteCredentialProvider requires db_connection and db_lock")
        return SQLiteCredentialProvider(db_connection, db_lock, master_key)

    raise ValueError(f"Unknown credential provider type: {provider_type}")