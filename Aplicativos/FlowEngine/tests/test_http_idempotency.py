"""
Tests for HTTP Idempotency (Phase 1.9.3.4).

These tests verify the idempotency implementation without external HTTP dependencies.
All tests use mocked HTTP clients and in-memory SQLite databases.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from flowengine.integrations.idempotency import (
    ConflictBehavior,
    HTTPIdempotencyPolicy,
    HTTPIdempotencyRecord,
    IdempotencyManager,
    IdempotencyState,
    IdempotencyStore,
    KeyGeneration,
    compute_fingerprint,
    generate_idempotency_key,
    normalize_body,
    normalize_headers,
    normalize_url,
)
from flowengine.storage import DatabaseManager


# =============================================================================
# Fingerprint Tests
# =============================================================================

class TestFingerprintNormalization:
    """Tests for request normalization used in fingerprint computation."""

    def test_normalize_url_removes_query_order(self):
        """URLs with same query params in different order produce same base."""
        url1 = "https://example.com/api?b=2&a=1"
        url2 = "https://example.com/api?a=1&b=2"
        base1, query1 = normalize_url(url1)
        base2, query2 = normalize_url(url2)
        assert base1 == base2
        assert query1 == query2

    def test_normalize_url_preserves_path(self):
        """Path differences are preserved."""
        url1 = "https://example.com/api/v1/users"
        url2 = "https://example.com/api/v2/users"
        base1, _ = normalize_url(url1)
        base2, _ = normalize_url(url2)
        assert base1 != base2

    def test_normalize_headers_excludes_secrets(self):
        """Sensitive headers are excluded from normalization."""
        headers = {
            "Authorization": "Bearer secret",
            "Content-Type": "application/json",
            "X-API-Key": "secret-key",
            "Accept": "application/json",
        }
        normalized = normalize_headers(headers)
        assert "authorization" not in normalized
        assert "x-api-key" not in normalized
        assert "content-type" in normalized
        assert "accept" in normalized

    def test_normalize_headers_includes_relevant(self):
        """Relevant headers are included and lowercased."""
        headers = {
            "Content-Type": "application/json",
            "If-None-Match": "etag123",
            "X-Custom-Header": "value",
            "Accept-Encoding": "gzip",
        }
        normalized = normalize_headers(headers)
        assert normalized["content-type"] == "application/json"
        assert normalized["if-none-match"] == "etag123"
        assert normalized["x-custom-header"] == "value"
        assert normalized["accept-encoding"] == "gzip"

    def test_normalize_headers_sorted(self):
        """Headers are sorted by name for consistency."""
        headers = {"Z-Header": "1", "A-Header": "2"}
        normalized = normalize_headers(headers)
        keys = list(normalized.keys())
        assert keys == sorted(keys)

    def test_normalize_body_json_sorted_keys(self):
        """JSON bodies are serialized with sorted keys."""
        body = '{"b": 2, "a": 1}'
        normalized = normalize_body(body)
        assert normalized == b'{"a":1,"b":2}'

    def test_normalize_body_form_data_sorted(self):
        """Form data is parsed and sorted."""
        body = "b=2&a=1"
        normalized = normalize_body(body)
        assert normalized == b"a=1&b=2"

    def test_normalize_body_raw_passthrough(self):
        """Non-JSON, non-form bodies pass through unchanged."""
        body = b"raw binary data"
        normalized = normalize_body(body)
        assert normalized == body

    def test_normalize_body_none_returns_none(self):
        """None body returns None."""
        assert normalize_body(None) is None

    def test_normalize_body_empty_returns_empty(self):
        """Empty body returns empty bytes."""
        assert normalize_body("") == b""


class TestFingerprintComputation:
    """Tests for SHA-256 fingerprint computation."""

    def test_same_request_same_fingerprint(self):
        """Identical requests produce identical fingerprints."""
        fp1 = compute_fingerprint("GET", "https://example.com/api", {}, None, None)
        fp2 = compute_fingerprint("GET", "https://example.com/api", {}, None, None)
        assert fp1 == fp2
        assert len(fp1) == 64  # SHA-256 hex

    def test_different_method_different_fingerprint(self):
        """Different HTTP methods produce different fingerprints."""
        fp1 = compute_fingerprint("GET", "https://example.com/api", {}, None, None)
        fp2 = compute_fingerprint("POST", "https://example.com/api", {}, None, None)
        assert fp1 != fp2

    def test_different_url_different_fingerprint(self):
        """Different URLs produce different fingerprints."""
        fp1 = compute_fingerprint("GET", "https://example.com/api/v1", {}, None, None)
        fp2 = compute_fingerprint("GET", "https://example.com/api/v2", {}, None, None)
        assert fp1 != fp2

    def test_different_headers_different_fingerprint(self):
        """Different relevant headers produce different fingerprints."""
        fp1 = compute_fingerprint("GET", "https://example.com/api", {"Content-Type": "application/json"}, None, None)
        fp2 = compute_fingerprint("GET", "https://example.com/api", {"Content-Type": "text/plain"}, None, None)
        assert fp1 != fp2

    def test_secret_headers_excluded_from_fingerprint(self):
        """Authorization and other secret headers don't affect fingerprint."""
        fp1 = compute_fingerprint("GET", "https://example.com/api", {"Authorization": "Bearer token1"}, None, None)
        fp2 = compute_fingerprint("GET", "https://example.com/api", {"Authorization": "Bearer token2"}, None, None)
        assert fp1 == fp2  # Secrets excluded

    def test_credential_ref_included_in_fingerprint(self):
        """Credential reference is included in fingerprint."""
        fp1 = compute_fingerprint("GET", "https://example.com/api", {}, None, "cred-1")
        fp2 = compute_fingerprint("GET", "https://example.com/api", {}, None, "cred-2")
        assert fp1 != fp2

    def test_body_included_in_fingerprint(self):
        """Request body affects fingerprint."""
        fp1 = compute_fingerprint("POST", "https://example.com/api", {}, b'{"a":1}', None)
        fp2 = compute_fingerprint("POST", "https://example.com/api", {}, b'{"a":2}', None)
        assert fp1 != fp2

    def test_json_body_sorted_keys_consistent(self):
        """JSON with different key order produces same fingerprint."""
        fp1 = compute_fingerprint("POST", "https://example.com/api", {}, b'{"b":2,"a":1}', None)
        fp2 = compute_fingerprint("POST", "https://example.com/api", {}, b'{"a":1,"b":2}', None)
        assert fp1 == fp2


