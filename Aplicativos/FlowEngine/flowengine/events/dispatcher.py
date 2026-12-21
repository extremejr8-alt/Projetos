"""
Event dispatcher for FlowEngine.

Responsibility: forward persisted events to registered handlers.
This is origin-agnostic — it does not know where events come from,
only that they should be delivered to the appropriate consumer.

Key design points:
- Handler registration is origin-agnostic (any source can be matched).
- Failures in one handler do not prevent other handlers from firing.
- Events are marked 'processing' before dispatch; if all handlers fail,
  the event is marked 'failed' and can be retried later.
- Recovery: events with status 'processing' after a graceful shutdown
  are reset to 'received' on restart.
- No automatic workflow execution when execution.enabled is false.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, List, Optional

from flowengine.events.models import NormalizedEvent, mask_sensitive_event

logger = logging.getLogger("flowengine.events.dispatcher")

# -- Handler type --


HandlerCallback = Callable[[NormalizedEvent], Any]
"""Callback signature: receives a NormalizedEvent and returns Any (usually None or a coroutine)."""


class EventDispatcher:
    """Manage registered handlers and dispatch events to them."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[HandlerCallback]] = {}  # event_type -> [callbacks]
        self._source_handlers: dict[str, list[HandlerCallback]] = {}  # source -> [callbacks]
        self._default_handlers: list[HandlerCallback] = []  # catch-all

    # -- Registration --

    def register(self, event_type: str | None, source: str | None, callback: HandlerCallback) -> None:
        """Register a callback for *event_type* and/or *source*.

        - If *event_type* is given, the callback fires for events of that type.
        - If *source* is given, the callback fires for events from that source.
        - If both are None, the callback is a catch-all (fires for every event).
        """
        if event_type is not None:
            self._handlers.setdefault(event_type, []).append(callback)
        if source is not None:
            self._source_handlers.setdefault(source, []).append(callback)
        if event_type is None and source is None:
            self._default_handlers.append(callback)

    def unregister(self, event_type: str | None, source: str | None, callback: HandlerCallback) -> None:
        """Remove a previously registered callback."""
        if event_type is not None:
            lst = self._handlers.get(event_type, [])
            if callback in lst:
                lst.remove(callback)
        if source is not None:
            lst = self._source_handlers.get(source, [])
            if callback in lst:
                lst.remove(callback)
        if event_type is None and source is None:
            if callback in self._default_handlers:
                self._default_handlers.remove(callback)

    # -- Dispatch --

    def dispatch(self, event: NormalizedEvent) -> dict[str, Any]:
        """Dispatch *event* to all matching handlers.

        Returns a summary dict:
            {
                "delivered": int,
                "failed": int,
                "event_type": str,
                "source": str,
            }
        """
        event = mask_sensitive_event(event)
        delivered = 0
        failed = 0
        error_messages: list[str] = []

        # Determine which handler groups to use
        types: list[str] = []
        sources: list[str] = []

        if event.event_type and event.event_type in self._handlers:
            types.append(event.event_type)
        if event.source and event.source in self._source_handlers:
            sources.append(event.source)
        if not types and not sources:
            # No specific match; try default catch-all
            callbacks = self._default_handlers
            for cb in callbacks:
                try:
                    cb(event)
                    delivered += 1
                except Exception as exc:
                    failed += 1
                    error_messages.append(f"default: {exc}")
            return {"delivered": delivered, "failed": failed, "event_type": event.event_type, "source": event.source}

        # Dispatch to type-specific handlers
        for etype in types:
            callbacks = self._handlers.get(etype, [])
            for cb in callbacks:
                try:
                    cb(event)
                    delivered += 1
                except Exception as exc:
                    failed += 1
                    error_messages.append(f"{etype}: {exc}")

        # Dispatch to source-specific handlers
        for src in sources:
            callbacks = self._source_handlers.get(src, [])
            for cb in callbacks:
                try:
                    cb(event)
                    delivered += 1
                except Exception as exc:
                    failed += 1
                    error_messages.append(f"{src}: {exc}")

        # Also dispatch to default catch-all if no specific match occurred
        if not types and not sources:
            # Already handled above via early return
            pass
        elif not types:
            # Only sources matched; also try defaults
            for cb in self._default_handlers:
                try:
                    cb(event)
                    delivered += 1
                except Exception as exc:
                    failed += 1
                    error_messages.append(f"default: {exc}")

        return {
            "delivered": delivered,
            "failed": failed,
            "event_type": event.event_type,
            "source": event.source,
            "errors": error_messages,
        }