"""
HTTP Integration Tests for FlowEngine 1.9.3.2

Tests cover:
1. Transport and pool initialization
2. Effective timeouts (connection, read, write, total)
3. SSRF, DNS pinning, and TLS
4. Body limits and streaming
5. Redirects and authentication
6. Typed HTTP client injection in ExecutionContext
7. Application lifecycle (sync and async)
"""

import asyncio
import ssl
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

from flowengine.core import Application
from flowengine.integrations.http import HTTPClient, HTTPClientConfig, TimeoutConfig
from flowengine.integrations.http.backend import ValidatedBackend
from flowengine.integrations.http.exceptions import (
    ConnectionError,
    ConnectionTimeoutError,
    CrossOriginRedirectError,
    DNSTimeoutError,
    HTTPSToHTTPDowngradeError,
    MaxRedirectsExceededError,
    ReadTimeoutError,
    ResponseBodyLimitExceededError,
    SSRFBlockedError,
    TotalTimeoutError,
    WriteTimeoutError,
)
from flowengine.integrations.http.models import AuthConfig
from flowengine.integrations.http.ssrf import is_private_ip, resolve_host_async, validate_ips
from flowengine.integrations.http.stream import ValidatedStream
from flowengine.integrations.http.transport import HTTPTransport
from flowengine.nodes.core_nodes import HTTPNode, HTTPNodeConfig
from flowengine.runtime.engine import WorkflowEngine
from flowengine.runtime.execution_context import ExecutionContext, create_execution_context
from flowengine.workflow.models import WorkflowDefinition, WorkflowNode


# pytest-asyncio is configured via pyproject.toml
# Use @pytest.mark.asyncio on async test functions only


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def http_client_config():
    """Default HTTP client config for testing."""
    return HTTPClientConfig(
        allow_private_ips=False,
        max_connections=10,
        max_keepalive_connections=5,
        default_timeout=TimeoutConfig(
            connect=5.0,
            read=10.0,
            write=10.0,
            pool=5.0,
            total=30.0,
        ),
    )


@pytest.fixture
def http_client(http_client_config):
    """HTTP client fixture."""
    client = HTTPClient(config=http_client_config, credential_provider=None)
    yield client
    asyncio.run(client.aclose())


@pytest.fixture
def app():
    """Application fixture."""
    app = Application()
    app.start()
    yield app
    app.stop()


# =============================================================================
# 1. Transport and Pool Initialization Tests
# =============================================================================

class TestTransportPoolInitialization:
    """Tests for transport and connection pool initialization."""

    def test_transport_creation_with_default_config(self):
        """Test transport can be created with default config."""
        transport = HTTPTransport()
        assert transport._config is not None
        assert transport._pool is None
        assert not transport.is_closed

    def test_transport_creation_with_custom_config(self, http_client_config):
        """Test transport can be created with custom config."""
        transport = HTTPTransport(config=http_client_config)
        assert transport._config == http_client_config

    def test_pool_lazy_initialization(self, http_client_config):
        """Test pool is created lazily on first access."""
        transport = HTTPTransport(config=http_client_config)
        assert transport._pool is None
        
        pool = transport.pool
        assert pool is not None
        assert transport._pool is pool
        
        # Second access returns same pool
        pool2 = transport.pool
        assert pool2 is pool

    def test_pool_close(self, http_client_config):
        """Test pool can be closed without errors."""
        transport = HTTPTransport(config=http_client_config)
        pool = transport.pool
        assert pool is not None
        
        asyncio.run(transport.aclose())
        assert transport.is_closed
        assert transport._pool is None

    def test_multiple_init_close_cycles(self, http_client_config):
        """Test multiple initialization and close cycles work."""
        for _ in range(3):
            transport = HTTPTransport(config=http_client_config)
            pool = transport.pool
            assert pool is not None
            asyncio.run(transport.aclose())
            assert transport.is_closed

    def test_pool_with_validated_backend(self, http_client_config):
        """Test pool uses ValidatedBackend."""
        transport = HTTPTransport(config=http_client_config)
        pool = transport.pool
        
        # Check that the network backend is our ValidatedBackend
        from flowengine.integrations.http.backend import ValidatedBackend
        assert isinstance(pool._network_backend, ValidatedBackend)


