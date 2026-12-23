from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from dataclasses import dataclass

from flowengine.integrations.idempotency.fingerprint import (
    compute_fingerprint,
    generate_idempotency_key,
)
from flowengine.integrations.idempotency.models import (
    ConflictBehavior,
    HTTPIdempotencyPolicy,
    HTTPIdempotencyRecord,
    IdempotencyResult,
    IdempotencyState,
)
from flowengine.integrations.idempotency.store import IdempotencyStore

logger = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class ReservationResult:
    """Result of attempting to reserve an idempotency key."""

    record: HTTPIdempotencyRecord
    is_new: bool
    should_execute: bool
    conflict: bool = False


class IdempotencyManager:
    """
    Manages HTTP idempotency with atomic reservations and state transitions.

    Provides:
    - Atomic reservation of idempotency keys
    - Fingerprint-based deduplication with conflict detection
    - Lease-based RUNNING state with expiry handling
    - Conservative failure handling (UNKNOWN blocks auto-retry)
    - Thread-safe operations using SQLite BEGIN IMMEDIATE
    """

    def __init__(
        self,
        store: IdempotencyStore,
        policy: HTTPIdempotencyPolicy,
    ):
        self._store = store
        self._policy = policy

    def reserve(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | str | None,
        credential_ref: str | None = None,
        custom_key: str | None = None,
    ) -> ReservationResult:
        """
        Atomically reserve an idempotency key for a request.

        This is the main entry point. It will:
        1. Generate or extract the idempotency key
        2. Compute the request fingerprint
        3. Check for existing record
        4. Handle conflicts based on policy
        5. Create or transition record appropriately

        Returns:
            ReservationResult with record, whether it's new, and whether to execute
        """
        # Generate idempotency key
        idempotency_key = generate_idempotency_key(
            self._policy,
            method,
            url,
            headers,
            body,
            credential_ref,
            custom_key,
        )

        # Compute fingerprint
        fingerprint = compute_fingerprint(method, url, headers, body, credential_ref)

        # Try to get existing record
        existing = self._store.get(idempotency_key)

        if existing is None:
            # No existing record - create new PENDING
            record = HTTPIdempotencyRecord.create_pending(
                idempotency_key=idempotency_key,
                fingerprint=fingerprint,
                request_method=method,
                request_url=url,
                request_headers=headers,
                request_body=body.encode("utf-8") if isinstance(body, str) else body,
                lease_seconds=self._policy.lease_seconds,
            )
            inserted = self._store.insert(record)
            if not inserted:
                # Race condition - another thread inserted, retry get
                existing = self._store.get(idempotency_key)
                if existing is None:
                    raise RuntimeError("Failed to insert or retrieve idempotency record")
                return self._handle_existing(existing, fingerprint)
            return ReservationResult(
                record=record,
                is_new=True,
                should_execute=True,
            )

        # Existing record found - handle based on state and fingerprint
        return self._handle_existing(existing, fingerprint)

    def _handle_existing(
        self, existing: HTTPIdempotencyRecord, fingerprint: str
    ) -> ReservationResult:
        """Handle an existing idempotency record."""
        # Check fingerprint match
        if existing.fingerprint != fingerprint:
            # Fingerprint conflict - same key, different request
            if self._policy.conflict_behavior == ConflictBehavior.ERROR:
                raise ValueError(
                    f"Idempotency key conflict: key '{existing.idempotency_key}' "
                    f"already used for different request (fingerprint mismatch)"
                )
            # USE_EXISTING: return existing record, don't execute
            return ReservationResult(
                record=existing,
                is_new=False,
                should_execute=False,
                conflict=True,
            )

        # Fingerprint matches - handle by state
        if existing.state == IdempotencyState.PENDING:
            # Transition to RUNNING
            return self._transition_to_running(existing)

        elif existing.state == IdempotencyState.RUNNING:
            if existing.is_lease_expired():
                # Lease expired - can retry, transition to RUNNING with new lease
                logger.warning(
                    "Idempotency lease expired for key %s, allowing retry",
                    existing.idempotency_key,
                )
                return self._transition_to_running(existing)
            else:
                # Still running - don't execute, return existing
                return ReservationResult(
                    record=existing,
                    is_new=False,
                    should_execute=False,
                )

        elif existing.state == IdempotencyState.SUCCEEDED:
            # Already succeeded - return cached response, don't execute
            return ReservationResult(
                record=existing,
                is_new=False,
                should_execute=False,
            )

        elif existing.state == IdempotencyState.FAILED:
            # Previous attempt failed - can retry, transition to RUNNING
            return self._transition_to_running(existing)

        elif existing.state == IdempotencyState.UNKNOWN:
            # UNKNOWN state - NEVER auto-retry, requires manual intervention
            logger.warning(
                "Idempotency key %s in UNKNOWN state, blocking auto-retry",
                existing.idempotency_key,
            )
            return ReservationResult(
                record=existing,
                is_new=False,
                should_execute=False,
            )

        # Should not reach here
        raise RuntimeError(f"Unexpected idempotency state: {existing.state}")

    def _transition_to_running(self, record: HTTPIdempotencyRecord) -> ReservationResult:
        """Transition record to RUNNING state with new lease."""
        new_record = record.to_running(self._policy.lease_seconds)
        updated = self._store.update(new_record)
        if not updated:
            # Race condition - retry
            current = self._store.get(record.idempotency_key)
            if current is None:
                raise RuntimeError("Idempotency record disappeared during transition")
            return self._handle_existing(current, record.fingerprint)
        return ReservationResult(
            record=new_record,
            is_new=False,
            should_execute=True,
        )

    def mark_succeeded(
        self,
        idempotency_key: str,
        response_status: int,
        response_headers: dict[str, str],
        response_body: bytes | None,
    ) -> HTTPIdempotencyRecord | None:
        """Mark an idempotency record as succeeded with response."""
        record = self._store.get(idempotency_key)
        if record is None:
            return None

        if record.state not in (IdempotencyState.RUNNING, IdempotencyState.PENDING):
            logger.warning(
                "Attempted to mark succeeded but record in state %s: %s",
                record.state,
                idempotency_key,
            )
            return record

        new_record = record.to_succeeded(response_status, response_headers, response_body)
        updated = self._store.update(new_record)
        if not updated:
            return self._store.get(idempotency_key)
        return new_record

    def mark_failed(self, idempotency_key: str, error: str) -> HTTPIdempotencyRecord | None:
        """Mark an idempotency record as failed."""
        record = self._store.get(idempotency_key)
        if record is None:
            return None

        if record.state not in (IdempotencyState.RUNNING, IdempotencyState.PENDING):
            logger.warning(
                "Attempted to mark failed but record in state %s: %s",
                record.state,
                idempotency_key,
            )
            return record

        new_record = record.to_failed(error)
        updated = self._store.update(new_record)
        if not updated:
            return self._store.get(idempotency_key)
        return new_record

    def mark_unknown(self, idempotency_key: str) -> HTTPIdempotencyRecord | None:
        """Mark an idempotency record as UNKNOWN (terminal, blocks retry)."""
        record = self._store.get(idempotency_key)
        if record is None:
            return None

        new_record = record.to_unknown()
        updated = self._store.update(new_record)
        if not updated:
            return self._store.get(idempotency_key)
        return new_record

    def get_record(self, idempotency_key: str) -> HTTPIdempotencyRecord | None:
        """Get idempotency record by key."""
        return self._store.get(idempotency_key)

    def cleanup_expired(self) -> int:
        """Clean up expired records based on retention policy."""
        return self._store.delete_expired(self._policy.retention_seconds)

    def recover_expired_leases(self) -> list[HTTPIdempotencyRecord]:
        """
        Recover records with expired leases.

        Transitions RUNNING records with expired leases back to RUNNING
        with new leases (allowing retry). Does NOT affect UNKNOWN state.
        """
        expired = self._store.get_expired_leases()
        recovered = []
        for record in expired:
            new_record = record.to_running(self._policy.lease_seconds)
            if self._store.update(new_record):
                recovered.append(new_record)
        return recovered