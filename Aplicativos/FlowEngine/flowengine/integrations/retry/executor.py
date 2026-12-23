from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from flowengine.integrations.retry.policy import (
    RetryPolicy,
    calculate_delay,
    is_retryable_exception,
    is_retryable_response,
    parse_retry_after,
)

T = TypeVar("T")


class RetryExhaustedError(Exception):
    """Raised when all retry attempts are exhausted."""

    def __init__(
        self,
        message: str,
        *,
        attempts: int,
        last_exception: BaseException | None = None,
        last_response: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.last_exception = last_exception
        self.last_response = last_response


class RetryExecutor:
    """
    Asynchronous retry executor with configurable policy.

    Decoupled from HTTP client - works with any async operation that
    returns a response with status_code or raises exceptions.
    """

    def __init__(
        self,
        policy: RetryPolicy,
        *,
        sleep_func: Callable[[float], Awaitable[None]] | None = None,
        time_func: Callable[[], float] | None = None,
    ) -> None:
        """
        Initialize the retry executor.

        Args:
            policy: RetryPolicy configuration
            sleep_func: Async sleep function (for testing, defaults to asyncio.sleep)
            time_func: Time function (for testing, defaults to time.monotonic)
        """
        self._policy = policy
        self._sleep = sleep_func or asyncio.sleep
        self._time = time_func or time.monotonic

    @property
    def policy(self) -> RetryPolicy:
        return self._policy

    async def execute_with_retry(
        self,
        operation: Callable[[], Awaitable[T]],
        *,
        idempotency_key: str | None = None,
        on_retry: Callable[[int, BaseException | None, Any | None], Awaitable[None] | None] | None = None,
    ) -> T:
        """
        Execute an operation with retry logic.

        Args:
            operation: Async callable to execute
            idempotency_key: Optional idempotency key to pass to operation
            on_retry: Optional callback invoked before each retry (attempt, exception, response)

        Returns:
            The result of the successful operation

        Raises:
            RetryExhaustedError: If all attempts are exhausted
            Exception: Non-retryable exceptions are propagated immediately
        """
        last_exception: BaseException | None = None
        last_response: Any | None = None

        for attempt in range(1, self._policy.max_attempts + 1):
            try:
                # Execute the operation
                result = await operation()

                # Check if result is a retryable response
                if is_retryable_response(result, self._policy):
                    last_response = result

                    # Check for Retry-After header
                    delay = self._calculate_retry_delay(attempt, result)

                    # If this was the last attempt, raise
                    if attempt >= self._policy.max_attempts:
                        raise RetryExhaustedError(
                            f"Retry exhausted after {attempt} attempts. Last response: HTTP {result.status_code}",
                            attempts=attempt,
                            last_response=result,
                        )

                    # Call on_retry callback if provided
                    if on_retry:
                        await self._call_on_retry(on_retry, attempt, None, result)

                    # Wait before retry
                    await self._sleep(delay)
                    continue

                # Success - return result
                return result

            except BaseException as e:
                last_exception = e

                # Check if exception is retryable
                if not is_retryable_exception(e, self._policy):
                    # Non-retryable exception - propagate immediately
                    raise

                # If this was the last attempt, raise RetryExhaustedError
                if attempt >= self._policy.max_attempts:
                    raise RetryExhaustedError(
                        f"Retry exhausted after {attempt} attempts. Last error: {e}",
                        attempts=attempt,
                        last_exception=e,
                    ) from e

                # Call on_retry callback if provided
                if on_retry:
                    await self._call_on_retry(on_retry, attempt, e, None)

                # Calculate delay and wait
                delay = calculate_delay(attempt, self._policy)
                await self._sleep(delay)

        # Should not reach here, but just in case
        raise RetryExhaustedError(
            f"Retry exhausted after {self._policy.max_attempts} attempts",
            attempts=self._policy.max_attempts,
            last_exception=last_exception,
            last_response=last_response,
        )

    def _calculate_retry_delay(self, attempt: int, response: Any) -> float:
        """Calculate delay for retry, considering Retry-After header."""
        delay = calculate_delay(attempt, self._policy)

        if self._policy.respect_retry_after:
            # Check for Retry-After header
            retry_after = None
            if hasattr(response, "headers"):
                headers = response.headers
                # Headers might be dict with string keys
                for key in ("retry-after", "Retry-After"):
                    if key in headers:
                        retry_after = headers[key]
                        break

            if retry_after:
                parsed = parse_retry_after(str(retry_after), self._policy.max_delay_seconds)
                if parsed is not None:
                    delay = parsed

        return delay

    async def _call_on_retry(
        self,
        on_retry: Callable[[int, BaseException | None, Any | None], Awaitable[None] | None],
        attempt: int,
        exception: BaseException | None,
        response: Any | None,
    ) -> None:
        """Call the on_retry callback, handling both sync and async."""
        result = on_retry(attempt, exception, response)
        if asyncio.iscoroutine(result):
            await result


async def execute_with_retry(
    operation: Callable[[], Awaitable[T]],
    policy: RetryPolicy | None,
    *,
    idempotency_key: str | None = None,
    on_retry: Callable[[int, BaseException | None, Any | None], Awaitable[None] | None] | None = None,
    sleep_func: Callable[[float], Awaitable[None]] | None = None,
    time_func: Callable[[], float] | None = None,
) -> T:
    """
    Convenience function to execute an operation with retry.

    Args:
        operation: Async callable to execute
        policy: RetryPolicy configuration (None means no retry)
        idempotency_key: Optional idempotency key
        on_retry: Optional callback before each retry
        sleep_func: Custom sleep function (for testing)
        time_func: Custom time function (for testing)

    Returns:
        The result of the successful operation
    """
    if policy is None:
        # No retry policy - execute once
        return await operation()

    executor = RetryExecutor(policy, sleep_func=sleep_func, time_func=time_func)
    return await executor.execute_with_retry(
        operation,
        idempotency_key=idempotency_key,
        on_retry=on_retry,
    )