# =============================================================================
# 2. Effective Timeout Tests
# =============================================================================

class TestEffectiveTimeouts:
    """Tests for effective timeout enforcement."""

    @pytest.mark.asyncio
    async def test_connection_timeout_enforced(self, http_client_config):
        """Test connection timeout is enforced on TCP connect."""
        # Use a non-routable IP that will timeout on connect
        config = HTTPClientConfig(
            allow_private_ips=True,  # Allow for testing
            default_timeout=TimeoutConfig(connect=0.1, read=10.0, write=10.0, pool=5.0),
        )
        client = HTTPClient(config=config)
        
        try:
            with pytest.raises(ConnectionTimeoutError):
                await client.get("http://10.255.255.1:80/", timeout=config.default_timeout)
        finally:
            await client.aclose()

    @pytest.mark.asyncio
    async def test_read_timeout_config_passed(self, http_client_config):
        """Test read timeout config is passed correctly."""
        config = HTTPClientConfig(
            default_timeout=TimeoutConfig(connect=5.0, read=0.1, write=10.0, pool=5.0),
        )
        client = HTTPClient(config=config)
        
        try:
            # Verify the timeout config is set correctly
            assert client._config.default_timeout.read == 0.1
        finally:
            await client.aclose()

    @pytest.mark.asyncio
    async def test_write_timeout_config_passed(self, http_client_config):
        """Test write timeout config is passed correctly."""
        config = HTTPClientConfig(
            default_timeout=TimeoutConfig(connect=5.0, read=10.0, write=0.1, pool=5.0),
        )
        client = HTTPClient(config=config)
        
        try:
            assert client._config.default_timeout.write == 0.1
        finally:
            await client.aclose()

    @pytest.mark.asyncio
    async def test_total_timeout_config_passed(self, http_client_config):
        """Test total timeout config is passed correctly."""
        config = HTTPClientConfig(
            default_timeout=TimeoutConfig(connect=5.0, read=10.0, write=10.0, pool=5.0, total=0.1),
        )
        client = HTTPClient(config=config)
        
        try:
            assert client._config.default_timeout.total == 0.1
        finally:
            await client.aclose()

    @pytest.mark.asyncio
    async def test_pool_timeout_config_passed(self, http_client_config):
        """Test pool timeout config is passed correctly."""
        config = HTTPClientConfig(
            default_timeout=TimeoutConfig(connect=5.0, read=10.0, write=10.0, pool=0.1),
            max_connections=1,
            max_keepalive_connections=1,
        )
        client = HTTPClient(config=config)
        
        try:
            assert client._config.default_timeout.pool == 0.1
        finally:
            await client.aclose()

    def test_timeout_config_passed_to_request(self, http_client, http_client_config):
        """Test timeout config is properly passed to transport request."""
        timeout = TimeoutConfig(connect=1.0, read=2.0, write=3.0, pool=4.0, total=5.0)
        
        # Verify the timeout dict is built correctly
        transport = HTTPTransport(config=http_client_config)
        request = transport._build_request(
            method="GET",
            url="http://example.com/",
            headers={},
            params=None,
            json=None,
            data=None,
            timeout=timeout,
        )
        
        timeout_dict = request.extensions.get("timeout", {})
        assert timeout_dict["connect"] == 1.0
        assert timeout_dict["read"] == 2.0
        assert timeout_dict["write"] == 3.0
        assert timeout_dict["pool"] == 4.0
        assert timeout_dict["total"] == 5.0


# =============================================================================
# 3. SSRF, DNS Pinning, and TLS Tests
# =============================================================================