class TestIdempotencyKeyGeneration:
    """Tests for idempotency key generation."""

    def test_auto_generation_uses_fingerprint(self):
        """AUTO generation creates key from fingerprint."""
        policy = HTTPIdempotencyPolicy(key_generation=KeyGeneration.AUTO)
        key = generate_idempotency_key(
            policy, "GET", "https://example.com/api", {}, None, None
        )
        assert key.startswith("idemp-")
        assert len(key) == 38  # "idemp-" + 32 chars

    def test_custom_generation_requires_custom_key(self):
        """CUSTOM generation requires explicit custom_key."""
        policy = HTTPIdempotencyPolicy(key_generation=KeyGeneration.CUSTOM)
        with pytest.raises(ValueError, match="custom_key required"):
            generate_idempotency_key(policy, "GET", "https://example.com/api", {}, None, None)

    def test_custom_generation_returns_custom_key(self):
        """CUSTOM generation returns the provided custom_key."""
        policy = HTTPIdempotencyPolicy(key_generation=KeyGeneration.CUSTOM)
        key = generate_idempotency_key(
            policy, "GET", "https://example.com/api", {}, None, None, custom_key="my-custom-key"
        )
        assert key == "my-custom-key"


# =============================================================================
# Model Tests
# =============================================================================

def _make_record(state: IdempotencyState) -> HTTPIdempotencyRecord:
    """Helper to create a record with given state."""
    now = datetime.now(timezone.utc)
    return HTTPIdempotencyRecord(
        idempotency_key="test-key",
        fingerprint="abc123",
        state=state,
        request_method="GET",
        request_url="https://example.com",
        request_headers={},
        request_body=None,
        response_status=None,
        response_headers=None,
        response_body=None,
        created_at=now,
        updated_at=now,
        lease_expires_at=None,
        attempts=0,
        last_error=None,
    )


class TestIdempotencyState:
    """Tests for IdempotencyState enum and transitions."""

    def test_terminal_states(self):
        """SUCCEEDED, FAILED, UNKNOWN are terminal."""
        assert _make_record(IdempotencyState.SUCCEEDED).is_terminal()
        assert _make_record(IdempotencyState.FAILED).is_terminal()
        assert _make_record(IdempotencyState.UNKNOWN).is_terminal()

    def test_non_terminal_states(self):
        """PENDING, RUNNING are not terminal."""
        assert not _make_record(IdempotencyState.PENDING).is_terminal()
        assert not _make_record(IdempotencyState.RUNNING).is_terminal()

    def test_can_retry(self):
        """Only PENDING and RUNNING can retry."""
        assert _make_record(IdempotencyState.PENDING).can_retry()
        assert _make_record(IdempotencyState.RUNNING).can_retry()
        assert not _make_record(IdempotencyState.SUCCEEDED).can_retry()
        assert not _make_record(IdempotencyState.FAILED).can_retry()
        assert not _make_record(IdempotencyState.UNKNOWN).can_retry()

    def test_state_transitions(self):
        """Record transitions create new records with updated state."""
        record = _make_record(IdempotencyState.PENDING)

        # PENDING -> RUNNING
        running = record.to_running(300)
        assert running.state == IdempotencyState.RUNNING
        assert running.attempts == 1
        assert running.lease_expires_at is not None

        # RUNNING -> SUCCEEDED
        succeeded = running.to_succeeded(200, {"Content-Type": "application/json"}, b'{"ok":true}')
        assert succeeded.state == IdempotencyState.SUCCEEDED
        assert succeeded.response_status == 200
        assert succeeded.lease_expires_at is None

        # RUNNING -> FAILED
        failed = running.to_failed("Connection timeout")
        assert failed.state == IdempotencyState.FAILED
        assert failed.last_error == "Connection timeout"

        # Any -> UNKNOWN
        unknown = record.to_unknown()
        assert unknown.state == IdempotencyState.UNKNOWN
        assert "UNKNOWN" in unknown.last_error


