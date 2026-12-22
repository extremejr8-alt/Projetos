from __future__ import annotations

import os
from typing import Any, Optional

from flowengine.integrations.credentials.provider import (
    CredentialProvider,
    CredentialRef,
    CredentialValue,
    CredentialMetadata,
    CredentialNotFound,
)


class EnvCredentialProvider(CredentialProvider):
    """
    Credential provider that reads from environment variables.

    Expected format: FLOWENGINE_CRED_<NAMESPACE>_<NAME>_<FIELD>=value
    Or JSON: FLOWENGINE_CRED_<NAMESPACE>_<NAME>={"type": "...", "value": {...}}

    This provider does NOT encrypt values - it's intended for development/testing
    or environments with external secret management (e.g., Kubernetes secrets mounted as env vars).
    """

    PREFIX = "FLOWENGINE_CRED_"

    def __init__(self) -> None:
        self._cache: dict[str, CredentialValue] = {}
        self._load_from_env()

    def _load_from_env(self) -> None:
        """Load all credentials from environment variables."""
        for key, value in os.environ.items():
            if not key.startswith(self.PREFIX):
                continue

            # Parse: FLOWENGINE_CRED_<NAMESPACE>_<NAME>[_<FIELD>]
            suffix = key[len(self.PREFIX) :]
            parts = suffix.split("_", 2)

            if len(parts) < 2:
                continue

            namespace, name = parts[0].lower(), parts[1].lower()
            ref = CredentialRef(namespace=namespace, name=name)

            if len(parts) == 2:
                # Full JSON value: FLOWENGINE_CRED_ns_name={"type": "bearer", "value": {"token": "..."}}
                try:
                    parsed = json.loads(value)
                    self._cache[f"{namespace}/{name}"] = CredentialValue(
                        type=parsed.get("type", "custom"),
                        value=parsed.get("value", {}),
                        expires_at=parsed.get("expires_at"),
                        metadata=parsed.get("metadata", {}),
                    )
                except json.JSONDecodeError:
                    # Invalid JSON, skip
                    pass
            elif len(parts) == 3:
                # Individual fields: FLOWENGINE_CRED_ns_name_type=bearer
                # We'd need to collect all fields for a credential, which is complex
                # For simplicity, only support JSON format
                pass

    def get(self, ref: CredentialRef) -> CredentialValue:
        key = f"{ref.namespace}/{ref.name}"
        if key not in self._cache:
            raise CredentialNotFound(ref.namespace, ref.name)
        return self._cache[key]

    def get_metadata(self, ref: CredentialRef) -> CredentialMetadata:
        key = f"{ref.namespace}/{ref.name}"
        if key not in self._cache:
            raise CredentialNotFound(ref.namespace, ref.name)
        cred = self._cache[key]
        return CredentialMetadata(
            namespace=ref.namespace,
            name=ref.name,
            type=cred.type,
            key_version=1,
            expires_at=cred.expires_at,
            metadata=cred.metadata,
            created_at="",
            updated_at="",
        )

    def list_available(self) -> list[CredentialRef]:
        return [
            CredentialRef(namespace=ns, name=name)
            for ns, name in (k.split("/", 1) for k in self._cache.keys())
        ]

    def validate_ref(self, ref: CredentialRef) -> bool:
        return f"{ref.namespace}/{ref.name}" in self._cache

    def create(
        self,
        ref: CredentialRef,
        cred_type: str,
        value: dict[str, Any],
        *,
        expires_at: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        raise NotImplementedError(
            "EnvCredentialProvider is read-only. "
            "Set credentials via environment variables."
        )

    def update(
        self,
        ref: CredentialRef,
        value: dict[str, Any],
        *,
        expires_at: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        raise NotImplementedError(
            "EnvCredentialProvider is read-only. "
            "Set credentials via environment variables."
        )

    def delete(self, ref: CredentialRef) -> bool:
        raise NotImplementedError(
            "EnvCredentialProvider is read-only. "
            "Set credentials via environment variables."
        )

    def rotate_key(self, new_master_key: str) -> int:
        raise NotImplementedError("EnvCredentialProvider does not support key rotation.")

    def rotate_kek(self) -> int:
        raise NotImplementedError("EnvCredentialProvider does not support key rotation.")

    def migrate_master_key(self, new_master_key: str) -> None:
        raise NotImplementedError("EnvCredentialProvider does not support master key migration.")


# Import json at module level for the class
import json