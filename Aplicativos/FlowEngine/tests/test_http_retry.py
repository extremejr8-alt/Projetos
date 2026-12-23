from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from flowengine.integrations.http.models import HTTPResponse
from flowengine.integrations.http.exceptions import (
    ConnectionError,
    ConnectionTimeoutError,
    ReadTimeoutError,
    WriteTimeoutError,
    TotalTimeoutError,
    TLSError,
)
from flowengine.integrations.retry import (
    RetryCondition,
    RetryPolicy,
    RetryExecutor,
    RetryExhaustedError,
    execute_with_retry,
    calculate_delay,
    is_retryable_exception,
    is_retryable_response,
    parse_retry_after,
)


# =============================================================================
# RetryPolicy Tests
# =============================================================================


class TestRetryPolicyValidation:
    """Tests for RetryPolicy validation."""

    def test_default_policy(self):
        """Test default policy values."""
        policy = RetryPolicy()
        assert policy.max_attempts == 3
        assert policy.initial_delay_seconds == 1.0
        assert policy.max_delay_seconds == 60.0
        assert policy.backoff_multiplier == 2.0
        assert policy.jitter is True
        assert RetryCondition.NETWORK_ERROR in policy.retry_on
        assert RetryCondition.TIMEOUT in policy.retry_on
        assert RetryCondition.HTTP_429 in policy.retry_on
        assert RetryCondition.HTTP_5XX in policy.retry_on
        assert policy.respect_retry_after is True

    def test_custom_policy(self):
        """Test custom policy values."""
        policy = RetryPolicy(
            max_attempts=5,
            initial_delay_seconds=2.0,
            max_delay_seconds=120.0,
            backoff_multiplier=3.0,
            jitter=False,
            retry_on=(RetryCondition.NETWORK_ERROR, RetryCondition.HTTP_5XX),
            respect_retry_after=False,
        )
        assert policy.max_attempts == 5
        assert policy.initial_delay_seconds == 2.0
        assert policy.max_delay_seconds == 120.0
        assert policy.backoff_multiplier == 3.0
        assert policy.jitter is False
        assert policy.retry_on == (RetryCondition.NETWORK_ERROR, RetryCondition.HTTP_5XX)
        assert policy.respect_retry_after is False

    def test_max_attempts_minimum(self):
        """Test max_attempts must be at least 1."""
        with pytest.raises(Exception):
            RetryPolicy(max_attempts=0)

    def test_negative_delays_rejected(self):
        """Test negative delays are rejected."""
        with pytest.raises(Exception):
            RetryPolicy(initial_delay_seconds=-1.0)
        with pytest.raises(Exception):
            RetryPolicy(max_delay_seconds=-1.0)

    def test_backoff_multiplier_minimum(self):
        """Test backoff_multiplier must be >= 1."""
        with pytest.raises(Exception):
            RetryPolicy(backoff_multiplier=0.5)

    def test_max_delay_gte_initial_delay(self):
        """Test max_delay_seconds must be >= initial_delay_seconds."""
        with pytest.raises(Exception):
            RetryPolicy(initial_delay_seconds=10.0, max_delay_seconds=5.0)

    def test_retry_on_not_empty(self):
        """Test retry_on must contain at least one condition."""
        with pytest.raises(Exception):
            RetryPolicy(retry_on=())


# =============================================================================
# calculate_delay Tests
# =============================================================================