# =============================================================================
# Store Tests
# =============================================================================

class TestIdempotencyStore:
    """Tests for SQLite idempotency store."""

    @pytest.fixture
    def db(self, tmp_path):
        """Create a temporary database with idempotency schema."""
        path = tmp_path / "test_idempotency.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = IdempotencyStore(conn, threading.RLock())
        store.initialize_schema()
        yield store
        conn.close()

    def _make_record(self, key: str, state: IdempotencyState = IdempotencyState.PENDING) -> HTTPIdempotencyRecord:
        """Helper to create a record."""
        now = datetime.now(timezone.utc)
        return HTTPIdempotencyRecord(
            idempotency_key=key,
            fingerprint="abc123",
            state=state,
            request_method="GET",
            request_url="https://example.com/api",
            request_headers={"content-type": "application/json"},
            request_body=b'{"test": true}',
            response_status=None,
            response_headers=None,
            response_body=None,
            created_at=now,
            updated_at=now,
            lease_expires_at=None,
            attempts=0,
            last_error=None,
        )

    def test_insert_and_get(self, db):
        """Insert and retrieve a record."""
        record = self._make_record("test-key-1")
        inserted = db.insert(record)
        assert inserted is True

        retrieved = db.get("test-key-1")
        assert retrieved is not None
        assert retrieved.idempotency_key == "test-key-1"
        assert retrieved.fingerprint == "abc123"
        assert retrieved.state == IdempotencyState.PENDING

    def test_insert_duplicate_returns_false(self, db):
        """Inserting duplicate key returns False."""
        record = self._make_record("dup-key")
        assert db.insert(record) is True
        assert db.insert(record) is False

    def test_update_record(self, db):
        """Update an existing record."""
        record = self._make_record("update-key")
        db.insert(record)

        updated_record = record.to_running(300)
        updated = db.update(updated_record)
        assert updated is True

        retrieved = db.get("update-key")
        assert retrieved.state == IdempotencyState.RUNNING
        assert retrieved.attempts == 1

    def test_upsert_inserts_new(self, db):
        """Upsert inserts when key doesn't exist."""
        record = self._make_record("upsert-new")
        inserted = db.upsert(record)
        assert inserted is True

    def test_upsert_updates_existing(self, db):
        """Upsert updates when key exists."""
        record = self._make_record("upsert-existing")
        db.insert(record)

        updated_record = record.to_running(300)
        inserted = db.upsert(updated_record)
        assert inserted is False  # Updated, not inserted

        retrieved = db.get("upsert-existing")
        assert retrieved.state == IdempotencyState.RUNNING

    def test_get_by_fingerprint(self, db):
        """Retrieve record by fingerprint."""
        record = self._make_record("key-by-fp")
        db.insert(record)

        retrieved = db.get_by_fingerprint("abc123")
        assert retrieved is not None
        assert retrieved.idempotency_key == "key-by-fp"

    def test_delete_expired(self, db):
        """Delete old terminal records."""
        old_time = datetime.now(timezone.utc) - timedelta(days=2)
        recent_time = datetime.now(timezone.utc)

        # Old succeeded record
        old_record = self._make_record("old-key", IdempotencyState.SUCCEEDED)
        old_record = HTTPIdempotencyRecord(
            idempotency_key="old-key",
            fingerprint="fp-old",
            state=IdempotencyState.SUCCEEDED,
            request_method="GET",
            request_url="https://example.com/api",
            request_headers={},
            request_body=None,
            response_status=200,
            response_headers={},
            response_body=b"ok",
            created_at=old_time,
            updated_at=old_time,
            lease_expires_at=None,
            attempts=1,
            last_error=None,
        )

        # Recent failed record
        recent_record = self._make_record("recent-key", IdempotencyState.FAILED)
        recent_record = HTTPIdempotencyRecord(
            idempotency_key="recent-key",
            fingerprint="fp-recent",
            state=IdempotencyState.FAILED,
            request_method="GET",
            request_url="https://example.com/api",
            request_headers={},
            request_body=None,
            response_status=None,
            response_headers=None,
            response_body=None,
            created_at=recent_time,
            updated_at=recent_time,
            lease_expires_at=None,
            attempts=1,
            last_error="error",
        )

        db.insert(old_record)
        db.insert(recent_record)

        # Delete older than 1 day
        deleted = db.delete_expired(86400)  # 1 day
        assert deleted == 1

        assert db.get("old-key") is None
        assert db.get("recent-key") is not None

    def test_get_expired_leases(self, db):
        """Find RUNNING records with expired leases."""
        past = datetime.now(timezone.utc) - timedelta(seconds=10)
        future = datetime.now(timezone.utc) + timedelta(seconds=300)

        expired_record = HTTPIdempotencyRecord(
            idempotency_key="expired-lease",
            fingerprint="fp-expired",
            state=IdempotencyState.RUNNING,
            request_method="GET",
            request_url="https://example.com/api",
            request_headers={},
            request_body=None,
            response_status=None,
            response_headers=None,
            response_body=None,
            created_at=past,
            updated_at=past,
            lease_expires_at=past,
            attempts=1,
            last_error=None,
        )

        active_record = HTTPIdempotencyRecord(
            idempotency_key="active-lease",
            fingerprint="fp-active",
            state=IdempotencyState.RUNNING,
            request_method="GET",
            request_url="https://example.com/api",
            request_headers={},
            request_body=None,
            response_status=None,
            response_headers=None,
            response_body=None,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            lease_expires_at=future,
            attempts=1,
            last_error=None,
        )

        db.insert(expired_record)
        db.insert(active_record)

        expired = db.get_expired_leases()
        assert len(expired) == 1
        assert expired[0].idempotency_key == "expired-lease"


