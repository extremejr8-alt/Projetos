"""
Event dispatcher for FlowEngine.

Responsibility: forward persisted events to registered handlers.
This is origin-agnostic — it does not know where events come from,
only that they should be delivered to the appropriate consumer.

Key design points:
- Handler registration supports exact (source, event_type), event_type, source, or catch-all.
- Supports both synchronous and asynchronous (async def) handlers.
- Failures in one handler do not prevent other handlers from firing.
- Thread-safe registration, unregistration, clear, and snapshot dispatch.
- No automatic workflow execution when execution.enabled is false.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import inspect
import logging
import threading
from typing import Any, Callable

from flowengine.events.models import NormalizedEvent, mask_sensitive_event

logger = logging.getLogger("flowengine.events.dispatcher")

HandlerCallback = Callable[[NormalizedEvent], Any]
"""Callback signature: receives a NormalizedEvent and returns Any (usually None or a coroutine)."""


class EventDispatcher:
    """Manage registered handlers and dispatch events to them."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._pair_handlers: dict[tuple[str, str], list[HandlerCallback]] = {}
        self._handlers: dict[str, list[HandlerCallback]] = {}
        self._source_handlers: dict[str, list[HandlerCallback]] = {}
        self._default_handlers: list[HandlerCallback] = []

    # -- Registration --

    def register(self, event_type: str | None, source: str | None, callback: HandlerCallback) -> None:
        """Register a callback for *event_type* and/or *source*.

        - If both *event_type* and *source* are given, the callback fires only
          when both match.
        - If only *event_type* is given, the callback fires for events of that type.
        - If only *source* is given, the callback fires for events from that source.
        - If both are None, the callback is a catch-all (fires when no specific handler matches).
        """
        with self._lock:
            if event_type is not None and source is not None:
                self._pair_handlers.setdefault((source, event_type), []).append(callback)
            elif event_type is not None:
                self._handlers.setdefault(event_type, []).append(callback)
            elif source is not None:
                self._source_handlers.setdefault(source, []).append(callback)
            else:
                self._default_handlers.append(callback)

    def unregister(self, event_type: str | None, source: str | None, callback: HandlerCallback) -> None:
        """Remove a previously registered callback."""
        with self._lock:
            if event_type is not None and source is not None:
                lst = self._pair_handlers.get((source, event_type), [])
                if callback in lst:
                    lst.remove(callback)
            elif event_type is not None:
                lst = self._handlers.get(event_type, [])
                if callback in lst:
                    lst.remove(callback)
            elif source is not None:
                lst = self._source_handlers.get(source, [])
                if callback in lst:
                    lst.remove(callback)
            else:
                if callback in self._default_handlers:
                    self._default_handlers.remove(callback)

    def clear(self) -> None:
        """Remove all registered handlers."""
        with self._lock:
            self._pair_handlers.clear()
            self._handlers.clear()
            self._source_handlers.clear()
            self._default_handlers.clear()

    def _collect_targets(self, event: NormalizedEvent) -> list[tuple[str, HandlerCallback]]:
        """Snapshot matching (label, callback) pairs under lock."""
        with self._lock:
            targets: list[tuple[str, HandlerCallback]] = []
            pair_cbs = self._pair_handlers.get((event.source, event.event_type), []) if (event.source and event.event_type) else []
            type_cbs = self._handlers.get(event.event_type, []) if event.event_type else []
            source_cbs = self._source_handlers.get(event.source, []) if event.source else []

            for cb in pair_cbs:
                targets.append((f"{event.source}:{event.event_type}", cb))
            for cb in type_cbs:
                targets.append((event.event_type, cb))
            for cb in source_cbs:
                targets.append((event.source, cb))

            if not pair_cbs and not type_cbs:
                for cb in self._default_handlers:
                    targets.append(("default", cb))
            return targets

    @staticmethod
    def _run_coroutine_sync(coro: Any) -> Any:
        """Run a coroutine synchronously, even if an event loop is already running in this thread."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(coro)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()

    # -- Dispatch --

    def dispatch(self, event: NormalizedEvent) -> dict[str, Any]:
        """Dispatch *event* synchronously to all matching sync and async handlers."""
        masked_event = mask_sensitive_event(event)
        targets = self._collect_targets(masked_event)

        delivered = 0
        failed = 0
        error_messages: list[str] = []

        for label, cb in targets:
            try:
                result = cb(masked_event)
                if inspect.isawaitable(result):
                    self._run_coroutine_sync(result)
                delivered += 1
            except Exception as exc:
                failed += 1
                error_messages.append(f"{label}: {exc}")
                logger.exception("Handler '%s' failed for event '%s'", label, masked_event.event_id)

        return {
            "delivered": delivered,
            "failed": failed,
            "event_type": masked_event.event_type,
            "source": masked_event.source,
            "errors": error_messages,
        }

    async def adispatch(self, event: NormalizedEvent) -> dict[str, Any]:
        """Dispatch *event* asynchronously to all matching sync and async handlers."""
        masked_event = mask_sensitive_event(event)
        targets = self._collect_targets(masked_event)

        delivered = 0
        failed = 0
        error_messages: list[str] = []

        for label, cb in targets:
            try:
                result = cb(masked_event)
                if inspect.isawaitable(result):
                    await result
                delivered += 1
            except Exception as exc:
                failed += 1
                error_messages.append(f"{label}: {exc}")
                logger.exception("Handler '%s' failed for event '%s'", label, masked_event.event_id)

        return {
            "delivered": delivered,
            "failed": failed,
            "event_type": masked_event.event_type,
            "source": masked_event.source,
            "errors": error_messages,
        }