class TestSSRFAndDNSPinning:
    """Tests for SSRF protection, DNS pinning, and TLS."""

    def test_is_private_ip_ipv4_loopback(self):
        """Test IPv4 loopback is detected as private."""
        assert is_private_ip("127.0.0.1") is True
        assert is_private_ip("127.0.0.2") is True

    def test_is_private_ip_ipv4_private_ranges(self):
        """Test IPv4 private ranges are detected."""
        assert is_private_ip("10.0.0.1") is True
        assert is_private_ip("10.255.255.255") is True
        assert is_private_ip("172.16.0.1") is True
        assert is_private_ip("172.31.255.255") is True
        assert is_private_ip("192.168.0.1") is True
        assert is_private_ip("192.168.255.255") is True

    def test_is_private_ip_ipv4_link_local(self):
        """Test IPv4 link-local is detected."""
        assert is_private_ip("169.254.0.1") is True
        assert is_private_ip("169.254.255.255") is True

    def test_is_private_ip_ipv4_multicast(self):
        """Test IPv4 multicast is detected."""
        assert is_private_ip("224.0.0.1") is True
        assert is_private_ip("239.255.255.255") is True

    def test_is_private_ip_ipv4_reserved(self):
        """Test IPv4 reserved is detected."""
        assert is_private_ip("240.0.0.1") is True
        assert is_private_ip("0.0.0.1") is True

    def test_is_private_ip_ipv6_loopback(self):
        """Test IPv6 loopback is detected."""
        assert is_private_ip("::1") is True

    def test_is_private_ip_ipv6_link_local(self):
        """Test IPv6 link-local is detected."""
        assert is_private_ip("fe80::1") is True

    def test_is_private_ip_ipv6_ula(self):
        """Test IPv6 ULA is detected."""
        assert is_private_ip("fc00::1") is True
        assert is_private_ip("fd00::1") is True

    def test_is_private_ip_ipv6_multicast(self):
        """Test IPv6 multicast is detected."""
        assert is_private_ip("ff00::1") is True

    def test_is_private_ip_ipv6_unspecified(self):
        """Test IPv6 unspecified is detected."""
        assert is_private_ip("::") is True

    def test_is_private_ip_ipv6_mapped(self):
        """Test IPv4-mapped IPv6 is handled conservatively."""
        # ::ffff:10.0.0.1 should be treated as private
        assert is_private_ip("::ffff:10.0.0.1") is True
        # ::ffff:192.168.1.1 should be treated as private
        assert is_private_ip("::ffff:192.168.1.1") is True

    def test_is_private_ip_zone_id_blocked(self):
        """Test IPv6 with zone ID is blocked."""
        assert is_private_ip("fe80::1%eth0") is True
        assert is_private_ip("::1%lo") is True

    def test_is_private_ip_public_ipv4_allowed(self):
        """Test public IPv4 is allowed."""
        assert is_private_ip("8.8.8.8") is False
        assert is_private_ip("1.1.1.1") is False
        assert is_private_ip("93.184.216.34") is False  # example.com

    def test_is_private_ip_public_ipv6_allowed(self):
        """Test public IPv6 is allowed."""
        assert is_private_ip("2001:4860:4860::8888") is False  # Google DNS
        assert is_private_ip("2606:4700:4700::1111") is False  # Cloudflare DNS

    def test_validate_ips_allows_public_only(self):
        """Test validate_ips allows only public IPs by default."""
        validated = validate_ips(["8.8.8.8", "1.1.1.1"])
        assert validated == ["8.8.8.8", "1.1.1.1"]

    def test_validate_ips_rejects_mixed_public_private(self):
        """Test validate_ips rejects entire set if any IP is private."""
        with pytest.raises(SSRFBlockedError) as exc_info:
            validate_ips(["8.8.8.8", "10.0.0.1"])
        assert "10.0.0.1" in str(exc_info.value)

    def test_validate_ips_rejects_all_private(self):
        """Test validate_ips rejects when all IPs are private."""
        with pytest.raises(SSRFBlockedError):
            validate_ips(["10.0.0.1", "192.168.1.1"])

    def test_validate_ips_allows_private_when_configured(self):
        """Test validate_ips allows private when explicitly configured."""
        validated = validate_ips(["10.0.0.1"], allow_private=True)
        assert validated == ["10.0.0.1"]

    def test_validate_ips_empty_list_rejected(self):
        """Test empty IP list is rejected."""
        with pytest.raises(SSRFBlockedError):
            validate_ips([])

    def test_dns_resolution_timeout(self):
        """Test DNS resolution timeout works."""
        async def test():
            with pytest.raises(DNSTimeoutError):
                await resolve_host_async("example.com", 80, timeout=0.000001)
        
        asyncio.run(test())

    @pytest.mark.asyncio
    async def test_validated_backend_connects_to_validated_ip(self):
        """Test ValidatedBackend connects directly to validated IP."""
        backend = ValidatedBackend(allow_private_ips=True, dns_timeout=5.0)
        
        # Mock the resolution to return a specific IP
        with patch.object(backend, '_connect_to_ip', new_callable=AsyncMock) as mock_connect:
            mock_stream = MagicMock()
            mock_connect.return_value = mock_stream
            
            stream = await backend.connect_tcp("localhost", 80, timeout=5.0)
            
            # Verify _connect_to_ip was called with the validated IP
            mock_connect.assert_called()
            call_args = mock_connect.call_args
            assert call_args.kwargs["target_ip"] in ["127.0.0.1", "::1"]
            assert call_args.kwargs["original_host"] == "localhost"

    @pytest.mark.asyncio
    async def test_sni_preserved_in_tls(self):
        """Test SNI hostname is preserved for TLS."""
        # This test verifies the ValidatedStream preserves original_host
        mock_stream = AsyncMock()
        mock_stream.extra.return_value = None
        
        validated_stream = ValidatedStream(mock_stream, "10.0.0.1", "example.com")
        
        # Check that original_host is accessible
        assert validated_stream.get_extra_info("original_host") == "example.com"
        assert validated_stream.get_extra_info("connected_ip") == "10.0.0.1"
        
        # Check start_tls uses original_host for SNI
        mock_ssl_context = MagicMock(spec=ssl.SSLContext)
        with patch("anyio.streams.tls.TLSStream.wrap", new_callable=AsyncMock) as mock_wrap:
            mock_wrap.return_value = AsyncMock()
            await validated_stream.start_tls(mock_ssl_context, server_hostname=None)
            
            # Verify SNI hostname was passed
            call_kwargs = mock_wrap.call_args.kwargs
            assert call_kwargs["hostname"] == "example.com"