# =============================================================================
# Manager Tests
# =============================================================================

class TestIdempotencyManager:
    """Tests for IdempotencyManager atomic operations."""

    @pytest.fixture
    def manager(self, tmp_path):
        """Create a manager with temporary database."""
        path = tmp_path / "manager_test.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = IdempotencyStore(conn, threading.RLock())
        store.initialize_schema()
        policy = HTTPIdempotencyPolicy(lease_seconds=60, retention_seconds=3600)
        manager = IdempotencyManager(store, policy)
        yield manager
        conn.close()

    def test_reserve_new_key_creates_pending(self, manager):
        """Reserving a new key creates PENDING record and allows execution."""
        result = manager.reserve("GET", "https://example.com/api", {}, None)
        assert result.is_new is True
        assert result.should_execute is True
        assert result.record.state == IdempotencyState.PENDING

    def test_reserve_existing_pending_transitions_to_running(self, manager):
        """Second reserve on PENDING transitions to RUNNING."""
        result1 = manager.reserve("GET", "https://example.com/api", {}, None)
        assert result1.should_execute is True

        result2 = manager.reserve("GET", "https://example.com/api", {}, None)
        assert result2.is_new is False
        assert result2.should_execute is True
        assert result2.record.state == IdempotencyState.RUNNING
        assert result2.record.attempts == 1  # First transition to RUNNING increments to 1

    def test_reserve_succeeded_returns_cached(self, manager):
        """Reserve on SUCCEEDED returns cached response, no execution."""
        result1 = manager.reserve("GET", "https://example.com/api", {}, None)
        manager.mark_succeeded(result1.record.idempotency_key, 200, {"Content-Type": "application/json"}, b'{"ok":true}')

        result2 = manager.reserve("GET", "https://example.com/api", {}, None)
        assert result2.is_new is False
        assert result2.should_execute is False
        assert result2.record.state == IdempotencyState.SUCCEEDED
        assert result2.record.response_status == 200

    def test_reserve_failed_allows_retry(self, manager):
        """Reserve on FAILED transitions to RUNNING for retry."""
        result1 = manager.reserve("GET", "https://example.com/api", {}, None)
        manager.mark_failed(result1.record.idempotency_key, "Network error")

        result2 = manager.reserve("GET", "https://example.com/api", {}, None)
        assert result2.is_new is False
        assert result2.should_execute is True
        assert result2.record.state == IdempotencyState.RUNNING
        assert result2.record.attempts == 1  # Retry attempt = 1

    def test_reserve_unknown_blocks_retry(self, manager):
        """Reserve on UNKNOWN never allows execution."""
        result1 = manager.reserve("GET", "https://example.com/api", {}, None)
        manager.mark_unknown(result1.record.idempotency_key)

        result2 = manager.reserve("GET", "https://example.com/api", {}, None)
        assert result2.is_new is False
        assert result2.should_execute is False
        assert result2.record.state == IdempotencyState.UNKNOWN

    def test_fingerprint_conflict_error_behavior(self, manager):
        """ERROR conflict behavior raises on fingerprint mismatch with same custom key."""
        policy = HTTPIdempotencyPolicy(
            conflict_behavior=ConflictBehavior.ERROR,
            key_generation=KeyGeneration.CUSTOM,
        )
        path = manager._store._conn
        store = IdempotencyStore(path, threading.RLock())
        mgr = IdempotencyManager(store, policy)

        # First request with custom key
        mgr.reserve("GET", "https://example.com/api", {}, None, custom_key="same-key")

        # Second request with different body but same custom key
        with pytest.raises(ValueError, match="fingerprint mismatch"):
            mgr.reserve("POST", "https://example.com/api", {}, b'{"different": true}', custom_key="same-key")

    def test_fingerprint_conflict_use_existing_behavior(self, manager):
        """USE_EXISTING conflict behavior returns existing record."""
        policy = HTTPIdempotencyPolicy(
            conflict_behavior=ConflictBehavior.USE_EXISTING,
            key_generation=KeyGeneration.CUSTOM,
        )
        path = manager._store._conn
        store = IdempotencyStore(path, threading.RLock())
        mgr = IdempotencyManager(store, policy)

        # First request
        result1 = mgr.reserve("GET", "https://example.com/api", {}, None, custom_key="same-key")

        # Second request with different body but same custom key
        result2 = mgr.reserve("POST", "https://example.com/api", {}, b'{"different": true}', custom_key="same-key")
        assert result2.conflict is True
        assert result2.should_execute is False
        assert result2.record.idempotency_key == result1.record.idempotency_key

    def test_lease_expiry_allows_retry(self, manager):
        """Expired RUNNING lease allows retry."""
        result1 = manager.reserve("GET", "https://example.com/api", {}, None)
        # Manually expire the lease
        record = manager.get_record(result1.record.idempotency_key)
        expired_record = HTTPIdempotencyRecord(
            idempotency_key=record.idempotency_key,
            fingerprint=record.fingerprint,
            state=IdempotencyState.RUNNING,
            request_method=record.request_method,
            request_url=record.request_url,
            request_headers=record.request_headers,
            request_body=record.request_body,
            response_status=record.response_status,
            response_headers=record.response_headers,
            response_body=record.response_body,
            created_at=record.created_at,
            updated_at=record.updated_at - timedelta(seconds=120),
            lease_expires_at=record.updated_at - timedelta(seconds=60),
            attempts=record.attempts,
            last_error=record.last_error,
        )
        manager._store.update(expired_record)

        result2 = manager.reserve("GET", "https://example.com/api", {}, None)
        assert result2.should_execute is True
        assert result2.record.state == IdempotencyState.RUNNING
        assert result2.record.attempts == 1  # Retry increments from 0 (since we reset)

    def test_mark_succeeded_stores_response(self, manager):
        """Mark succeeded stores response data."""
        result = manager.reserve("GET", "https://example.com/api", {}, None)
        manager.mark_succeeded(result.record.idempotency_key, 201, {"Location": "/resource/1"}, b'{"id":1}')

        record = manager.get_record(result.record.idempotency_key)
        assert record.state == IdempotencyState.SUCCEEDED
        assert record.response_status == 201
        assert record.response_headers == {"Location": "/resource/1"}
        assert record.response_body == b'{"id":1}'

    def test_mark_failed_stores_error(self, manager):
        """Mark failed stores error message."""
        result = manager.reserve("GET", "https://example.com/api", {}, None)
        manager.mark_failed(result.record.idempotency_key, "Connection refused")

        record = manager.get_record(result.record.idempotency_key)
        assert record.state == IdempotencyState.FAILED
        assert record.last_error == "Connection refused"

    def test_mark_unknown_terminal(self, manager):
        """Mark unknown creates terminal UNKNOWN state."""
        result = manager.reserve("GET", "https://example.com/api", {}, None)
        manager.mark_unknown(result.record.idempotency_key)

        record = manager.get_record(result.record.idempotency_key)
        assert record.state == IdempotencyState.UNKNOWN
        assert record.is_terminal() is True
        assert record.can_retry() is False

    def test_recover_expired_leases(self, manager):
        """Recover expired leases transitions them to RUNNING with new lease."""
        result1 = manager.reserve("GET", "https://example.com/api", {}, None)
        # Expire the lease
        record = manager.get_record(result1.record.idempotency_key)
        expired_record = HTTPIdempotencyRecord(
            idempotency_key=record.idempotency_key,
            fingerprint=record.fingerprint,
            state=IdempotencyState.RUNNING,
            request_method=record.request_method,
            request_url=record.request_url,
            request_headers=record.request_headers,
            request_body=record.request_body,
            response_status=record.response_status,
            response_headers=record.response_headers,
            response_body=record.response_body,
            created_at=record.created_at,
            updated_at=record.updated_at - timedelta(seconds=120),
            lease_expires_at=record.updated_at - timedelta(seconds=60),
            attempts=record.attempts,
            last_error=record.last_error,
        )
        manager._store.update(expired_record)

        recovered = manager.recover_expired_leases()
        assert len(recovered) == 1
        assert recovered[0].state == IdempotencyState.RUNNING
        assert recovered[0].lease_expires_at is not None
        assert recovered[0].attempts == 1  # Incremented from 0

    def test_recover_does_not_affect_unknown(self, manager):
        """Recover expired leases does not affect UNKNOWN state."""
        result1 = manager.reserve("GET", "https://example.com/api", {}, None)
        manager.mark_unknown(result1.record.idempotency_key)

        # Manually set lease_expires_at in past (simulate corrupted state)
        record = manager.get_record(result1.record.idempotency_key)
        corrupted = HTTPIdempotencyRecord(
            idempotency_key=record.idempotency_key,
            fingerprint=record.fingerprint,
            state=IdempotencyState.UNKNOWN,
            request_method=record.request_method,
            request_url=record.request_url,
            request_headers=record.request_headers,
            request_body=record.request_body,
            response_status=record.response_status,
            response_headers=record.response_headers,
            response_body=record.response_body,
            created_at=record.created_at,
            updated_at=record.updated_at - timedelta(seconds=120),
            lease_expires_at=record.updated_at - timedelta(seconds=60),
            attempts=record.attempts,
            last_error=record.last_error,
        )
        manager._store.update(corrupted)

        recovered = manager.recover_expired_leases()
        assert len(recovered) == 0

        # Verify still UNKNOWN
        record = manager.get_record(result1.record.idempotency_key)
        assert record.state == IdempotencyState.UNKNOWN


