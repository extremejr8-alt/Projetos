from __future__ import annotations

import random
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RetryCondition(str, Enum):
    """Conditions that trigger a retry attempt."""

    NETWORK_ERROR = "network_error"
    TIMEOUT = "timeout"
    HTTP_429 = "http_429"
    HTTP_5XX = "http_5xx"


class RetryPolicy(BaseModel):
    """
    Immutable retry policy configuration.

    Defines when and how to retry failed HTTP operations.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_attempts: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Total number of attempts including the first one",
    )
    initial_delay_seconds: float = Field(
        default=1.0,
        ge=0.0,
        le=300.0,
        description="Initial delay before first retry",
    )
    max_delay_seconds: float = Field(
        default=60.0,
        ge=0.0,
        le=3600.0,
        description="Maximum delay between retries",
    )
    backoff_multiplier: float = Field(
        default=2.0,
        ge=1.0,
        le=10.0,
        description="Exponential backoff multiplier",
    )
    jitter: bool = Field(
        default=True,
        description="Enable Full Jitter (random uniform 0 to calculated delay)",
    )
    retry_on: tuple[RetryCondition, ...] = Field(
        default=(RetryCondition.NETWORK_ERROR, RetryCondition.TIMEOUT, RetryCondition.HTTP_429, RetryCondition.HTTP_5XX),
        description="Conditions that allow a retry",
    )
    respect_retry_after: bool = Field(
        default=True,
        description="Respect Retry-After header from server responses",
    )

    @field_validator("max_delay_seconds")
    @classmethod
    def validate_max_delay(cls, v: float, info: Any) -> float:
        if info.data.get("initial_delay_seconds", 0) > v:
            raise ValueError("max_delay_seconds must be >= initial_delay_seconds")
        return v

    @field_validator("retry_on")
    @classmethod
    def validate_retry_on(cls, v: tuple[RetryCondition, ...]) -> tuple[RetryCondition, ...]:
        if not v:
            raise ValueError("retry_on must contain at least one condition")
        return v


def calculate_delay(
    attempt: int,
    policy: RetryPolicy,
    *,
    random_func: Any | None = None,
) -> float:
    """
    Calculate delay for a given attempt number.

    Args:
        attempt: 1-based attempt number (1 = first retry after initial failure)
        policy: RetryPolicy configuration
        random_func: Optional function to generate random values (for testing)

    Returns:
        Delay in seconds, capped at max_delay_seconds
    """
    if attempt <= 0:
        return 0.0

    # Exponential backoff: initial_delay * multiplier^(attempt - 1)
    delay = policy.initial_delay_seconds * (policy.backoff_multiplier ** (attempt - 1))
    delay = min(delay, policy.max_delay_seconds)

    if policy.jitter:
        # Full Jitter: random uniform in [0, delay]
        rand = random_func or random.random
        delay = rand() * delay

    return delay


def parse_retry_after(header_value: str | None, max_delay: float) -> float | None:
    """
    Parse Retry-After header value.

    Supports two formats:
    - Seconds (integer): "120"
    - HTTP-date: "Wed, 21 Oct 2015 07:28:00 GMT"

    Args:
        header_value: The Retry-After header value
        max_delay: Maximum allowed delay (capped)

    Returns:
        Delay in seconds, or None if header is invalid/missing
    """
    if not header_value:
        return None

    header_value = header_value.strip()
    if not header_value:
        return None

    # Try parsing as seconds (integer)
    try:
        seconds = int(header_value)
        if seconds < 0:
            return 0.0
        return min(float(seconds), max_delay)
    except ValueError:
        pass

    # Try parsing as HTTP-date
    try:
        from email.utils import parsedate_to_datetime
        retry_date = parsedate_to_datetime(header_value)
        import datetime
        now = datetime.datetime.now(datetime.timezone.utc)
        delta = retry_date - now
        seconds = delta.total_seconds()
        if seconds <= 0:
            return 0.0
        return min(seconds, max_delay)
    except Exception:
        pass

    # Invalid format
    return None


def is_retryable_exception(exc: BaseException, policy: RetryPolicy) -> bool:
    """
    Check if an exception is retryable according to the policy.

    Args:
        exc: The exception to check
        policy: RetryPolicy configuration

    Returns:
        True if the exception should trigger a retry
    """
    from flowengine.integrations.http.exceptions import (
        ConnectionError,
        ConnectionTimeoutError,
        ReadTimeoutError,
        WriteTimeoutError,
        TotalTimeoutError,
        TLSError,
    )

    # Network errors
    if RetryCondition.NETWORK_ERROR in policy.retry_on:
        if isinstance(exc, (ConnectionError, ConnectionTimeoutError, TLSError)):
            return True

    # Timeouts
    if RetryCondition.TIMEOUT in policy.retry_on:
        if isinstance(exc, (ReadTimeoutError, WriteTimeoutError, TotalTimeoutError)):
            return True

    return False


def is_retryable_response(response: Any, policy: RetryPolicy) -> bool:
    """
    Check if an HTTP response is retryable according to the policy.

    Args:
        response: HTTPResponse object with status_code attribute
        policy: RetryPolicy configuration

    Returns:
        True if the response should trigger a retry
    """
    if not hasattr(response, "status_code"):
        return False

    status = response.status_code

    # HTTP 429
    if RetryCondition.HTTP_429 in policy.retry_on and status == 429:
        return True

    # HTTP 5xx
    if RetryCondition.HTTP_5XX in policy.retry_on and 500 <= status <= 599:
        return True

    return False