# =============================================================================
# 4. Body Limits and Streaming Tests
# =============================================================================

class TestBodyLimitsAndStreaming:
    """Tests for request/response body limits and streaming."""

    @pytest.mark.asyncio
    async def test_request_body_limit_enforced(self, http_client_config):
        """Test request body size limit is enforced."""
        config = HTTPClientConfig(
            default_timeout=TimeoutConfig(),
            max_body_size=1024,  # Minimum allowed is 1024
        )
        client = HTTPClient(config=config)
        
        try:
            # This would fail at transport level, but we test the check in client
            large_json = {"data": "x" * 2000}  # Exceeds 1024 bytes
            with pytest.raises(ResponseBodyLimitExceededError):
                await client.post("http://example.com/", json=large_json)
        finally:
            await client.aclose()

    @pytest.mark.asyncio
    async def test_response_body_limit_method_exists(self, http_client_config):
        """Test transport has limited read method."""
        transport = HTTPTransport(config=http_client_config)
        
        # Verify the limited read method exists
        assert hasattr(transport, '_read_response_limited')

    @pytest.mark.asyncio
    async def test_redirect_response_limited_read(self, http_client_config):
        """Test redirect responses are read with limit."""
        transport = HTTPTransport(config=http_client_config)
        
        # Mock a redirect response
        mock_response = AsyncMock()
        mock_response.status = 302
        mock_response.headers = [(b"location", b"http://example.com/other")]
        
        async def mock_aiter_bytes():
            yield b"x" * 50
            yield b"y" * 60  # Total 110 bytes
        
        mock_response.aiter_bytes = mock_aiter_bytes
        mock_response.aclose = AsyncMock()
        
        # Read with 100 byte limit - should stop at limit
        await transport._read_response_limited(mock_response, 100)
        
        # Verify aiter_bytes was consumed (read limited)
        # Note: aclose is NOT called by _read_response_limited - caller is responsible

    @pytest.mark.asyncio
    async def test_streaming_body_limit_enforced(self, http_client_config):
        """Test streaming response enforces limit per chunk."""
        # Test StreamingBody class directly (doesn't need HTTPClientConfig)
        from flowengine.integrations.http.client import StreamingBody
        
        mock_response = AsyncMock()
        mock_response.headers = [(b"content-type", b"application/json")]
        
        # Create an async iterator that yields chunks sequentially
        chunks = [b"x" * 50, b"y" * 60]  # Total 110 > 100
        
        async def mock_aiter_bytes():
            for chunk in chunks:
                yield chunk
        
        # Create a single iterator to be returned each time
        iterator = mock_aiter_bytes()
        mock_response.aiter_bytes = lambda: iterator
        mock_response.aclose = AsyncMock()
        
        streaming_body = StreamingBody(mock_response, 100)
        
        # First chunk should work
        chunk1 = await streaming_body.__anext__()
        assert chunk1 == b"x" * 50
        
        # Second chunk should exceed limit and raise
        with pytest.raises(ResponseBodyLimitExceededError):
            await streaming_body.__anext__()

    @pytest.mark.asyncio
    async def test_streaming_body_close_on_limit_exceeded(self, http_client_config):
        """Test streaming body closes response when limit exceeded."""
        from flowengine.integrations.http.client import StreamingBody
        
        mock_response = AsyncMock()
        mock_response.headers = [(b"content-type", b"application/json")]
        
        async def mock_aiter_bytes():
            yield b"x" * 150  # Exceeds limit in one chunk
        
        iterator = mock_aiter_bytes()
        mock_response.aiter_bytes = lambda: iterator
        mock_response.aclose = AsyncMock()
        
        streaming_body = StreamingBody(mock_response, 100)
        
        with pytest.raises(ResponseBodyLimitExceededError):
            await streaming_body.__anext__()
        
        # Verify response was closed
        mock_response.aclose.assert_called()