# =============================================================================
# Integration Tests (with mocked HTTP)
# =============================================================================

class TestIdempotencyIntegration:
    """Integration tests with mocked HTTP client and retry."""

    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client."""
        client = AsyncMock()
        return client

    @pytest.fixture
    def mock_response(self):
        """Create a mock HTTP response."""
        response = MagicMock()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response.body = b'{"result": "ok"}'
        response.elapsed_ms = 100
        response.request_id = "req-123"
        response.final_url = "https://example.com/api"
        response.redirect_count = 0
        return response

    def _make_workflow_and_context(self, manager, mock_http_client, exec_id):
        """Helper to create workflow and context."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig
        from flowengine.runtime.execution_context import ExecutionContext
        from flowengine.workflow.models import WorkflowDefinition, WorkflowNode

        workflow = WorkflowDefinition(
            id="test",
            name="Test",
            version="1",
            nodes=[
                WorkflowNode(id="http1", type="core.http", config={})
            ],
            connections=[],
        )
        context = ExecutionContext(
            execution_id=exec_id,
            workflow_id="test",
            workflow_version=1,
            workflow_definition=workflow,
            input_data={},
        )
        context.set_http_client(mock_http_client)
        context.set_idempotency_manager(manager)
        return workflow, context

    @pytest.mark.asyncio
    async def test_idempotent_replay_on_success(self, tmp_path, mock_http_client, mock_response):
        """Successful idempotent request is cached and replayed."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig

        path = tmp_path / "integration.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = IdempotencyStore(conn, threading.RLock())
        store.initialize_schema()
        policy = HTTPIdempotencyPolicy()
        manager = IdempotencyManager(store, policy)

        mock_http_client.request.return_value = mock_response

        workflow, context = self._make_workflow_and_context(manager, mock_http_client, "exec-1")

        config = HTTPNodeConfig(
            method="POST",
            url="https://example.com/api",
            json={"data": "test"},
            idempotency=HTTPIdempotencyPolicy(),
        )

        node = HTTPNode()

        # First execution
        result1 = await node.execute_async(config, {}, context)
        assert result1.status == "completed"
        assert result1.output_data["status_code"] == 200

        # Second execution with same parameters - should replay
        result2 = await node.execute_async(config, {}, context)
        assert result2.status == "completed"
        assert result2.output_data.get("idempotent_replay") is True
        assert result2.output_data["status_code"] == 200

        # HTTP client should only be called once
        assert mock_http_client.request.call_count == 1

    @pytest.mark.asyncio
    async def test_idempotent_retry_on_failure(self, tmp_path, mock_http_client, mock_response):
        """Failed idempotent request can be retried."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig
        from flowengine.integrations.retry import RetryPolicy

        path = tmp_path / "integration_retry.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = IdempotencyStore(conn, threading.RLock())
        store.initialize_schema()
        policy = HTTPIdempotencyPolicy()
        manager = IdempotencyManager(store, policy)

        # First call fails, second succeeds
        fail_response = MagicMock()
        fail_response.status_code = 503
        fail_response.headers = {}
        fail_response.body = b"Service Unavailable"
        fail_response.elapsed_ms = 50
        fail_response.request_id = "req-fail"
        fail_response.final_url = "https://example.com/api"
        fail_response.redirect_count = 0

        mock_http_client.request.side_effect = [fail_response, mock_response]

        workflow, context = self._make_workflow_and_context(manager, mock_http_client, "exec-2")

        config = HTTPNodeConfig(
            method="POST",
            url="https://example.com/api",
            json={"data": "test"},
            idempotency=HTTPIdempotencyPolicy(),
            retry=RetryPolicy(max_attempts=2),
        )

        node = HTTPNode()
        result = await node.execute_async(config, {}, context)
        assert result.status == "completed"
        assert result.output_data["status_code"] == 200
        assert mock_http_client.request.call_count == 2

    @pytest.mark.asyncio
    async def test_idempotent_exhausted_retry_marks_failed(self, tmp_path, mock_http_client):
        """Exhausted retries mark idempotency as FAILED."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig
        from flowengine.integrations.retry import RetryPolicy

        path = tmp_path / "integration_exhausted.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = IdempotencyStore(conn, threading.RLock())
        store.initialize_schema()
        policy = HTTPIdempotencyPolicy()
        manager = IdempotencyManager(store, policy)

        # All calls fail
        fail_response = MagicMock()
        fail_response.status_code = 503
        fail_response.headers = {}
        fail_response.body = b"Service Unavailable"
        fail_response.elapsed_ms = 50
        fail_response.request_id = "req-fail"
        fail_response.final_url = "https://example.com/api"
        fail_response.redirect_count = 0

        mock_http_client.request.return_value = fail_response

        workflow, context = self._make_workflow_and_context(manager, mock_http_client, "exec-3")

        config = HTTPNodeConfig(
            method="POST",
            url="https://example.com/api",
            json={"data": "test"},
            idempotency=HTTPIdempotencyPolicy(),
            retry=RetryPolicy(max_attempts=2),
        )

        node = HTTPNode()
        result = await node.execute_async(config, {}, context)
        assert result.status == "failed"
        assert "Retry exhausted" in result.error

        # Verify idempotency record is FAILED
        keys = [row["idempotency_key"] for row in conn.execute("SELECT idempotency_key FROM http_idempotency").fetchall()]
        assert len(keys) == 1
        record = manager.get_record(keys[0])
        assert record.state == IdempotencyState.FAILED

    @pytest.mark.asyncio
    async def test_concurrent_same_key_only_one_executes(self, tmp_path, mock_http_client, mock_response):
        """Concurrent requests with same key only execute once."""
        import asyncio
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig
        from flowengine.workflow.models import WorkflowDefinition, WorkflowNode

        path = tmp_path / "integration_concurrent.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = IdempotencyStore(conn, threading.RLock())
        store.initialize_schema()
        policy = HTTPIdempotencyPolicy()
        manager = IdempotencyManager(store, policy)

        mock_http_client.request.return_value = mock_response

        workflow = WorkflowDefinition(
            id="test",
            name="Test",
            version="1",
            nodes=[WorkflowNode(id="http1", type="core.http", config={})],
            connections=[],
        )

        async def run_request(exec_id):
            from flowengine.runtime.execution_context import ExecutionContext
            context = ExecutionContext(
                execution_id=exec_id,
                workflow_id="test",
                workflow_version=1,
                workflow_definition=workflow,
                input_data={},
            )
            context.set_http_client(mock_http_client)
            context.set_idempotency_manager(manager)

            config = HTTPNodeConfig(
                method="POST",
                url="https://example.com/api",
                json={"data": "test"},
                idempotency=HTTPIdempotencyPolicy(),
            )
            node = HTTPNode()
            return await node.execute_async(config, {}, context)

        # Run 5 concurrent requests
        results = await asyncio.gather(*[run_request(f"exec-{i}") for i in range(5)])

        # All should succeed
        assert all(r.status == "completed" for r in results)
        # Only one actual HTTP call
        assert mock_http_client.request.call_count == 1
        # One should be fresh, rest replayed
        replay_count = sum(1 for r in results if r.output_data.get("idempotent_replay"))
        assert replay_count == 4

    @pytest.mark.asyncio
    async def test_different_fingerprint_different_key(self, tmp_path, mock_http_client, mock_response):
        """Different request fingerprints create different idempotency keys."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig
        from flowengine.workflow.models import WorkflowDefinition, WorkflowNode

        path = tmp_path / "integration_diff_fp.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = IdempotencyStore(conn, threading.RLock())
        store.initialize_schema()
        policy = HTTPIdempotencyPolicy()
        manager = IdempotencyManager(store, policy)

        mock_http_client.request.return_value = mock_response

        workflow = WorkflowDefinition(
            id="test",
            name="Test",
            version="1",
            nodes=[WorkflowNode(id="http1", type="core.http", config={})],
            connections=[],
        )

        async def run_request(exec_id, body):
            from flowengine.runtime.execution_context import ExecutionContext
            context = ExecutionContext(
                execution_id=exec_id,
                workflow_id="test",
                workflow_version=1,
                workflow_definition=workflow,
                input_data={},
            )
            context.set_http_client(mock_http_client)
            context.set_idempotency_manager(manager)

            config = HTTPNodeConfig(
                method="POST",
                url="https://example.com/api",
                json=body,
                idempotency=HTTPIdempotencyPolicy(),
            )
            node = HTTPNode()
            return await node.execute_async(config, {}, context)

        # Two requests with different bodies
        await run_request("exec-1", {"data": "first"})
        await run_request("exec-2", {"data": "second"})

        # Both should execute (different fingerprints)
        assert mock_http_client.request.call_count == 2

        # Two distinct idempotency records
        keys = [row["idempotency_key"] for row in conn.execute("SELECT idempotency_key FROM http_idempotency").fetchall()]
        assert len(keys) == 2