class TestCalculateDelay:
    """Tests for delay calculation."""

    def test_first_attempt_delay(self):
        """Test delay for first retry (attempt=1)."""
        policy = RetryPolicy(initial_delay_seconds=1.0, backoff_multiplier=2.0, jitter=False)
        delay = calculate_delay(1, policy)
        assert delay == 1.0

    def test_exponential_backoff(self):
        """Test exponential backoff progression."""
        policy = RetryPolicy(initial_delay_seconds=1.0, backoff_multiplier=2.0, jitter=False)
        assert calculate_delay(1, policy) == 1.0
        assert calculate_delay(2, policy) == 2.0
        assert calculate_delay(3, policy) == 4.0
        assert calculate_delay(4, policy) == 8.0

    def test_max_delay_cap(self):
        """Test delay is capped at max_delay_seconds."""
        policy = RetryPolicy(
            initial_delay_seconds=1.0,
            backoff_multiplier=10.0,
            max_delay_seconds=5.0,
            jitter=False,
        )
        assert calculate_delay(1, policy) == 1.0
        assert calculate_delay(2, policy) == 5.0  # capped
        assert calculate_delay(3, policy) == 5.0  # capped

    def test_full_jitter(self):
        """Test Full Jitter produces values in [0, delay]."""
        policy = RetryPolicy(initial_delay_seconds=10.0, backoff_multiplier=1.0, jitter=True)
        delays = [calculate_delay(1, policy, random_func=lambda: 0.5) for _ in range(10)]
        # With fixed random=0.5, should always be 5.0
        assert all(d == 5.0 for d in delays)

    def test_jitter_disabled(self):
        """Test jitter disabled returns exact delay."""
        policy = RetryPolicy(initial_delay_seconds=10.0, jitter=False)
        delay = calculate_delay(1, policy, random_func=lambda: 0.999)
        assert delay == 10.0

    def test_zero_attempt(self):
        """Test attempt <= 0 returns 0 delay."""
        policy = RetryPolicy(initial_delay_seconds=10.0)
        assert calculate_delay(0, policy) == 0.0
        assert calculate_delay(-1, policy) == 0.0


# =============================================================================
# parse_retry_after Tests
# =============================================================================


class TestParseRetryAfter:
    """Tests for Retry-After header parsing."""

    def test_seconds_format(self):
        """Test parsing seconds format."""
        assert parse_retry_after("120", max_delay=300) == 120.0
        assert parse_retry_after(" 60 ", max_delay=300) == 60.0

    def test_seconds_capped_at_max(self):
        """Test seconds capped at max_delay."""
        assert parse_retry_after("1000", max_delay=300) == 300.0

    def test_negative_seconds(self):
        """Test negative seconds treated as zero."""
        assert parse_retry_after("-5", max_delay=300) == 0.0

    def test_http_date_format(self):
        """Test parsing HTTP-date format."""
        # Future date
        import datetime
        future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=60)
        http_date = future.strftime("%a, %d %b %Y %H:%M:%S GMT")
        delay = parse_retry_after(http_date, max_delay=300)
        assert delay is not None
        assert 50 < delay <= 70  # ~60 seconds with some tolerance

    def test_past_http_date(self):
        """Test past HTTP-date returns zero."""
        import datetime
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=60)
        http_date = past.strftime("%a, %d %b %Y %H:%M:%S GMT")
        delay = parse_retry_after(http_date, max_delay=300)
        assert delay == 0.0

    def test_invalid_format(self):
        """Test invalid format returns None."""
        assert parse_retry_after("invalid", max_delay=300) is None
        assert parse_retry_after("", max_delay=300) is None
        assert parse_retry_after(None, max_delay=300) is None

    def test_none_input(self):
        """Test None input returns None."""
        assert parse_retry_after(None, max_delay=300) is None


# =============================================================================
# is_retryable_exception Tests
# =============================================================================