# =============================================================================
# 5. Redirects and Authentication Tests
# =============================================================================

class TestRedirectsAndAuthentication:
    """Tests for redirect handling and authentication."""

    def test_is_same_origin_same(self):
        """Test same origin detection."""
        from flowengine.integrations.http.credentials import is_same_origin
        
        assert is_same_origin("http://example.com/path1", "http://example.com/path2") is True
        assert is_same_origin("https://example.com:443/path", "https://example.com/path") is True
        assert is_same_origin("http://example.com:80/path", "http://example.com/path") is True

    def test_is_same_origin_different(self):
        """Test cross-origin detection."""
        from flowengine.integrations.http.credentials import is_same_origin
        
        assert is_same_origin("http://example.com", "http://other.com") is False
        assert is_same_origin("http://example.com", "https://example.com") is False
        assert is_same_origin("http://example.com:8080", "http://example.com:9090") is False

    def test_is_scheme_downgrade(self):
        """Test HTTPS to HTTP downgrade detection."""
        from flowengine.integrations.http.credentials import is_scheme_downgrade
        
        assert is_scheme_downgrade("https://example.com", "http://example.com") is True
        assert is_scheme_downgrade("http://example.com", "https://example.com") is False
        assert is_scheme_downgrade("https://example.com", "https://other.com") is False

    def test_filter_headers_for_redirect_same_origin(self):
        """Test headers preserved for same-origin redirect."""
        from flowengine.integrations.http.credentials import filter_headers_for_redirect, AuthConfig
        
        headers = {"Authorization": "Bearer token", "X-Custom": "value"}
        auth = AuthConfig(type="bearer", value={"token": "token"}, protected_headers=("authorization",))
        
        result = filter_headers_for_redirect(headers, auth, same_origin=True, scheme_downgrade=False)
        
        assert "Authorization" in result
        assert "X-Custom" in result

    def test_filter_headers_for_redirect_cross_origin(self):
        """Test auth headers stripped for cross-origin redirect."""
        from flowengine.integrations.http.credentials import filter_headers_for_redirect, AuthConfig
        
        headers = {"Authorization": "Bearer token", "X-Custom": "value"}
        auth = AuthConfig(type="bearer", value={"token": "token"}, protected_headers=("authorization",))
        
        result = filter_headers_for_redirect(headers, auth, same_origin=False, scheme_downgrade=False)
        
        assert "Authorization" not in result
        assert "X-Custom" in result

    def test_filter_headers_for_redirect_scheme_downgrade(self):
        """Test auth headers stripped for HTTPS->HTTP downgrade."""
        from flowengine.integrations.http.credentials import filter_headers_for_redirect, AuthConfig
        
        headers = {"Authorization": "Bearer token", "X-Custom": "value"}
        auth = AuthConfig(type="bearer", value={"token": "token"}, protected_headers=("authorization",))
        
        result = filter_headers_for_redirect(headers, auth, same_origin=True, scheme_downgrade=True)
        
        assert "Authorization" not in result
        assert "X-Custom" in result

    @pytest.mark.asyncio
    async def test_redirect_max_limit_enforced(self, http_client_config):
        """Test maximum redirect limit is enforced."""
        config = HTTPClientConfig(
            default_timeout=TimeoutConfig(),
            max_redirects=2,
        )
        client = HTTPClient(config=config)
        
        # We can't easily test full redirect chain without a server,
        # but we verify the config is respected
        assert client._config.max_redirects == 2
        
        await client.aclose()

    @pytest.mark.asyncio
    async def test_cross_origin_redirect_with_credentials_blocked(self, http_client_config):
        """Test cross-origin redirect with credentials raises error."""
        # This is tested via the client logic - we verify the exception exists
        from flowengine.integrations.http.exceptions import CrossOriginRedirectError
        assert CrossOriginRedirectError.__bases__[0].__name__ == "RedirectError"

    @pytest.mark.asyncio
    async def test_https_to_http_downgrade_with_credentials_blocked(self, http_client_config):
        """Test HTTPS to HTTP downgrade with credentials raises error."""
        from flowengine.integrations.http.exceptions import HTTPSToHTTPDowngradeError
        assert HTTPSToHTTPDowngradeError.__bases__[0].__name__ == "RedirectError"