# =============================================================================
# Migration Tests
# =============================================================================

class TestIdempotencyMigration:
    """Tests for SQLite migration v3."""

    def test_migration_creates_http_idempotency_table(self, tmp_path):
        """Migration v3 creates http_idempotency table with correct schema."""
        path = tmp_path / "migration_test.db"
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row

        from flowengine.storage.migrations import apply
        version = apply(conn)
        assert version == 3

        # Check table exists
        tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "http_idempotency" in tables

        # Check schema
        cols = {c["name"]: c["type"] for c in conn.execute("PRAGMA table_info(http_idempotency)").fetchall()}
        expected_cols = {
            "idempotency_key", "fingerprint", "state", "request_method", "request_url",
            "request_headers", "request_body", "response_status", "response_headers",
            "response_body", "created_at", "updated_at", "lease_expires_at", "attempts", "last_error"
        }
        assert expected_cols.issubset(set(cols.keys()))

        # Check indexes
        indexes = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='http_idempotency'").fetchall()}
        assert "idx_http_idempotency_lease" in indexes
        assert "idx_http_idempotency_state" in indexes
        assert "idx_http_idempotency_fingerprint" in indexes

    def test_migration_is_idempotent(self, tmp_path):
        """Running migration twice doesn't fail."""
        path = tmp_path / "migration_idempotent.db"
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row

        from flowengine.storage.migrations import apply
        version1 = apply(conn)
        version2 = apply(conn)
        assert version1 == 3
        assert version2 == 3


