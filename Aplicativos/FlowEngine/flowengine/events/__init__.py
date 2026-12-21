"""
Event package for FlowEngine.

Submodules:
    models  — NormalizedEvent dataclass and masking utilities
    repositories  — SQLite persistence (EventRepositories)
    dispatcher  — Event dispatching to registered handlers
    webhook  — FastAPI webhook receiver endpoint
"""

from __future__ import annotations

__all__: list[str] = ["models", "repositories", "dispatcher", "webhook"]