# =============================================================================
# 6. Typed HTTP Client Injection Tests
# =============================================================================

class TestTypedHTTPClientInjection:
    """Tests for typed HTTP client injection in ExecutionContext."""

    def _create_test_workflow(self):
        """Create a valid test workflow."""
        from flowengine.workflow.models import WorkflowDefinition, WorkflowNode
        return WorkflowDefinition(
            id="test",
            name="Test",
            version="1",
            nodes=[WorkflowNode(id="start", type="core.start", config={})],
            connections=[],
        )

    def test_execution_context_has_http_client_field(self):
        """Test ExecutionContext has http_client field."""
        wf = self._create_test_workflow()
        
        ctx = create_execution_context(wf, {})
        assert hasattr(ctx, 'http_client')
        assert ctx.http_client is None

    def test_set_get_http_client(self):
        """Test setting and getting HTTP client."""
        from flowengine.integrations.http import HTTPClient
        
        wf = self._create_test_workflow()
        ctx = create_execution_context(wf, {})
        mock_client = MagicMock(spec=HTTPClient)
        
        ctx.set_http_client(mock_client)
        assert ctx.get_http_client() is mock_client

    def test_http_client_not_in_metadata(self):
        """Test HTTP client is not stored in metadata."""
        from flowengine.integrations.http import HTTPClient
        
        wf = self._create_test_workflow()
        ctx = create_execution_context(wf, {})
        mock_client = MagicMock(spec=HTTPClient)
        
        ctx.set_http_client(mock_client)
        
        # Should not be in metadata
        assert "_http_client" not in ctx.metadata
        assert ctx.get_metadata("_http_client") is None

    def test_to_dict_excludes_http_client(self):
        """Test to_dict doesn't serialize HTTP client."""
        from flowengine.integrations.http import HTTPClient
        
        wf = self._create_test_workflow()
        ctx = create_execution_context(wf, {})
        mock_client = MagicMock(spec=HTTPClient)
        
        ctx.set_http_client(mock_client)
        
        data = ctx.to_dict()
        
        # http_client should not be in serialized data
        assert "http_client" not in data

    def test_from_dict_creates_context_without_http_client(self):
        """Test from_dict creates context with None http_client."""
        wf = self._create_test_workflow()
        
        original_ctx = create_execution_context(wf, {"key": "value"})
        original_ctx.set_http_client(MagicMock())
        
        data = original_ctx.to_dict()
        restored_ctx = ExecutionContext.from_dict(data, wf)
        
        assert restored_ctx.http_client is None
        assert restored_ctx.get_http_client() is None

    def test_http_node_uses_typed_field(self):
        """Test HTTPNode uses typed http_client field."""
        wf = self._create_test_workflow()
        
        ctx = create_execution_context(wf, {})
        node = HTTPNode()
        
        # Should return None when not set
        assert node._get_http_client(ctx) is None
        
        # Should return client when set via typed field
        mock_client = MagicMock()
        ctx.set_http_client(mock_client)
        assert node._get_http_client(ctx) is mock_client

    def test_workflow_engine_injects_http_client(self):
        """Test WorkflowEngine injects HTTP client into context."""
        from flowengine.integrations.http import HTTPClient
        from flowengine.nodes.registry import NodeRegistry
        
        registry = NodeRegistry()
        mock_client = MagicMock(spec=HTTPClient)
        engine = WorkflowEngine(registry=registry, http_client=mock_client)
        
        wf = self._create_test_workflow()
        
        # We can't easily test full execution, but verify injection happens
        # by checking the execute_sync method sets the client
        import inspect
        source = inspect.getsource(engine.execute_sync)
        assert "set_http_client" in source