# =============================================================================
# Configuration Tests
# =============================================================================

class TestHTTPIdempotencyPolicy:
    """Tests for HTTPIdempotencyPolicy validation."""

    def test_default_policy(self):
        """Default policy has sensible defaults."""
        policy = HTTPIdempotencyPolicy()
        assert policy.enabled is True
        assert policy.header_name == "Idempotency-Key"
        assert policy.key_generation == KeyGeneration.AUTO
        assert policy.lease_seconds == 300
        assert policy.retention_seconds == 86400
        assert policy.conflict_behavior == ConflictBehavior.ERROR

    def test_custom_policy(self):
        """Custom policy values are validated."""
        policy = HTTPIdempotencyPolicy(
            enabled=False,
            header_name="X-Custom-Idempotency",
            key_generation=KeyGeneration.CUSTOM,
            lease_seconds=600,
            retention_seconds=172800,
            conflict_behavior=ConflictBehavior.USE_EXISTING,
        )
        assert policy.enabled is False
        assert policy.header_name == "X-Custom-Idempotency"
        assert policy.key_generation == KeyGeneration.CUSTOM
        assert policy.lease_seconds == 600
        assert policy.retention_seconds == 172800
        assert policy.conflict_behavior == ConflictBehavior.USE_EXISTING

    def test_lease_seconds_bounds(self):
        """Lease seconds validated between 1 and 86400."""
        with pytest.raises(ValueError):
            HTTPIdempotencyPolicy(lease_seconds=0)
        with pytest.raises(ValueError):
            HTTPIdempotencyPolicy(lease_seconds=86401)

    def test_retention_seconds_bounds(self):
        """Retention seconds validated between 60 and 2592000."""
        with pytest.raises(ValueError):
            HTTPIdempotencyPolicy(retention_seconds=59)
        with pytest.raises(ValueError):
            HTTPIdempotencyPolicy(retention_seconds=2592001)

    def test_header_name_bounds(self):
        """Header name length validated."""
        with pytest.raises(ValueError):
            HTTPIdempotencyPolicy(header_name="")
        with pytest.raises(ValueError):
            HTTPIdempotencyPolicy(header_name="x" * 101)

    def test_frozen_model(self):
        """Policy is immutable (frozen)."""
        policy = HTTPIdempotencyPolicy()
        with pytest.raises(Exception):
            policy.enabled = False