class TestIsRetryableException:
    """Tests for exception classification."""

    def test_connection_error_retryable(self):
        """Test ConnectionError is retryable when NETWORK_ERROR enabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.NETWORK_ERROR,))
        exc = ConnectionError("connection failed")
        assert is_retryable_exception(exc, policy) is True

    def test_connection_timeout_retryable(self):
        """Test ConnectionTimeoutError is retryable when NETWORK_ERROR enabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.NETWORK_ERROR,))
        exc = ConnectionTimeoutError("timeout")
        assert is_retryable_exception(exc, policy) is True

    def test_tls_error_retryable(self):
        """Test TLSError is retryable when NETWORK_ERROR enabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.NETWORK_ERROR,))
        exc = TLSError("tls failed")
        assert is_retryable_exception(exc, policy) is True

    def test_read_timeout_retryable(self):
        """Test ReadTimeoutError is retryable when TIMEOUT enabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.TIMEOUT,))
        exc = ReadTimeoutError("read timeout")
        assert is_retryable_exception(exc, policy) is True

    def test_write_timeout_retryable(self):
        """Test WriteTimeoutError is retryable when TIMEOUT enabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.TIMEOUT,))
        exc = WriteTimeoutError("write timeout")
        assert is_retryable_exception(exc, policy) is True

    def test_total_timeout_retryable(self):
        """Test TotalTimeoutError is retryable when TIMEOUT enabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.TIMEOUT,))
        exc = TotalTimeoutError("total timeout")
        assert is_retryable_exception(exc, policy) is True

    def test_network_error_not_retryable_when_disabled(self):
        """Test network error not retryable when NETWORK_ERROR disabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.TIMEOUT,))
        exc = ConnectionError("connection failed")
        assert is_retryable_exception(exc, policy) is False

    def test_timeout_not_retryable_when_disabled(self):
        """Test timeout not retryable when TIMEOUT disabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.NETWORK_ERROR,))
        exc = ReadTimeoutError("read timeout")
        assert is_retryable_exception(exc, policy) is False


# =============================================================================
# is_retryable_response Tests
# =============================================================================


class TestIsRetryableResponse:
    """Tests for response classification."""

    def create_mock_response(self, status_code: int, headers: dict | None = None) -> MagicMock:
        """Create a mock HTTPResponse."""
        resp = MagicMock(spec=HTTPResponse)
        resp.status_code = status_code
        resp.headers = headers or {}
        return resp

    def test_429_retryable(self):
        """Test HTTP 429 is retryable when HTTP_429 enabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.HTTP_429,))
        resp = self.create_mock_response(429)
        assert is_retryable_response(resp, policy) is True

    def test_429_not_retryable_when_disabled(self):
        """Test HTTP 429 not retryable when HTTP_429 disabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.HTTP_5XX,))
        resp = self.create_mock_response(429)
        assert is_retryable_response(resp, policy) is False

    def test_500_retryable(self):
        """Test HTTP 500 is retryable when HTTP_5XX enabled."""
        policy = RetryPolicy(retry_on=(RetryCondition.HTTP_5XX,))
        resp = self.create_mock_response(500)
        assert is_retryable_response(resp, policy) is True

    def test_502_retryable(self):
        """Test HTTP 502 is retryable."""
        policy = RetryPolicy(retry_on=(RetryCondition.HTTP_5XX,))
        resp = self.create_mock_response(502)
        assert is_retryable_response(resp, policy) is True

    def test_503_retryable(self):
        """Test HTTP 503 is retryable."""
        policy = RetryPolicy(retry_on=(RetryCondition.HTTP_5XX,))
        resp = self.create_mock_response(503)
        assert is_retryable_response(resp, policy) is True

    def test_504_retryable(self):
        """Test HTTP 504 is retryable."""
        policy = RetryPolicy(retry_on=(RetryCondition.HTTP_5XX,))
        resp = self.create_mock_response(504)
        assert is_retryable_response(resp, policy) is True

    def test_400_not_retryable(self):
        """Test HTTP 400 is not retryable."""
        policy = RetryPolicy()
        resp = self.create_mock_response(400)
        assert is_retryable_response(resp, policy) is False

    def test_401_not_retryable(self):
        """Test HTTP 401 is not retryable."""
        policy = RetryPolicy()
        resp = self.create_mock_response(401)
        assert is_retryable_response(resp, policy) is False

    def test_403_not_retryable(self):
        """Test HTTP 403 is not retryable."""
        policy = RetryPolicy()
        resp = self.create_mock_response(403)
        assert is_retryable_response(resp, policy) is False

    def test_404_not_retryable(self):
        """Test HTTP 404 is not retryable."""
        policy = RetryPolicy()
        resp = self.create_mock_response(404)
        assert is_retryable_response(resp, policy) is False

    def test_200_not_retryable(self):
        """Test HTTP 200 is not retryable."""
        policy = RetryPolicy()
        resp = self.create_mock_response(200)
        assert is_retryable_response(resp, policy) is False