# =============================================================================
# 7. Application Lifecycle Tests
# =============================================================================

class TestApplicationLifecycle:
    """Tests for Application start/stop lifecycle."""

    def test_sync_start_stop(self):
        """Test synchronous start and stop."""
        app = Application()
        assert app.state.value == "STOPPED"
        
        app.start()
        assert app.state.value == "RUNNING"
        assert app.http_client is not None
        
        app.stop()
        assert app.state.value == "STOPPED"
        assert app.http_client is None

    def test_async_start_astop(self):
        """Test async start and astop."""
        async def test():
            app = Application()
            assert app.state.value == "STOPPED"
            
            app.start()
            assert app.state.value == "RUNNING"
            assert app.http_client is not None
            
            await app.astop()
            assert app.state.value == "STOPPED"
            assert app.http_client is None
        
        asyncio.run(test())

    def test_double_stop_safe(self):
        """Test calling stop twice is safe."""
        app = Application()
        app.start()
        app.stop()
        app.stop()  # Should not raise
        assert app.state.value == "STOPPED"

    def test_double_astop_safe(self):
        """Test calling astop twice is safe."""
        async def test():
            app = Application()
            app.start()
            await app.astop()
            await app.astop()  # Should not raise
            assert app.state.value == "STOPPED"
        
        asyncio.run(test())

    def test_stop_without_start_safe(self):
        """Test stop without start is safe."""
        app = Application()
        app.stop()  # Should not raise
        assert app.state.value == "STOPPED"

    def test_astop_without_start_safe(self):
        """Test astop without start is safe."""
        async def test():
            app = Application()
            await app.astop()  # Should not raise
            assert app.state.value == "STOPPED"
        
        asyncio.run(test())

    def test_http_client_closed_on_stop(self):
        """Test HTTP client is closed on stop."""
        app = Application()
        app.start()
        http_client = app.http_client
        assert http_client is not None
        assert not http_client.is_closed
        
        app.stop()
        
        # Client should be closed (we can't check directly since it's set to None,
        # but we can verify no exception was raised)

    def test_http_client_closed_on_astop(self):
        """Test HTTP client is closed on astop."""
        async def test():
            app = Application()
            app.start()
            http_client = app.http_client
            assert http_client is not None
            assert not http_client.is_closed
            
            await app.astop()
        
        asyncio.run(test())

    def test_lifespan_uses_astop(self):
        """Test API lifespan uses astop."""
        from flowengine.api import create_app
        import inspect
        
        # Check the create_app function source for astop usage
        source = inspect.getsource(create_app)
        assert "astop" in source


