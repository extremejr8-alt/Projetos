from __future__ import annotations

import base64
import os
import sqlite3
import tempfile
import threading
from pathlib import Path

import pytest

from flowengine.config import Settings
from flowengine.core import Application
from flowengine.integrations.credentials import (
    CredentialProvider,
    CredentialRef,
    CredentialValue,
    EnvCredentialProvider,
    SQLiteCredentialProvider,
    MasterKeyNotConfigured,
    DecryptionError,
    KeyVersionMismatch,
    CredentialNotFound,
)
from flowengine.storage import DatabaseManager
from flowengine.storage.migrations import apply


class TestEnvCredentialProvider:
    """Tests for the environment variable credential provider."""

    def test_read_only_operations_raise_not_implemented(self):
        provider = EnvCredentialProvider()
        ref = CredentialRef(namespace="test", name="cred")

        with pytest.raises(NotImplementedError):
            provider.create(ref, "bearer", {"token": "test"})

        with pytest.raises(NotImplementedError):
            provider.update(ref, {"token": "test"})

        with pytest.raises(NotImplementedError):
            provider.delete(ref)

        with pytest.raises(NotImplementedError):
            provider.rotate_key("new_key")

    def test_list_available_empty_by_default(self):
        provider = EnvCredentialProvider()
        assert provider.list_available() == []

    def test_validate_ref_false_for_unknown(self):
        provider = EnvCredentialProvider()
        assert provider.validate_ref(CredentialRef(namespace="test", name="unknown")) is False

    def test_get_raises_not_found(self):
        provider = EnvCredentialProvider()
        with pytest.raises(CredentialNotFound):
            provider.get(CredentialRef(namespace="test", name="unknown"))


