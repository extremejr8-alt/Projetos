from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class TimeoutConfig(BaseModel):
    """Timeout configuration for HTTP operations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    connect: float = Field(default=10.0, ge=0.1, le=300.0)
    read: float = Field(default=30.0, ge=0.1, le=3600.0)
    write: float = Field(default=30.0, ge=0.1, le=3600.0)
    pool: float = Field(default=10.0, ge=0.1, le=300.0)
    total: float | None = Field(default=60.0, ge=0.1, le=7200.0)


class HTTPRequest(BaseModel):
    """HTTP request model."""

    model_config = ConfigDict(extra="forbid")

    method: str = Field(pattern=r"^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)$")
    url: str = Field(min_length=1, max_length=2048)
    headers: dict[str, str] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)
    json: Any = None
    data: Any = None
    timeout: TimeoutConfig = Field(default_factory=TimeoutConfig)
    credential_ref: str | None = None
    follow_redirects: bool = True
    max_redirects: int = Field(default=10, ge=0, le=50)
    max_body_size: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    stream: bool = False

    def __init__(self, **data: Any) -> None:
        super().__init__(**data)
        object.__setattr__(self, "request_id", uuid4().hex[:16])


@dataclass(frozen=True, slots=True)
class HTTPResponse:
    """HTTP response model."""

    status_code: int
    headers: dict[str, str]
    body: Any
    elapsed_ms: int
    request_id: str
    final_url: str
    redirect_count: int = 0

    def __repr__(self) -> str:
        return f"HTTPResponse(status={self.status_code}, url={self.final_url}, elapsed={self.elapsed_ms}ms)"


@dataclass(frozen=True, slots=True)
class AuthConfig:
    """Authentication configuration derived from credentials."""

    type: str  # "bearer", "basic", "api_key", "custom"
    value: dict[str, Any]
    header_name: str = "Authorization"
    protected_headers: tuple[str, ...] = ("authorization", "x-api-key", "proxy-authorization")

    def __post_init__(self) -> None:
        # Normalize protected headers to lowercase
        object.__setattr__(
            self,
            "protected_headers",
            tuple(h.lower() for h in self.protected_headers),
        )

    def is_protected_header(self, header: str) -> bool:
        """Check if a header is protected (cannot be overridden by workflow)."""
        return header.lower() in self.protected_headers


class HTTPClientConfig(BaseModel):
    """HTTP client configuration from admin settings."""

    model_config = ConfigDict(extra="forbid")

    max_connections: int = Field(default=100, ge=1, le=1000)
    max_keepalive_connections: int = Field(default=20, ge=1, le=500)
    keepalive_expiry: float = Field(default=30.0, ge=1.0, le=3600.0)
    default_timeout: TimeoutConfig = Field(default_factory=TimeoutConfig)
    max_body_size: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    max_redirects: int = Field(default=10, ge=0, le=50)
    allow_private_ips: bool = Field(default=False)
    trust_env_proxies: bool = Field(default=False)