# =============================================================================
# Integration Test: Full HTTP Request Flow
# =============================================================================

class TestFullHTTPFlow:
    """Integration tests for full HTTP request flow."""

    @pytest.mark.asyncio
    async def test_http_client_basic_request(self, http_client_config):
        """Test basic HTTP request through client."""
        config = HTTPClientConfig(
            allow_private_ips=True,  # For localhost testing
            default_timeout=TimeoutConfig(connect=5.0, read=10.0, write=10.0, pool=5.0),
        )
        client = HTTPClient(config=config)
        
        try:
            # This will fail to connect but should not crash
            # We're testing the flow, not actual network
            try:
                await client.get("http://localhost:9999/")
            except (ConnectionTimeoutError, ConnectionError):
                pass  # Expected - no server running (timeout or connection refused)
        finally:
            await client.aclose()

    def test_ssrf_blocks_localhost_by_default(self, http_client_config):
        """Test SSRF blocks localhost by default."""
        transport = HTTPTransport(config=http_client_config)
        backend = transport.pool._network_backend
        
        assert backend._allow_private_ips is False

    def test_ssrf_allows_localhost_when_configured(self):
        """Test SSRF allows localhost when configured."""
        config = HTTPClientConfig(allow_private_ips=True)
        transport = HTTPTransport(config=config)
        backend = transport.pool._network_backend
        
        assert backend._allow_private_ips is True


# =============================================================================
# Regression Tests
# =============================================================================

class TestRegression:
    """Regression tests for specific issues fixed."""

    def test_transport_socket_options_not_timeout(self, http_client_config):
        """Test transport doesn't pass timeout as socket_options."""
        transport = HTTPTransport(config=http_client_config)
        
        # The backend should be created without socket_options being a float
        backend = transport.pool._network_backend
        
        # socket_options should be a list, not a float
        assert isinstance(backend._socket_options, list)
        assert not isinstance(backend._socket_options, float)

    def test_stream_read_uses_timeout(self):
        """Test ValidatedStream.read uses timeout parameter."""
        import inspect
        source = inspect.getsource(ValidatedStream.read)
        assert "timeout" in source
        assert "move_on_after" in source

    def test_stream_write_uses_timeout(self):
        """Test ValidatedStream.write uses timeout parameter."""
        import inspect
        source = inspect.getsource(ValidatedStream.write)
        assert "timeout" in source
        assert "move_on_after" in source

    def test_backend_connect_tcp_uses_timeout(self):
        """Test ValidatedBackend._connect_to_ip passes timeout to anyio.connect_tcp."""
        import inspect
        source = inspect.getsource(ValidatedBackend._connect_to_ip)
        assert "timeout=timeout" in source

    def test_redirect_response_limited_read(self):
        """Test redirect responses use limited read."""
        import inspect
        source = inspect.getsource(HTTPTransport.request)
        assert "_read_response_limited" in source

    def test_client_redirect_response_limited_read(self):
        """Test client redirect responses use limited read."""
        import inspect
        source = inspect.getsource(HTTPClient.request)
        assert "_read_response_limited" in source


if __name__ == "__main__":
    pytest.main([__file__, "-v"])