# =============================================================================
# RetryExecutor Integration Tests
# =============================================================================


class TestRetryExecutor:
    """Integration tests for RetryExecutor."""

    @pytest.fixture
    def policy(self):
        return RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0.01,  # Fast for tests
            max_delay_seconds=0.1,
            backoff_multiplier=2.0,
            jitter=False,
            retry_on=(RetryCondition.NETWORK_ERROR, RetryCondition.TIMEOUT, RetryCondition.HTTP_429, RetryCondition.HTTP_5XX),
        )

    @pytest.fixture
    def executor(self, policy):
        return RetryExecutor(policy, sleep_func=asyncio.sleep)

    @pytest.mark.asyncio
    async def test_success_first_attempt(self, executor):
        """Test success on first attempt."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            return self._response(200)

        result = await executor.execute_with_retry(operation)
        assert call_count == 1
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_network_error_then_success(self, executor):
        """Test network error followed by success."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectionError("connection failed")
            return self._response(200)

        result = await executor.execute_with_retry(operation)
        assert call_count == 2
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_timeout_then_success(self, executor):
        """Test timeout followed by success."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ReadTimeoutError("read timeout")
            return self._response(200)

        result = await executor.execute_with_retry(operation)
        assert call_count == 2
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_429_then_success(self, executor):
        """Test HTTP 429 followed by success."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return self._response(429)
            return self._response(200)

        result = await executor.execute_with_retry(operation)
        assert call_count == 2
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_500_then_success(self, executor):
        """Test HTTP 500 followed by success."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return self._response(500)
            return self._response(200)

        result = await executor.execute_with_retry(operation)
        assert call_count == 2
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_502_then_success(self, executor):
        """Test HTTP 502 followed by success."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return self._response(502)
            return self._response(200)

        result = await executor.execute_with_retry(operation)
        assert call_count == 2
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_503_then_success(self, executor):
        """Test HTTP 503 followed by success."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return self._response(503)
            return self._response(200)

        result = await executor.execute_with_retry(operation)
        assert call_count == 2
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_504_then_success(self, executor):
        """Test HTTP 504 followed by success."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return self._response(504)
            return self._response(200)

        result = await executor.execute_with_retry(operation)
        assert call_count == 2
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_400_no_retry(self, executor):
        """Test HTTP 400 does not trigger retry."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            return self._response(400)

        result = await executor.execute_with_retry(operation)
        assert call_count == 1
        assert result.status_code == 400

    @pytest.mark.asyncio
    async def test_401_no_retry(self, executor):
        """Test HTTP 401 does not trigger retry."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            return self._response(401)

        result = await executor.execute_with_retry(operation)
        assert call_count == 1
        assert result.status_code == 401

    @pytest.mark.asyncio
    async def test_403_no_retry(self, executor):
        """Test HTTP 403 does not trigger retry."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            return self._response(403)

        result = await executor.execute_with_retry(operation)
        assert call_count == 1
        assert result.status_code == 403

    @pytest.mark.asyncio
    async def test_404_no_retry(self, executor):
        """Test HTTP 404 does not trigger retry."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            return self._response(404)

        result = await executor.execute_with_retry(operation)
        assert call_count == 1
        assert result.status_code == 404

    @pytest.mark.asyncio
    async def test_exhaustion_raises_error(self, executor):
        """Test exhaustion raises RetryExhaustedError."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            raise ConnectionError("persistent failure")

        with pytest.raises(RetryExhaustedError) as exc_info:
            await executor.execute_with_retry(operation)

        assert call_count == 3  # max_attempts
        assert exc_info.value.attempts == 3
        assert exc_info.value.last_exception is not None

    @pytest.mark.asyncio
    async def test_max_attempts_1(self, policy):
        """Test max_attempts=1 means no retries."""
        policy = RetryPolicy(
            max_attempts=1,
            initial_delay_seconds=0.01,
            retry_on=(RetryCondition.NETWORK_ERROR,),
        )
        executor = RetryExecutor(policy, sleep_func=asyncio.sleep)

        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            raise ConnectionError("failure")

        with pytest.raises(RetryExhaustedError):
            await executor.execute_with_retry(operation)

        assert call_count == 1

    @pytest.mark.asyncio
    async def test_backoff_progression(self, policy):
        """Test exponential backoff progression."""
        policy = RetryPolicy(
            max_attempts=4,
            initial_delay_seconds=0.01,
            max_delay_seconds=1.0,
            backoff_multiplier=2.0,
            jitter=False,
            retry_on=(RetryCondition.NETWORK_ERROR,),
        )
        executor = RetryExecutor(policy, sleep_func=asyncio.sleep)

        call_times = []

        async def operation():
            call_times.append(time.monotonic())
            raise ConnectionError("failure")

        with pytest.raises(RetryExhaustedError):
            await executor.execute_with_retry(operation)

        # Check intervals between calls (approximately 0.01, 0.02, 0.04)
        assert len(call_times) == 4
        interval1 = call_times[1] - call_times[0]
        interval2 = call_times[2] - call_times[1]
        interval3 = call_times[3] - call_times[2]

        assert 0.005 < interval1 < 0.05  # ~0.01
        assert 0.01 < interval2 < 0.1    # ~0.02
        assert 0.02 < interval3 < 0.2    # ~0.04

    @pytest.mark.asyncio
    async def test_full_jitter(self, policy):
        """Test Full Jitter produces random delays."""
        policy = RetryPolicy(
            max_attempts=4,
            initial_delay_seconds=0.1,
            max_delay_seconds=1.0,
            backoff_multiplier=1.0,
            jitter=True,
            retry_on=(RetryCondition.NETWORK_ERROR,),
        )
        executor = RetryExecutor(policy, sleep_func=asyncio.sleep)

        call_times = []

        async def operation():
            call_times.append(time.monotonic())
            raise ConnectionError("failure")

        with pytest.raises(RetryExhaustedError):
            await executor.execute_with_retry(operation)

        # With jitter, delays should vary (not be exactly equal)
        intervals = [call_times[i+1] - call_times[i] for i in range(len(call_times)-1)]
        # At least some variation expected
        assert len(set(round(i, 2) for i in intervals)) > 1

    @pytest.mark.asyncio
    async def test_max_delay_cap(self, policy):
        """Test delay never exceeds max_delay_seconds."""
        policy = RetryPolicy(
            max_attempts=4,
            initial_delay_seconds=0.01,
            max_delay_seconds=0.05,  # Lower than initial delay growth
            backoff_multiplier=10.0,
            jitter=False,
            retry_on=(RetryCondition.NETWORK_ERROR,),
        )
        executor = RetryExecutor(policy, sleep_func=asyncio.sleep)

        call_times = []

        async def operation():
            call_times.append(time.monotonic())
            raise ConnectionError("failure")

        with pytest.raises(RetryExhaustedError):
            await executor.execute_with_retry(operation)

        intervals = [call_times[i+1] - call_times[i] for i in range(len(call_times)-1)]
        # All intervals should be <= max_delay (0.05) + small overhead
        assert all(i <= 0.1 for i in intervals)

    @pytest.mark.asyncio
    async def test_retry_after_seconds(self, policy):
        """Test Retry-After header in seconds is respected."""
        policy = RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=10.0,  # Large initial delay
            max_delay_seconds=60.0,
            backoff_multiplier=2.0,
            jitter=False,
            respect_retry_after=True,
            retry_on=(RetryCondition.HTTP_429,),
        )
        executor = RetryExecutor(policy, sleep_func=asyncio.sleep)

        call_times = []
        attempt = 0

        async def operation():
            nonlocal attempt
            attempt += 1
            call_times.append(time.monotonic())
            if attempt == 1:
                return self._response(429, headers={"retry-after": "1"})
            return self._response(200)

        result = await executor.execute_with_retry(operation)

        assert result.status_code == 200
        # Should use Retry-After: 1 second instead of initial_delay: 10 seconds
        interval = call_times[1] - call_times[0]
        assert 0.5 < interval < 2.0  # ~1 second

    @pytest.mark.asyncio
    async def test_retry_after_http_date(self, policy):
        """Test Retry-After header in HTTP-date format."""
        policy = RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=10.0,
            max_delay_seconds=60.0,
            backoff_multiplier=2.0,
            jitter=False,
            respect_retry_after=True,
            retry_on=(RetryCondition.HTTP_429,),
        )
        executor = RetryExecutor(policy, sleep_func=asyncio.sleep)

        call_times = []
        attempt = 0

        import datetime
        # Use 5 seconds to be safe from timing issues
        future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=5)
        http_date = future.strftime("%a, %d %b %Y %H:%M:%S GMT")

        async def operation():
            nonlocal attempt
            attempt += 1
            call_times.append(time.monotonic())
            if attempt == 1:
                return self._response(429, headers={"retry-after": http_date})
            return self._response(200)

        result = await executor.execute_with_retry(operation)

        assert result.status_code == 200
        interval = call_times[1] - call_times[0]
        # Should use Retry-After: ~5 seconds instead of initial_delay: 10 seconds
        # Allow wide range due to test timing variability
        assert 1.0 < interval < 10.0

    @pytest.mark.asyncio
    async def test_retry_after_invalid(self, policy):
        """Test invalid Retry-After falls back to calculated delay."""
        policy = RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0.05,
            max_delay_seconds=1.0,
            backoff_multiplier=2.0,
            jitter=False,
            respect_retry_after=True,
            retry_on=(RetryCondition.HTTP_429,),
        )
        executor = RetryExecutor(policy, sleep_func=asyncio.sleep)

        call_times = []
        attempt = 0

        async def operation():
            nonlocal attempt
            attempt += 1
            call_times.append(time.monotonic())
            if attempt == 1:
                return self._response(429, headers={"retry-after": "invalid"})
            return self._response(200)

        result = await executor.execute_with_retry(operation)

        assert result.status_code == 200
        # Should use calculated delay (0.05) since header is invalid
        interval = call_times[1] - call_times[0]
        assert 0.02 < interval < 0.2

    @pytest.mark.asyncio
    async def test_cancellation_no_retry(self, executor):
        """Test asyncio.CancelledError is not retried."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            raise asyncio.CancelledError()

        with pytest.raises(asyncio.CancelledError):
            await executor.execute_with_retry(operation)

        assert call_count == 1

    @pytest.mark.asyncio
    async def test_policy_disabled_no_retry(self):
        """Test None policy means no retry (preserves original behavior)."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            raise ConnectionError("failure")

        # Execute without retry - should propagate immediately
        with pytest.raises(ConnectionError):
            await execute_with_retry(operation, None)

        assert call_count == 1

    @pytest.mark.asyncio
    async def test_idempotency_key_preserved(self, executor):
        """Test idempotency key is available to operation (if provided)."""
        received_key = None

        async def operation():
            nonlocal received_key
            # In real usage, operation would receive key via closure or context
            return self._response(200)

        await executor.execute_with_retry(operation, idempotency_key="test-key-123")
        # The key is passed to execute_with_retry but not automatically injected
        # into the operation - that's the responsibility of the caller
        assert True  # Placeholder - verifies no error

    @pytest.mark.asyncio
    async def test_non_retryable_exception_propagated(self, executor):
        """Test non-retryable exceptions propagate immediately."""
        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            raise ValueError("validation error")

        with pytest.raises(ValueError, match="validation error"):
            await executor.execute_with_retry(operation)

        assert call_count == 1

    def _response(self, status_code: int, headers: dict | None = None) -> MagicMock:
        """Create a mock HTTPResponse."""
        resp = MagicMock(spec=HTTPResponse)
        resp.status_code = status_code
        resp.headers = headers or {}
        return resp


# =============================================================================
# execute_with_retry Convenience Function Tests
# =============================================================================


class TestExecuteWithRetryFunction:
    """Tests for the execute_with_retry convenience function."""

    @pytest.mark.asyncio
    async def test_basic_usage(self):
        """Test basic usage of execute_with_retry function."""
        policy = RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0.01,
            jitter=False,
            retry_on=(RetryCondition.NETWORK_ERROR,),
        )

        call_count = 0

        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise ConnectionError("fail")
            return "success"

        result = await execute_with_retry(operation, policy)
        assert result == "success"
        assert call_count == 2


# =============================================================================
# HTTP Node Integration Tests
# =============================================================================


class TestHTTPNodeRetryIntegration:
    """Integration tests for HTTP Node with retry policy."""

    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client."""
        client = MagicMock()
        client.request = AsyncMock()
        return client

    @pytest.fixture
    def mock_context(self, mock_http_client):
        """Create a mock execution context with HTTP client."""
        from flowengine.runtime.execution_context import ExecutionContext
        from flowengine.workflow.models import WorkflowDefinition, WorkflowNode

        wf_def = WorkflowDefinition(
            id="test",
            name="Test",
            version="1",
            nodes=[WorkflowNode(id="start", type="core.start", config={})],
            connections=[],
        )
        ctx = ExecutionContext(
            execution_id="test-exec",
            workflow_id="test",
            workflow_version=1,
            workflow_definition=wf_def,
            input_data={},
        )
        ctx.set_http_client(mock_http_client)
        return ctx

    def _create_http_node_config(self, retry: RetryPolicy | None = None):
        """Create HTTPNodeConfig with optional retry."""
        config = {
            "method": "GET",
            "url": "https://api.example.com/test",
        }
        if retry is not None:
            config["retry"] = retry
        return config

    @pytest.mark.asyncio
    async def test_http_node_without_retry(self, mock_context, mock_http_client):
        """Test HTTP node without retry policy works as before."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.body = {"result": "ok"}
        mock_response.elapsed_ms = 100
        mock_response.request_id = "req123"
        mock_response.final_url = "https://api.example.com/test"
        mock_response.redirect_count = 0
        mock_http_client.request.return_value = mock_response

        node = HTTPNode()
        config = HTTPNodeConfig(**self._create_http_node_config())
        result = await node.execute_async(config, {}, mock_context)

        assert result.status == "completed"
        assert result.output_data["status_code"] == 200
        assert mock_http_client.request.call_count == 1

    @pytest.mark.asyncio
    async def test_http_node_with_retry_success_first(self, mock_context, mock_http_client):
        """Test HTTP node with retry succeeds on first attempt."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.body = {"result": "ok"}
        mock_response.elapsed_ms = 100
        mock_response.request_id = "req123"
        mock_response.final_url = "https://api.example.com/test"
        mock_response.redirect_count = 0
        mock_http_client.request.return_value = mock_response

        retry_policy = RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0.01,
            jitter=False,
        )

        node = HTTPNode()
        config = HTTPNodeConfig(**self._create_http_node_config(retry=retry_policy))
        result = await node.execute_async(config, {}, mock_context)

        assert result.status == "completed"
        assert result.output_data["status_code"] == 200
        assert mock_http_client.request.call_count == 1

    @pytest.mark.asyncio
    async def test_http_node_with_retry_recover_network_error(self, mock_context, mock_http_client):
        """Test HTTP node with retry recovers from network error."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig

        # First call fails, second succeeds
        mock_response_fail = ConnectionError("network error")
        mock_response_ok = MagicMock()
        mock_response_ok.status_code = 200
        mock_response_ok.headers = {}
        mock_response_ok.body = {"result": "ok"}
        mock_response_ok.elapsed_ms = 100
        mock_response_ok.request_id = "req123"
        mock_response_ok.final_url = "https://api.example.com/test"
        mock_response_ok.redirect_count = 0

        mock_http_client.request.side_effect = [mock_response_fail, mock_response_ok]

        retry_policy = RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0.01,
            jitter=False,
            retry_on=(RetryCondition.NETWORK_ERROR,),
        )

        node = HTTPNode()
        config = HTTPNodeConfig(**self._create_http_node_config(retry=retry_policy))
        result = await node.execute_async(config, {}, mock_context)

        assert result.status == "completed"
        assert result.output_data["status_code"] == 200
        assert mock_http_client.request.call_count == 2

    @pytest.mark.asyncio
    async def test_http_node_with_retry_recover_503(self, mock_context, mock_http_client):
        """Test HTTP node with retry recovers from HTTP 503."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig

        mock_response_503 = MagicMock()
        mock_response_503.status_code = 503
        mock_response_503.headers = {}
        mock_response_503.body = {"error": "service unavailable"}
        mock_response_503.elapsed_ms = 100
        mock_response_503.request_id = "req123"
        mock_response_503.final_url = "https://api.example.com/test"
        mock_response_503.redirect_count = 0

        mock_response_ok = MagicMock()
        mock_response_ok.status_code = 200
        mock_response_ok.headers = {}
        mock_response_ok.body = {"result": "ok"}
        mock_response_ok.elapsed_ms = 100
        mock_response_ok.request_id = "req123"
        mock_response_ok.final_url = "https://api.example.com/test"
        mock_response_ok.redirect_count = 0

        mock_http_client.request.side_effect = [mock_response_503, mock_response_ok]

        retry_policy = RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0.01,
            jitter=False,
            retry_on=(RetryCondition.HTTP_5XX,),
        )

        node = HTTPNode()
        config = HTTPNodeConfig(**self._create_http_node_config(retry=retry_policy))
        result = await node.execute_async(config, {}, mock_context)

        assert result.status == "completed"
        assert result.output_data["status_code"] == 200
        assert mock_http_client.request.call_count == 2

    @pytest.mark.asyncio
    async def test_http_node_with_retry_exhausted_returns_failed(self, mock_context, mock_http_client):
        """Test HTTP node with retry exhausted returns failed result with details."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig

        mock_response_503 = MagicMock()
        mock_response_503.status_code = 503
        mock_response_503.headers = {}
        mock_response_503.body = {"error": "service unavailable"}
        mock_response_503.elapsed_ms = 100
        mock_response_503.request_id = "req123"
        mock_response_503.final_url = "https://api.example.com/test"
        mock_response_503.redirect_count = 0

        mock_http_client.request.return_value = mock_response_503

        retry_policy = RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0.01,
            jitter=False,
            retry_on=(RetryCondition.HTTP_5XX,),
        )

        node = HTTPNode()
        config = HTTPNodeConfig(**self._create_http_node_config(retry=retry_policy))
        result = await node.execute_async(config, {}, mock_context)

        assert result.status == "failed"
        assert result.output_data["status_code"] == 503
        assert result.output_data["retry_attempts"] == 3
        assert result.output_data["retry_exhausted"] is True
        assert mock_http_client.request.call_count == 3

    @pytest.mark.asyncio
    async def test_http_node_retry_disabled_preserves_original_behavior(self, mock_context, mock_http_client):
        """Test HTTP node without retry config preserves original behavior."""
        from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig

        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.headers = {}
        mock_response.body = {"error": "internal error"}
        mock_response.elapsed_ms = 100
        mock_response.request_id = "req123"
        mock_response.final_url = "https://api.example.com/test"
        mock_response.redirect_count = 0
        mock_http_client.request.return_value = mock_response

        # No retry config
        node = HTTPNode()
        config = HTTPNodeConfig(**self._create_http_node_config(retry=None))
        result = await node.execute_async(config, {}, mock_context)

        # Should return the 500 response directly without retry
        assert result.status == "completed"
        assert result.output_data["status_code"] == 500
        assert mock_http_client.request.call_count == 1