class TestSQLiteCredentialProvider:
    """Tests for the SQLite credential provider with encryption."""

    @pytest.fixture
    def provider(self, db_connection, db_lock, master_key):
        # Apply migrations
        apply(db_connection)
        return SQLiteCredentialProvider(db_connection, db_lock, master_key)

    def test_create_and_get_credential(self, provider):
        ref = CredentialRef(namespace="test", name="api-key")
        value = {"token": "secret-token-123", "extra": "data"}

        provider.create(ref, "bearer", value)

        cred = provider.get(ref)
        assert cred.type == "bearer"
        assert cred.value == value
        assert cred.expires_at is None
        assert cred.metadata == {}

    def test_get_nonexistent_raises_not_found(self, provider):
        with pytest.raises(CredentialNotFound):
            provider.get(CredentialRef(namespace="test", name="nonexistent"))

    def test_validate_ref(self, provider):
        ref = CredentialRef(namespace="test", name="api-key")
        assert provider.validate_ref(ref) is False

        provider.create(ref, "bearer", {"token": "test"})
        assert provider.validate_ref(ref) is True

    def test_list_available(self, provider):
        provider.create(CredentialRef(namespace="ns1", name="cred1"), "bearer", {"token": "1"})
        provider.create(CredentialRef(namespace="ns1", name="cred2"), "api_key", {"key": "2"})
        provider.create(CredentialRef(namespace="ns2", name="cred1"), "basic", {"user": "u", "pass": "p"})

        creds = provider.list_available()
        assert len(creds) == 3
        names = {(c.namespace, c.name) for c in creds}
        assert names == {("ns1", "cred1"), ("ns1", "cred2"), ("ns2", "cred1")}

    def test_update_credential(self, provider):
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "old"})

        provider.update(ref, {"token": "new"})

        cred = provider.get(ref)
        assert cred.value == {"token": "new"}

    def test_update_preserves_metadata(self, provider):
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "old"}, metadata={"env": "prod"})

        provider.update(ref, {"token": "new"}, metadata={"env": "staging"})

        cred = provider.get(ref)
        assert cred.value == {"token": "new"}
        assert cred.metadata == {"env": "staging"}

    def test_update_with_expires_at(self, provider):
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "old"})

        provider.update(ref, {"token": "new"}, expires_at="2025-12-31T23:59:59Z")

        cred = provider.get(ref)
        assert cred.expires_at == "2025-12-31T23:59:59Z"

    def test_delete_credential(self, provider):
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "test"})

        assert provider.delete(ref) is True
        assert provider.validate_ref(ref) is False
        with pytest.raises(CredentialNotFound):
            provider.get(ref)

    def test_delete_nonexistent_returns_false(self, provider):
        assert provider.delete(CredentialRef(namespace="test", name="nonexistent")) is False

    def test_duplicate_create_raises_error(self, provider):
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "1"})

        with pytest.raises(ValueError, match="already exists"):
            provider.create(ref, "bearer", {"token": "2"})

    def test_different_nonce_per_credential(self, provider):
        """Each credential should have unique nonces."""
        ref1 = CredentialRef(namespace="test", name="cred1")
        ref2 = CredentialRef(namespace="test", name="cred2")
        provider.create(ref1, "bearer", {"token": "same"})
        provider.create(ref2, "bearer", {"token": "same"})

        # Verify nonces are different by checking raw DB
        cursor = provider._db.execute(
            "SELECT dek_nonce, value_nonce FROM credentials ORDER BY name"
        )
        rows = cursor.fetchall()
        assert rows[0]["dek_nonce"] != rows[1]["dek_nonce"]
        assert rows[0]["value_nonce"] != rows[1]["value_nonce"]

    def test_different_nonce_per_update(self, provider):
        """Each update should generate new nonces."""
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "v1"})
        nonce1_dek = provider._db.execute("SELECT dek_nonce FROM credentials").fetchone()["dek_nonce"]
        nonce1_val = provider._db.execute("SELECT value_nonce FROM credentials").fetchone()["value_nonce"]

        provider.update(ref, {"token": "v2"})
        nonce2_dek = provider._db.execute("SELECT dek_nonce FROM credentials").fetchone()["dek_nonce"]
        nonce2_val = provider._db.execute("SELECT value_nonce FROM credentials").fetchone()["value_nonce"]

        assert nonce1_dek != nonce2_dek
        assert nonce1_val != nonce2_val

    def test_master_key_not_configured_raises(self, db_connection, db_lock):
        apply(db_connection)
        with pytest.raises(MasterKeyNotConfigured):
            SQLiteCredentialProvider(db_connection, db_lock, master_key=None)

    def test_wrong_master_key_raises_decryption_error(self, db_connection, db_lock, master_key):
        apply(db_connection)
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret"})

        # Try to read with wrong master key - provider construction should fail
        with pytest.raises(DecryptionError):
            SQLiteCredentialProvider(db_connection, db_lock, "wrong-master-key")

    def test_corrupted_ciphertext_raises_decryption_error(self, provider, db_connection):
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret"})

        # Corrupt the ciphertext
        with db_connection:
            db_connection.execute(
                "UPDATE credentials SET value_encrypted = ? WHERE namespace = ? AND name = ?",
                (base64.b64encode(b"corrupted").decode(), "test", "cred"),
            )

        with pytest.raises(DecryptionError):
            provider.get(ref)

    def test_credential_value_repr_is_redacted(self, provider):
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret"})

        cred = provider.get(ref)
        assert repr(cred) == "[REDACTED]"
        assert str(cred) == "[REDACTED]"

    def test_rotate_kek_creates_new_version(self, provider):
        """Test KEK rotation with SAME master key (new random KEK)."""
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret"})

        # Rotate KEK with same master key
        new_version = provider.rotate_kek()

        assert new_version == 2

        # Old credential should still be readable (same master key, old KEK still accessible)
        cred = provider.get(ref)
        assert cred.value == {"token": "secret"}

        # New credentials use new KEK version
        ref2 = CredentialRef(namespace="test", name="cred2")
        provider.create(ref2, "bearer", {"token": "new"})
        cred2 = provider.get(ref2)
        assert cred2.value == {"token": "new"}
        # New credential should have key_version=2
        row = provider._db.execute("SELECT key_version FROM credentials WHERE name=?", ("cred2",)).fetchone()
        assert row["key_version"] == 2

    def test_migrate_master_key(self, provider, db_connection, db_lock):
        """Test master key migration - re-wrap all KEKs with new master key."""
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret-v1"})

        # Verify readable before migration
        cred_before = provider.get(ref)
        assert cred_before.value == {"token": "secret-v1"}

        # Migrate to new master key
        provider.migrate_master_key("new-master-key-32-bytes-long!!")

        # Old provider (old master key) CANNOT read anymore (KEKs re-wrapped)
        try:
            provider.get(ref)
            assert False, "Old provider should not read after migration"
        except DecryptionError:
            pass  # Expected

        # New provider with new master key CAN read all credentials
        new_provider = SQLiteCredentialProvider(db_connection, db_lock, "new-master-key-32-bytes-long!!")
        cred_after = new_provider.get(ref)
        assert cred_after.value == {"token": "secret-v1"}

        # New credentials work with new provider
        ref2 = CredentialRef(namespace="test", name="cred2")
        new_provider.create(ref2, "bearer", {"token": "secret-v2"})
        cred2 = new_provider.get(ref2)
        assert cred2.value == {"token": "secret-v2"}

    def test_rotate_key_deprecated_alias(self, provider):
        """Test that rotate_key() alias performs master key migration."""
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret"})

        # rotate_key is now an alias for migrate_master_key
        new_version = provider.rotate_key("new-master-key-32-bytes-long!!")

        assert new_version >= 1

        # Old provider cannot read
        try:
            provider.get(ref)
            assert False
        except DecryptionError:
            pass

        # New provider can read
        new_provider = SQLiteCredentialProvider(provider._db, provider._lock, "new-master-key-32-bytes-long!!")
        cred = new_provider.get(ref)
        assert cred.value == {"token": "secret"}

    def test_key_version_mismatch_for_unknown_version(self, provider):
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret"})

        # Manually set key_version to non-existent version (disable FK temporarily)
        with provider._lock, provider._db:
            provider._db.execute("PRAGMA foreign_keys = OFF")
            provider._db.execute(
                "UPDATE credentials SET key_version = 999 WHERE namespace = ? AND name = ?",
                ("test", "cred"),
            )
            provider._db.execute("PRAGMA foreign_keys = ON")

        with pytest.raises(KeyVersionMismatch):
            provider.get(ref)

    def test_concurrent_operations(self, provider):
        """Test thread-safe operations."""
        import threading
        import time

        errors = []

        def create_creds(namespace: str, count: int):
            try:
                for i in range(count):
                    ref = CredentialRef(namespace=namespace, name=f"cred{i}")
                    provider.create(ref, "bearer", {"token": f"token-{i}"})
                    time.sleep(0.001)
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=create_creds, args=("ns1", 10)),
            threading.Thread(target=create_creds, args=("ns2", 10)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        creds = provider.list_available()
        assert len(creds) == 20


class TestCredentialProviderIntegration:
    """Integration tests with Application."""

    def test_application_initializes_provider(self, tmp_path):
        config = tmp_path / "settings.yaml"
        config.write_text(f"""
storage:
  sqlite_path: '{tmp_path / "test.db"}'
logging:
  file_path: '{tmp_path / "test.log"}'
execution:
  enabled: false
credentials:
  provider: "sqlite"
        """)

        os.environ["FLOWENGINE_CREDENTIALS_MASTER_KEY"] = "test-master-key-32-bytes-long!!"

        app = Application(config, base_dir=tmp_path)
        app.start()

        assert app.credential_provider is not None
        assert isinstance(app.credential_provider, SQLiteCredentialProvider)

        app.stop()

    def test_application_falls_back_to_env_provider_without_master_key(self, tmp_path):
        config = tmp_path / "settings.yaml"
        config.write_text(f"""
storage:
  sqlite_path: '{tmp_path / "test.db"}'
logging:
  file_path: '{tmp_path / "test.log"}'
execution:
  enabled: false
credentials:
  provider: "sqlite"
        """)

        # Don't set master key
        if "FLOWENGINE_CREDENTIALS_MASTER_KEY" in os.environ:
            del os.environ["FLOWENGINE_CREDENTIALS_MASTER_KEY"]

        app = Application(config, base_dir=tmp_path)
        app.start()

        # Should fall back to EnvCredentialProvider
        assert app.credential_provider is not None
        assert isinstance(app.credential_provider, EnvCredentialProvider)

        app.stop()

    def test_explicit_env_provider(self, tmp_path):
        config = tmp_path / "settings.yaml"
        config.write_text(f"""
storage:
  sqlite_path: '{tmp_path / "test.db"}'
logging:
  file_path: '{tmp_path / "test.log"}'
execution:
  enabled: false
credentials:
  provider: "env"
        """)

        app = Application(config, base_dir=tmp_path)
        app.start()

        assert app.credential_provider is not None
        assert isinstance(app.credential_provider, EnvCredentialProvider)

        app.stop()


class TestCredentialAPIEndpoints:
    """Test the credential API endpoints."""

    @pytest.fixture
    def app_with_credentials(self, tmp_path):
        config = tmp_path / "settings.yaml"
        config.write_text(f"""
storage:
  sqlite_path: '{tmp_path / "test.db"}'
logging:
  file_path: '{tmp_path / "test.log"}'
execution:
  enabled: false
credentials:
  provider: "sqlite"
        """)

        os.environ["FLOWENGINE_CREDENTIALS_MASTER_KEY"] = "test-master-key-32-bytes-long!!"
        os.environ["FLOWENGINE_ADMIN_TOKEN"] = "admin-secret-token"

        app = Application(config, base_dir=tmp_path)
        app.start()

        from flowengine.api import create_app
        from fastapi.testclient import TestClient

        client = TestClient(create_app(app))

        yield client, app

        app.stop()
        if "FLOWENGINE_CREDENTIALS_MASTER_KEY" in os.environ:
            del os.environ["FLOWENGINE_CREDENTIALS_MASTER_KEY"]
        if "FLOWENGINE_ADMIN_TOKEN" in os.environ:
            del os.environ["FLOWENGINE_ADMIN_TOKEN"]

    def test_list_credentials_requires_auth(self, app_with_credentials):
        client, _ = app_with_credentials
        response = client.get("/api/v1/credentials")
        assert response.status_code == 401

    def test_list_credentials_invalid_token(self, app_with_credentials):
        client, _ = app_with_credentials
        response = client.get("/api/v1/credentials", headers={"X-Admin-Token": "wrong"})
        assert response.status_code == 403

    def test_list_credentials_empty(self, app_with_credentials):
        client, _ = app_with_credentials
        response = client.get("/api/v1/credentials", headers={"X-Admin-Token": "admin-secret-token"})
        assert response.status_code == 200
        assert response.json() == {"credentials": []}

    def test_create_credential(self, app_with_credentials):
        client, _ = app_with_credentials
        response = client.post(
            "/api/v1/credentials",
            json={
                "namespace": "test",
                "name": "api-key",
                "type": "bearer",
                "value": {"token": "secret-123"},
            },
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["namespace"] == "test"
        assert data["name"] == "api-key"
        assert data["type"] == "bearer"
        assert "value" not in data  # Value should not be returned

    def test_create_duplicate_credential_fails(self, app_with_credentials):
        client, _ = app_with_credentials
        client.post(
            "/api/v1/credentials",
            json={"namespace": "test", "name": "api-key", "type": "bearer", "value": {"token": "1"}},
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        response = client.post(
            "/api/v1/credentials",
            json={"namespace": "test", "name": "api-key", "type": "bearer", "value": {"token": "2"}},
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert response.status_code == 409

    def test_get_credential(self, app_with_credentials):
        client, _ = app_with_credentials
        client.post(
            "/api/v1/credentials",
            json={"namespace": "test", "name": "api-key", "type": "bearer", "value": {"token": "secret"}},
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        response = client.get(
            "/api/v1/credentials/test/api-key",
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["namespace"] == "test"
        assert data["name"] == "api-key"
        assert data["type"] == "bearer"
        assert "value" not in data  # Value should not be returned

    def test_get_nonexistent_credential(self, app_with_credentials):
        client, _ = app_with_credentials
        response = client.get(
            "/api/v1/credentials/test/nonexistent",
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert response.status_code == 404

    def test_update_credential(self, app_with_credentials):
        client, _ = app_with_credentials
        client.post(
            "/api/v1/credentials",
            json={"namespace": "test", "name": "api-key", "type": "bearer", "value": {"token": "old"}},
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        response = client.patch(
            "/api/v1/credentials/test/api-key",
            json={"value": {"token": "new"}},
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert response.status_code == 200

        # Verify update
        get_resp = client.get(
            "/api/v1/credentials/test/api-key",
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        # Can't verify value directly from API, but we can check it doesn't error

    def test_delete_credential(self, app_with_credentials):
        client, _ = app_with_credentials
        client.post(
            "/api/v1/credentials",
            json={"namespace": "test", "name": "api-key", "type": "bearer", "value": {"token": "secret"}},
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        response = client.delete(
            "/api/v1/credentials/test/api-key",
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert response.status_code == 204

        # Verify deleted
        get_resp = client.get(
            "/api/v1/credentials/test/api-key",
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert get_resp.status_code == 404

    def test_rotate_kek_requires_admin_token(self, app_with_credentials):
        """KEK rotation endpoint requires admin token and works with current master key."""
        client, _ = app_with_credentials
        # Without auth - should fail
        response = client.post("/api/v1/credentials/rotate-kek")
        assert response.status_code == 401

        # With auth - should succeed (rotates KEK with same master key)
        response = client.post(
            "/api/v1/credentials/rotate-kek",
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "new_key_version" in data
        assert data["new_key_version"] == 2  # First rotation creates v2
        assert "rotated_at" in data

    def test_master_key_migration_not_exposed_via_api(self, app_with_credentials):
        """Master key migration is NOT exposed via API (offline only)."""
        client, _ = app_with_credentials
        # The old rotate-key endpoint should not exist
        response = client.post(
            "/api/v1/credentials/rotate-key",
            headers={"X-Admin-Token": "admin-secret-token"},
        )
        assert response.status_code == 404  # Not found - endpoint removed


class TestScryptParameterValidation:
    """Tests for Scrypt parameter validation and security."""

    def test_default_production_parameters(self, monkeypatch):
        """Verify production defaults are secure."""
        # Unset test env vars to get production defaults
        monkeypatch.delenv("FLOWENGINE_SCRYPT_N", raising=False)
        monkeypatch.delenv("FLOWENGINE_SCRYPT_R", raising=False)
        monkeypatch.delenv("FLOWENGINE_SCRYPT_P", raising=False)
        import importlib
        import flowengine.integrations.credentials.sqlite_provider as sp
        importlib.reload(sp)
        assert sp.SCRYPT_N == sp._SCRYPT_N_DEFAULT
        assert sp.SCRYPT_R == 8
        assert sp.SCRYPT_P == 1
        # N must be power of 2
        assert sp.SCRYPT_N & (sp.SCRYPT_N - 1) == 0

    def _reload_sqlite_provider(self):
        """Reload sqlite_provider module to pick up env var changes."""
        import importlib
        import flowengine.integrations.credentials.sqlite_provider as sp
        importlib.reload(sp)
        return sp

    def test_invalid_scrypt_n_too_small(self, db_connection, db_lock):
        """SCRYPT_N < 2 should raise ValueError."""
        import os
        os.environ["FLOWENGINE_SCRYPT_N"] = "1"
        try:
            sp = self._reload_sqlite_provider()
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with pytest.raises(ValueError, match="FLOWENGINE_SCRYPT_N must be >= 2"):
                sp.SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
        finally:
            del os.environ["FLOWENGINE_SCRYPT_N"]
            self._reload_sqlite_provider()

    def test_invalid_scrypt_n_not_power_of_two(self, db_connection, db_lock):
        """SCRYPT_N not power of 2 should raise ValueError."""
        import os
        os.environ["FLOWENGINE_SCRYPT_N"] = "1000"
        try:
            sp = self._reload_sqlite_provider()
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with pytest.raises(ValueError, match="SCRYPT_N must be a power of 2"):
                sp.SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
        finally:
            del os.environ["FLOWENGINE_SCRYPT_N"]
            self._reload_sqlite_provider()

    def test_invalid_scrypt_n_non_integer(self, db_connection, db_lock):
        """SCRYPT_N non-integer should raise ValueError."""
        import os
        os.environ["FLOWENGINE_SCRYPT_N"] = "abc"
        try:
            sp = self._reload_sqlite_provider()
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with pytest.raises(ValueError, match="must be a positive integer"):
                sp.SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
        finally:
            del os.environ["FLOWENGINE_SCRYPT_N"]
            self._reload_sqlite_provider()

    def test_invalid_scrypt_r_zero(self, db_connection, db_lock):
        """SCRYPT_R = 0 should raise ValueError."""
        import os
        os.environ["FLOWENGINE_SCRYPT_R"] = "0"
        try:
            sp = self._reload_sqlite_provider()
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with pytest.raises(ValueError, match="SCRYPT_R must be >= 1"):
                sp.SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
        finally:
            del os.environ["FLOWENGINE_SCRYPT_R"]
            self._reload_sqlite_provider()

    def test_invalid_scrypt_p_zero(self, db_connection, db_lock):
        """SCRYPT_P = 0 should raise ValueError."""
        import os
        os.environ["FLOWENGINE_SCRYPT_P"] = "0"
        try:
            sp = self._reload_sqlite_provider()
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with pytest.raises(ValueError, match="SCRYPT_P must be >= 1"):
                sp.SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
        finally:
            del os.environ["FLOWENGINE_SCRYPT_P"]
            self._reload_sqlite_provider()

    def test_reduced_scrypt_n_emits_warning(self, db_connection, db_lock):
        """Reduced SCRYPT_N should emit UserWarning."""
        import os
        import warnings
        os.environ["FLOWENGINE_SCRYPT_N"] = "16384"  # Half of production default
        try:
            sp = self._reload_sqlite_provider()
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                sp.SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
                assert any("below production default" in str(warning.message) for warning in w)
        finally:
            del os.environ["FLOWENGINE_SCRYPT_N"]
            self._reload_sqlite_provider()

    def test_reduced_scrypt_r_emits_warning(self, db_connection, db_lock):
        """Non-default SCRYPT_R should emit UserWarning."""
        import os
        import warnings
        os.environ["FLOWENGINE_SCRYPT_R"] = "4"
        try:
            sp = self._reload_sqlite_provider()
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                sp.SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
                assert any("differs from production default" in str(warning.message) for warning in w)
        finally:
            del os.environ["FLOWENGINE_SCRYPT_R"]
            self._reload_sqlite_provider()
        import warnings
        os.environ["FLOWENGINE_SCRYPT_N"] = "16384"  # Half of production default
        try:
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
                assert any("below production default" in str(warning.message) for warning in w)
        finally:
            del os.environ["FLOWENGINE_SCRYPT_N"]

    def test_reduced_scrypt_r_emits_warning(self, db_connection, db_lock):
        """Non-default SCRYPT_R should emit UserWarning."""
        import os
        import warnings
        os.environ["FLOWENGINE_SCRYPT_R"] = "4"
        try:
            from flowengine.storage.migrations import apply
            apply(db_connection)
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                SQLiteCredentialProvider(db_connection, db_lock, "test-master-key-32-bytes-long!!")
                assert any("differs from production default" in str(warning.message) for warning in w)
        finally:
            del os.environ["FLOWENGINE_SCRYPT_R"]


class TestOldCredentialsAfterRotation:
    """Tests for reading credentials after key operations."""

    def test_old_credential_readable_after_kek_rotation(self, db_connection, db_lock):
        """Old credentials remain readable after KEK rotation (same master key)."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        # Create credential before rotation
        from flowengine.integrations.credentials.provider import CredentialRef
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret-v1"})

        # Verify readable before rotation
        cred_before = provider.get(ref)
        assert cred_before.value == {"token": "secret-v1"}

        # Rotate KEK (same master key)
        new_version = provider.rotate_kek()
        assert new_version == 2

        # Old credential still readable with SAME master key (old KEK still accessible)
        cred_after = provider.get(ref)
        assert cred_after.value == {"token": "secret-v1"}

        # Verify key version stored
        row = db_connection.execute("SELECT key_version FROM credentials WHERE name=?", ("cred",)).fetchone()
        assert row["key_version"] == 1

    def test_old_credential_not_readable_after_master_key_migration(self, db_connection, db_lock):
        """Old credentials NOT readable with old master key after master key migration."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        # Create credential before migration
        from flowengine.integrations.credentials.provider import CredentialRef
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret-v1"})

        # Verify readable before migration
        cred_before = provider.get(ref)
        assert cred_before.value == {"token": "secret-v1"}

        # Migrate master key
        provider.migrate_master_key("new-master-key-32-bytes-long!!")

        # Old provider (old master key) CANNOT read anymore
        try:
            provider.get(ref)
            assert False, "Old provider should not read after master key migration"
        except DecryptionError:
            pass  # Expected

        # New provider with new master key CAN read all credentials
        new_provider = SQLiteCredentialProvider(db_connection, db_lock, "new-master-key-32-bytes-long!!")
        cred_after = new_provider.get(ref)
        assert cred_after.value == {"token": "secret-v1"}

    def test_new_credential_after_kek_rotation_uses_new_version(self, db_connection, db_lock):
        """New credentials after KEK rotation use new key version."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        # Rotate KEK first
        provider.rotate_kek()

        # Create new credential
        from flowengine.integrations.credentials.provider import CredentialRef
        ref = CredentialRef(namespace="test", name="cred2")
        provider.create(ref, "bearer", {"token": "secret-v2"})

        # Verify it uses key_version=2
        row = db_connection.execute("SELECT key_version FROM credentials WHERE name=?", ("cred2",)).fetchone()
        assert row["key_version"] == 2

        # And is readable
        cred = provider.get(ref)
        assert cred.value == {"token": "secret-v2"}

    def test_multiple_kek_rotations_create_multiple_versions(self, db_connection, db_lock):
        """Multiple KEK rotations create multiple key versions."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        provider.rotate_kek()  # v2
        provider.rotate_kek()  # v3

        # Check all versions exist
        rows = db_connection.execute("SELECT key_id, is_active FROM credential_keys ORDER BY key_id").fetchall()
        assert len(rows) == 3
        assert rows[0]["key_id"] == 1 and rows[0]["is_active"] == 0
        assert rows[1]["key_id"] == 2 and rows[1]["is_active"] == 0
        assert rows[2]["key_id"] == 3 and rows[2]["is_active"] == 1


class TestUpdateAtomicity:
    """Tests for atomicity and recovery of interrupted updates."""

    def test_update_atomic_on_success(self, db_connection, db_lock):
        """Successful update commits all changes atomically."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        from flowengine.integrations.credentials.provider import CredentialRef
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "v1"})

        # Get state before update
        row_before = db_connection.execute("SELECT value_encrypted, value_nonce, updated_at FROM credentials WHERE name=?", ("cred",)).fetchone()

        # Update
        provider.update(ref, {"token": "v2"}, expires_at="2025-12-31T23:59:59Z", metadata={"env": "prod"})

        # Verify all changes committed
        row_after = db_connection.execute("SELECT value_encrypted, value_nonce, updated_at, expires_at, metadata FROM credentials WHERE name=?", ("cred",)).fetchone()

        assert row_after["value_encrypted"] != row_before["value_encrypted"]  # New encryption
        assert row_after["value_nonce"] != row_before["value_nonce"]         # New nonce
        assert row_after["updated_at"] != row_before["updated_at"]           # Updated timestamp
        assert row_after["expires_at"] == "2025-12-31T23:59:59Z"
        assert "env" in row_after["metadata"] and "prod" in row_after["metadata"]

        # Verify readable
        cred = provider.get(ref)
        assert cred.value == {"token": "v2"}
        assert cred.expires_at == "2025-12-31T23:59:59Z"
        assert cred.metadata.get("env") == "prod"

    def test_update_rollback_on_exception(self, db_connection, db_lock):
        """Update rolls back on exception, leaving credential unchanged."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        from flowengine.integrations.credentials.provider import CredentialRef
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "v1"})

        # Get state before update attempt
        row_before = db_connection.execute("SELECT value_encrypted, value_nonce, updated_at, metadata FROM credentials WHERE name=?", ("cred",)).fetchone()

        # Corrupt the provider to force an exception during update
        # by temporarily replacing the KEK with garbage
        original_get_kek = provider._get_kek_by_version
        def fail_get_kek(version):
            raise RuntimeError("Simulated failure")
        provider._get_kek_by_version = fail_get_kek

        # Attempt update - should rollback
        try:
            provider.update(ref, {"token": "v2"})
        except Exception:
            pass

        # Restore
        provider._get_kek_by_version = original_get_kek

        # Verify credential unchanged (rollback worked)
        row_after = db_connection.execute("SELECT value_encrypted, value_nonce, updated_at, metadata FROM credentials WHERE name=?", ("cred",)).fetchone()

        assert row_after["value_encrypted"] == row_before["value_encrypted"]
        assert row_after["value_nonce"] == row_before["value_nonce"]
        assert row_after["updated_at"] == row_before["updated_at"]
        assert row_after["metadata"] == row_before["metadata"]

        # Verify still readable with original value
        cred = provider.get(ref)
        assert cred.value == {"token": "v1"}

    def test_concurrent_updates_atomic(self, db_connection, db_lock):
        """Concurrent updates don't corrupt data."""
        import threading
        import time

        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        from flowengine.integrations.credentials.provider import CredentialRef
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "v0"})

        errors = []

        def update_token(token_suffix: str):
            try:
                # Each thread creates its own provider instance for realistic concurrency
                p = SQLiteCredentialProvider(db_connection, db_lock, master_key)
                p.update(ref, {"token": f"v{token_suffix}"})
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=update_token, args=(str(i),)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0

        # Final state should be consistent (last writer wins)
        cred = provider.get(ref)
        assert cred.value["token"].startswith("v")


class TestMigrationV2Schema:
    """Tests for migration v2 schema and foreign keys."""

    def test_migration_creates_correct_tables(self):
        """Verify migration v2 creates expected tables with correct schema."""
        import sqlite3
        import tempfile
        import os

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            conn = sqlite3.connect(db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")

            from flowengine.storage.migrations import apply
            version = apply(conn)
            assert version == 2

            # Check tables exist
            tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            assert "credentials" in tables
            assert "credential_keys" in tables

            # Check credentials schema
            cred_cols = {c["name"]: c["type"] for c in conn.execute("PRAGMA table_info(credentials)").fetchall()}
            expected_cred_cols = {
                "id", "namespace", "name", "type", "dek_encrypted", "dek_nonce",
                "value_encrypted", "value_nonce", "key_version", "expires_at",
                "metadata", "created_at", "updated_at"
            }
            assert expected_cred_cols.issubset(set(cred_cols.keys()))

            # Check credential_keys schema
            key_cols = {c["name"]: c["type"] for c in conn.execute("PRAGMA table_info(credential_keys)").fetchall()}
            expected_key_cols = {
                "id", "key_id", "kek_encrypted", "kek_nonce", "kdf_salt",
                "kdf_params", "is_active", "created_at", "rotated_at"
            }
            assert expected_key_cols.issubset(set(key_cols.keys()))

            # Check indexes
            indexes = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
            assert "idx_credentials_namespace" in indexes
            assert "idx_credentials_expires" in indexes

            # Check unique constraints
            cred_info = conn.execute("PRAGMA table_info(credentials)").fetchall()
            pk_cols = [c["name"] for c in cred_info if c["pk"] == 1]
            assert "id" in pk_cols

            # Check UNIQUE(namespace, name) - via index or constraint
            unique_check = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='credentials'"
            ).fetchone()["sql"]
            assert "UNIQUE(namespace, name)" in unique_check or "unique" in unique_check.lower()

        finally:
            conn.close()
            os.unlink(db_path)

    def test_foreign_key_relationship_enforced(self, db_connection):
        """Verify foreign key from credentials.key_version to credential_keys.key_id."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        # Enable FK enforcement (already done in fixture)
        db_connection.execute("PRAGMA foreign_keys = ON")

        from flowengine.integrations.credentials.sqlite_provider import SQLiteCredentialProvider
        import threading

        master_key = "test-master-key-32-bytes-long!!"
        lock = threading.RLock()
        provider = SQLiteCredentialProvider(db_connection, lock, master_key)

        from flowengine.integrations.credentials.provider import CredentialRef
        ref = CredentialRef(namespace="test", name="cred")
        provider.create(ref, "bearer", {"token": "secret"})

        # Verify key_version references existing key_id
        row = db_connection.execute("SELECT key_version FROM credentials WHERE name=?", ("cred",)).fetchone()
        key_version = row["key_version"]

        key_row = db_connection.execute("SELECT key_id FROM credential_keys WHERE key_id=?", (key_version,)).fetchone()
        assert key_row is not None
        assert key_row["key_id"] == key_version

        # Attempt to manually insert invalid key_version should fail with FK constraint
        # (This tests the FK relationship exists and is enforced)
        db_connection.execute("PRAGMA foreign_keys = ON")
        try:
            db_connection.execute(
                "INSERT INTO credentials (id, namespace, name, type, dek_encrypted, dek_nonce, "
                "value_encrypted, value_nonce, key_version, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("test/bad", "test", "bad", "bearer", "enc", "nonce", "enc", "nonce", 999, "now", "now")
            )
            db_connection.commit()
            assert False, "Should have raised IntegrityError for invalid key_version"
        except sqlite3.IntegrityError:
            pass  # Expected
        db_connection.rollback()

    def test_credential_keys_key_id_unique(self, db_connection):
        """Verify credential_keys.key_id is UNIQUE."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        db_connection.execute("INSERT INTO credential_keys (key_id, kek_encrypted, kek_nonce, kdf_salt, kdf_params, is_active, created_at) "
                              "VALUES (1, 'enc', 'nonce', 'salt', '{}', 1, 'now')")
        db_connection.commit()

        try:
            db_connection.execute("INSERT INTO credential_keys (key_id, kek_encrypted, kek_nonce, kdf_salt, kdf_params, is_active, created_at) "
                                  "VALUES (1, 'enc2', 'nonce2', 'salt2', '{}', 0, 'now2')")
            db_connection.commit()
            assert False, "Should have raised IntegrityError for duplicate key_id"
        except sqlite3.IntegrityError:
            pass
        db_connection.rollback()


class TestNonceUniqueness:
    """Tests for nonce generation - probabilistic uniqueness, not mathematical guarantee."""

    def test_nonces_are_random_not_sequential(self, db_connection, db_lock):
        """Nonces should be cryptographically random, not sequential."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        from flowengine.integrations.credentials.provider import CredentialRef

        nonces = set()
        for i in range(20):
            ref = CredentialRef(namespace="test", name=f"cred{i}")
            provider.create(ref, "bearer", {"token": f"secret-{i}"})
            row = db_connection.execute(
                "SELECT dek_nonce, value_nonce FROM credentials WHERE name=?", (f"cred{i}",)
            ).fetchone()
            nonces.add(row["dek_nonce"])
            nonces.add(row["value_nonce"])

        # All nonces should be unique (probabilistically)
        assert len(nonces) == 40  # 2 nonces per credential * 20 credentials

    def test_nonces_not_sequential_in_bytes(self, db_connection, db_lock):
        """Nonce bytes should not be sequential/incrementing."""
        from flowengine.storage.migrations import apply
        apply(db_connection)

        master_key = "test-master-key-32-bytes-long!!"
        provider = SQLiteCredentialProvider(db_connection, db_lock, master_key)

        from flowengine.integrations.credentials.provider import CredentialRef

        nonce_bytes = []
        for i in range(5):
            ref = CredentialRef(namespace="test", name=f"cred{i}")
            provider.create(ref, "bearer", {"token": f"secret-{i}"})
            row = db_connection.execute(
                "SELECT dek_nonce FROM credentials WHERE name=?", (f"cred{i}",)
            ).fetchone()
            import base64
            nonce_bytes.append(base64.b64decode(row["dek_nonce"]))

        # Check no two are sequential (n+1 = n+1)
        for i in range(len(nonce_bytes) - 1):
            a = int.from_bytes(nonce_bytes[i], "big")
            b = int.from_bytes(nonce_bytes[i + 1], "big")
            assert b != a + 1, "Nonces appear sequential, not random"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])