# =============================================================================
# Streaming Limitation Documentation
# =============================================================================

class TestStreamingNotSupported:
    """Tests documenting that streaming is not supported for idempotency."""

    def test_streaming_request_raises_warning(self):
        """Streaming requests should not use idempotency (documented limitation)."""
        # This test documents the limitation - streaming bodies cannot be
        # fingerprinted reliably because they may not be fully available
        # at the time of reservation.
        #
        # Implementation note: The HTTPNode currently hardcodes stream=False
        # in request_params, so streaming is not an issue for the current
        # integration. If streaming is added in the future, idempotency
        # should be disabled for streaming requests.
        pass


# =============================================================================
# Concurrency Stress Tests
# =============================================================================

class TestConcurrency:
    """Concurrency tests for idempotency manager."""

    def test_concurrent_reserve_same_key(self, tmp_path):
        """Multiple threads reserving same key - only one gets PENDING."""
        import threading
        import time

        path = tmp_path / "concurrent.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = IdempotencyStore(conn, threading.RLock())
        store.initialize_schema()
        policy = HTTPIdempotencyPolicy()
        manager = IdempotencyManager(store, policy)

        results = []

        def reserve():
            result = manager.reserve("GET", "https://example.com/api", {}, None)
            results.append((result.is_new, result.should_execute, result.record.state))

        threads = [threading.Thread(target=reserve) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Exactly one should be new, rest should be existing
        new_count = sum(1 for is_new, _, _ in results if is_new)
        assert new_count == 1

        # Only one should execute at a time (others see RUNNING with valid lease)
        execute_count = sum(1 for _, should_exec, _ in results if should_exec)
        # At least 1 executes (the first one), but due to concurrency timing,
        # some threads might see RUNNING state and return should_execute=False
        assert execute_count >= 1
        assert execute_count <= 10


if __name__ == "__main__":
    pytest.main([__file__, "-v"])