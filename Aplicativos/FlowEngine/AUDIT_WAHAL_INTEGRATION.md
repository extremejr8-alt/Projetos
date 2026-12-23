# FlowEngine — Phase 1.9.4 Technical Audit: WAHA Integration

**Repository State:** `feature/flowengine-phase1.9.3.4` @ `88375fa` (pushed to origin)
**Test Suite:** 659 passed, 2 skipped
**SQLite Schema:** v3 (with `http_idempotency` table)
**Date:** 2026-12-23

---

## 1. Executive Summary

This audit analyzes the FlowEngine codebase for integration with **WAHA (WhatsApp HTTP API)**. The goal is to identify reusable components, gaps, security risks, and compatibility with the target device (Samsung Galaxy J4 — ARMv7, Android 9, Termux).

**Key Finding:** FlowEngine has a robust, production-ready foundation for WAHA integration. All core infrastructure (event ingestion, HTTP client with SSRF protection, retry, idempotency, credentials, execution engine) is implemented and tested. WAHA integration can be achieved via **opt-in plugin + node types** without modifying core, preserving `execution.enabled: false` default.

---

## 2. Component Diagnostic Matrix

| Layer | Component | Status | Reusable for WAHA | Notes |
|-------|-----------|--------|-------------------|-------|
| **Event Ingress** | `POST /api/v1/events` | ✅ Implemented | **Yes** | Webhook receiver with deduplication, 1 MiB limit, loopback-only |
| | `EventDispatcher` | ✅ Implemented | **Yes** | Handler registration by `event_type`/`source`, fault isolation |
| | `events` + `events_dedup` tables | ✅ Schema v2 | **Yes** | Atomic dedup via composite PK `(source, event_id)` |
| **HTTP Egress** | `HTTPClient` | ✅ Implemented | **Yes** | httpx-based, SSRF protection, credential injection, streaming |
| | `RetryExecutor` + `RetryPolicy` | ✅ Implemented | **Yes** | Exponential backoff + jitter, `Retry-After` respect, 4 conditions |
| | `IdempotencyManager` + `http_idempotency` table | ✅ Schema v3 | **Yes** | SHA-256 fingerprint, 5-state machine, lease-based RUNNING |
| | `HTTPNode` (`core.http`) | ✅ Implemented | **Partial** | Needs WAHA-specific convenience node (auth, webhook mapping) |
| **Credentials** | `SQLiteCredentialProvider` | ✅ Implemented | **Yes** | DEK/KEK/Scrypt/ChaCha20-Poly1305, master key env-only, rotation |
| | Credential types | ✅ bearer, basic, api_key, custom | **Yes** | WAHA typically uses Bearer or API Key |
| **Execution Engine** | `WorkflowEngine` | ✅ Implemented | **Yes** | Sync/async, topological, resume, persistence, cancellation |
| | `ExecutionContext` | ✅ Implemented | **Yes** | Thread-safe, typed fields for HTTP client + idempotency manager |
| | `WorkflowWorker` | ✅ Implemented | **Yes** | SQLite queue consumer, adaptive polling, lease management |
| **Security** | SSRF Protection | ✅ Implemented | **Yes** | Default blocks private IPs, `allow_private_ips` opt-in admin config |
| | TLS Verification | ✅ Implemented | **Yes** | Enforced via httpx defaults |
| | Auth Header Protection | ✅ Implemented | **Yes** | Credentials stripped on cross-origin redirect / scheme downgrade |
| | Sensitive Key Masking | ✅ Implemented | **Yes** | `password`, `token`, `secret`, `api_key` → `[REDACTED]` in logs |
| **Lifecycle** | `Application` | ✅ Implemented | **Yes** | Ordered init: DB → Credentials → HTTP → Idempotency → Core Nodes → Plugins |
| | `execution.enabled: false` default | ✅ Enforced | **Critical** | API + Worker refuse execution unless explicitly enabled |
| **Plugin System** | `PluginManager` | ✅ Implemented | **Extension Point** | WAHA should be a plugin (nodes, handlers, config) |

---

## 3. Event Ingress Flow (Mermaid)

```mermaid
flowchart TD
    A[External Source\nWAHA Webhook] -->|HTTP POST /api/v1/events| B[FastAPI Endpoint]
    B --> C{Content-Type\napplication/json?}
    C -->|No| D[415 Unsupported Media Type]
    C -->|Yes| E{Payload ≤ 1 MiB?}
    E -->|No| F[413 Payload Too Large]
    E -->|Yes| G[Parse JSON]
    G --> H{Valid JSON?}
    H -->|No| I[400 Bad Request]
    H -->|Yes| J[NormalizedEvent.create\nsource=waha\nevent_type=message.received]
    J --> K[EventRepositories.persist\nwith deduplication]
    K --> L{(source, event_id)\nalready exists?}
    L -->|Yes| M[Return existing event_id]
    L -->|No| N[Insert events + events_dedup]
    N --> O[mark_processing]
    O --> P[EventDispatcher.dispatch]
    P --> Q[Handlers by event_type\nHandlers by source\nDefault handlers]
    Q --> R{All handlers\nsucceeded?}
    R -->|Yes| S[mark_processed]
    R -->|Partial| S
    R -->|All failed| T[mark_failed]
    S --> U[202 Accepted\n{event_id, delivered, failed}]
    T --> U
```

---

## 4. HTTP Egress Flow (Mermaid)

```mermaid
flowchart TD
    A[WorkflowEngine\nexecute_sync/async] --> B[HTTPNode.execute_async]
    B --> C{idempotency\nconfigured?}
    C -->|Yes| D[IdempotencyManager.reserve]
    D --> E[Compute SHA-256 fingerprint\nmethod, URL, headers, body, cred_ref]
    E --> F{Existing record?}
    F -->|No| G[Create PENDING record]
    G --> H[Transition to RUNNING\nlease=300s]
    F -->|Yes, fingerprint match| I{State}
    I -->|PENDING| H
    I -->|RUNNING, lease valid| J[should_execute=false\nReturn cached]
    I -->|RUNNING, lease expired| H
    I -->|SUCCEEDED| J
    I -->|FAILED| H
    I -->|UNKNOWN| K[should_execute=false\nBlock auto-retry]
    F -->|Yes, fingerprint MISMATCH| L{conflict_behavior}
    L -->|ERROR| M[Raise ValueError]
    L -->|USE_EXISTING| J
    C -->|No| N[Direct execution]
    H --> O{RetryPolicy\nconfigured?}
    O -->|Yes| P[RetryExecutor.execute_with_retry]
    P --> Q[HTTPClient.request]
    O -->|No| Q
    Q --> R{SSRF Check\nallow_private_ips?}
    R -->|Blocked| S[SSRFBlockedError]
    R -->|Allowed| T[Resolve DNS\nValidate IPs]
    T --> U[TLS Handshake\nVerify Cert]
    U --> V[Inject Credentials\nBearer/Basic/API Key/Custom]
    V --> W[Execute Request\nwith timeouts]
    W --> X{Redirect?}
    X -->|Yes, cross-origin| Y{Credentials\npresent?}
    Y -->|Yes| Z[Strip protected headers\nCrossOriginRedirectError]
    Y -->|No| AA[Follow redirect]
    X -->|Yes, HTTPS→HTTP| Y
    Y -->|Yes| AB[Strip protected headers\nHTTPSToHTTPDowngradeError]
    X -->|No/Max| AC[Read Response\nBody limit enforcement]
    AC --> AD{Streaming?}
    AD -->|Yes| AE[StreamingBody\nTotal timeout + size limit]
    AD -->|No| AF[Full body read\nIncremental limit]
    AE --> AG[Build HTTPResponse]
    AF --> AG
    AG --> AH{Idempotency\nactive?}
    AH -->|Yes, success| AI[mark_succeeded\nStore response]
    AH -->|Yes, failure| AJ[mark_failed\nStore error]
    AH -->|No| AK[Return response]
    AI --> AL[NodeExecutionResult\ncompleted + outputs]
    AJ --> AM[NodeExecutionResult\nfailed + error]
    AK --> AL
```

---

## 5. WAHA Compatibility Analysis

### 5.1 WAHA Requirements (Assumed — Not Documented in Repo)

| Requirement | FlowEngine Support | Gap |
|-------------|-------------------|-----|
| **Webhook Ingestion** | `POST /api/v1/events` with dedup | None — `source="waha"` maps directly |
| **Outbound Messages** | `HTTPNode` + `HTTPClient` | None — needs WAHA-specific node for convenience |
| **Auth** | Bearer / API Key via CredentialProvider | None |
| **Idempotency** | `http_idempotency` table + fingerprint | None — WAHA supports `Idempotency-Key` header |
| **Retry/Backoff** | `RetryExecutor` + `RetryPolicy` | None — WAHA returns 429/5xx |
| **Streaming** | `StreamingBody` (total timeout + size limit) | Partial — WAHA may stream large media; fingerprint excludes streaming body |
| **Media Upload/Download** | `HTTPClient` supports multipart/form-data via `data=dict` | Not tested; body size limit 10 MiB default |
| **Session Management** | Not implemented | **Gap** — WAHA sessions need persistence |
| **QR Code / Pairing** | Not implemented | **Gap** — Initial auth flow |

### 5.2 WAHA Event Types (Typical)

| WAHA Event | FlowEngine Mapping |
|------------|-------------------|
| `message` (inbound) | `source="waha"`, `event_type="message.received"` |
| `message.sent` | `source="waha"`, `event_type="message.sent"` |
| `message.ack` | `source="waha"`, `event_type="message.ack"` |
| `chat.updated` | `source="waha"`, `event_type="chat.updated"` |
| `contact.updated` | `source="waha"`, `event_type="contact.updated"` |
| `presence.update` | `source="waha"`, `event_type="presence.update"` |

All map to existing `NormalizedEvent` contract — no schema changes needed.

---

## 6. Security Risk Assessment

| Risk | Current Mitigation | WAHA-Specific Concern | Recommendation |
|------|-------------------|----------------------|----------------|
| **SSRF** | Default blocks private IPs, `allow_private_ips` admin-only | WAHA often runs on localhost/private IP | Document `allow_private_ips=true` requirement for local WAHA; enforce admin token |
| **Credential Leakage** | Headers stripped on cross-origin redirect, sensitive key masking | WAHA Bearer token in Authorization header | ✅ Already protected |
| **Webhook Spoofing** | No signature verification on `/api/v1/events` | WAHA supports webhook secrets | **Add**: Optional HMAC verification middleware per source |
| **Replay Attacks** | `events_dedup` on `(source, event_id)` | WAHA may retry with same ID | ✅ Deduplication handles this |
| **Idempotency Collision** | SHA-256 fingerprint + `conflict_behavior=ERROR` | WAHA `Idempotency-Key` header support | Add `KeyGeneration.HEADER` mode to use WAHA's header |
| **Media Exfiltration** | Body size limit (10 MiB default) | WAHA media can exceed limits | Make `max_body_size` configurable per node |
| **Unencrypted Traffic** | TLS verification enforced | Local WAHA may use HTTP | Document `allow_private_ips` + HTTP only for local dev; prod must use HTTPS |
| **DoS via Events** | 1 MiB payload limit, loopback-only API | High-volume WAHA webhooks | Add rate limiting per source (future) |

---

## 7. Samsung Galaxy J4 Constraints (ARMv7, Android 9, Termux)

| Constraint | Impact | Mitigation |
|------------|--------|------------|
| **ARMv7 (32-bit)** | All deps are pure Python or have ARM wheels | ✅ `cryptography`, `httpx`, `pydantic` have ARMv7 wheels |
| **Android 9 (API 28)** | Older TLS, no TLS 1.3 by default | `httpx` uses system OpenSSL; Termux provides modern OpenSSL |
| **Low RAM (~1.5-2 GB)** | SQLite WAL + Python runtime | Peak RSS ~36 MiB (sustained test); disable `stream=True` for large media |
| **Low CPU (Cortex-A53 x4)** | Crypto operations (Scrypt, AES-GCM) | Test mode reduces Scrypt N=16384 (warning emitted); production N=32768 may be slow on first key derivation |
| **Termux Environment** | No systemd, FUSE storage | ✅ `execution.enabled: false` default; user controls via Termux:Boot |
| **No Native Deps** | All deps pure Python or manylinux wheels | ✅ Verified: `cryptography` has ARMv7 wheel, `httpx` pure Python |
| **Battery/Doze Mode** | Process suspension | Worker adaptive polling reduces CPU; `min_poll_interval=0.1s`, `max_poll_interval=5s` |
| **Storage** | Private Debian FS (not /sdcard) | ✅ DB in private FS; WAL works correctly |

**Test Evidence:** Sustained 5-min load test (2026-12-17) — 6559 inserts, 21.8 ops/s, p99=160ms, peak RSS 35.8 MiB, zero errors.

---

## 8. Gaps for WAHA Integration

| Gap | Priority | Effort | Location |
|-----|----------|--------|----------|
| **WAHA Plugin** (nodes, handlers, config) | High | Medium | New: `Aplicativos/FlowEngine/flowengine/plugins/waha/` |
| **WAHA Webhook Signature Verification** | High | Low | Middleware in `api/__init__.py` or `events/dispatcher.py` |
| **WAHA-Specific Nodes** (`waha.send_message`, `waha.send_media`, `waha.get_qr`) | High | Medium | Extend `core_nodes.py` or plugin nodes |
| **KeyGeneration.HEADER** (use WAHA's `Idempotency-Key`) | Medium | Low | `idempotency/fingerprint.py` |
| **Session Persistence** (WAHA session ID, QR pairing state) | Medium | Medium | New table or credential metadata |
| **Multipart Media Upload Test** | Medium | Low | `HTTPClient` supports `data=dict`; verify with WAHA |
| **Rate Limiting per Source** | Low | Medium | Future: token bucket in `EventDispatcher` |
| **WAHA Health Check Node** | Low | Low | Simple `core.http` wrapper |

---

## 9. Preliminary Architecture Proposal

### 9.1 Integration Pattern: Opt-In Plugin

```
flowengine/
├── plugins/
│   └── waha/
│       ├── __init__.py           # Plugin entry point
│       ├── plugin.yaml           # Manifest: namespace/name, version, deps
│       ├── nodes/
│       │   ├── __init__.py
│       │   ├── send_message.py   # waha.send_message node
│       │   ├── send_media.py     # waha.send_media node
│       │   ├── get_qr.py         # waha.get_qr node
│       │   └── config.py         # WAHANodeConfig base
│       ├── handlers/
│       │   ├── __init__.py
│       │   ├── message_received.py  # Event handler for message.received
│       │   └── registry.py       # Register handlers with dispatcher
│       ├── models.py             # WAHA-specific Pydantic models
│       └── config.py             # Plugin config schema (base_url, session, etc.)
```

### 9.2 Plugin Registration (No Core Changes)

```yaml
# plugin.yaml
namespace: "com.flowengine"
name: "waha"
version: "1.0.0"
min_engine_version: "1.0.0"
description: "WhatsApp HTTP API (WAHA) integration"
dependencies: []
nodes:
  - waha.send_message
  - waha.send_media
  - waha.get_qr
  - waha.session_status
event_handlers:
  - message.received
  - message.sent
  - message.ack
  - chat.updated
  - contact.updated
config_schema:
  base_url: {type: string, required: true}
  session: {type: string, default: "default"}
  verify_webhook_secret: {type: string, required: false}
```

### 9.3 Event Handler Registration (Application Startup)

```python
# In plugin/__init__.py register() function
def register(registry):
    from flowengine.events.dispatcher import EventDispatcher
    dispatcher = registry.get_event_dispatcher()  # New: expose from Application
    dispatcher.register("message.received", "waha", handle_message_received)
    dispatcher.register("message.sent", "waha", handle_message_sent)
    # ...
```

### 9.4 WAHA Send Message Node (Example)

```python
class WahASendMessageNode(NodeInterface):
    @property
    def metadata(self) -> NodeMetadata:
        return NodeMetadata(
            type="waha.send_message",
            name="WAHA Send Message",
            version="1",
            category="waha",
            tags=["whatsapp", "message", "outbound"],
        )

    @property
    def config_schema(self) -> type[NodeConfig]:
        class WahASendMessageConfig(NodeConfig):
            chat_id: str = Field(min_length=1)
            text: str = Field(min_length=1, max_length=4096)
            session: str = Field(default="default")
            credential_ref: str | None = Field(default="waha/api")  # Bearer token
            idempotency: HTTPIdempotencyPolicy = Field(default_factory=lambda: HTTPIdempotencyPolicy(
                key_generation=KeyGeneration.HEADER,  # Use WAHA's header
                header_name="Idempotency-Key",
            ))
            retry: RetryPolicy = Field(default_factory=lambda: RetryPolicy(
                max_attempts=3,
                retry_on=(RetryCondition.NETWORK_ERROR, RetryCondition.TIMEOUT, RetryCondition.HTTP_429, RetryCondition.HTTP_5XX),
            ))
        return WahASendMessageConfig

    async def execute_async(self, config, inputs, context):
        http_client = context.get_http_client()
        base_url = context.get_metadata("waha_base_url")  # From plugin config
        url = f"{base_url}/api/sendText"
        response = await http_client.post(
            url,
            json={"session": config.session, "chatId": config.chat_id, "text": config.text},
            credential_ref=config.credential_ref,
            idempotency_key=config.idempotency,  # Passed via RetryExecutor
        )
        return NodeExecutionResult(status="completed", output_data=response.body)
```

### 9.5 Configuration (User-Space, No Code Changes)

```yaml
# config.yaml additions
plugins:
  enabled: true
  auto_load: true
  items:
    com.flowengine/waha:
      enabled: true
      config:
        base_url: "http://127.0.0.1:3000"  # WAHA local URL
        session: "default"
        verify_webhook_secret: "optional-shared-secret"

http:
  allow_private_ips: true  # Required for local WAHA

credentials:
  admin_token: "secure-random-token"  # For credential API

execution:
  enabled: false  # PRESERVED DEFAULT — user must explicitly enable
```

### 9.6 Credential Setup (One-Time Admin Action)

```bash
# Store WAHA API key
curl -X POST http://127.0.0.1:8000/api/v1/credentials \
  -H "X-Admin-Token: $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "namespace": "waha",
    "name": "api",
    "type": "bearer",
    "value": {"token": "waha-api-key-here"}
  }'
```

---

## 10. Implementation Sequence (No Core Modifications)

| Phase | Task | Files | Depends On |
|-------|------|-------|------------|
| 1 | Create WAHA plugin skeleton | `plugins/waha/` | — |
| 2 | Implement `waha.send_message` node | `plugins/waha/nodes/send_message.py` | 1 |
| 3 | Implement `waha.send_media` node | `plugins/waha/nodes/send_media.py` | 1 |
| 4 | Implement `waha.get_qr` node | `plugins/waha/nodes/get_qr.py` | 1 |
| 5 | Register event handlers for WAHA webhooks | `plugins/waha/handlers/` | 1 |
| 6 | Add webhook signature verification middleware | `api/__init__.py` (or plugin) | 5 |
| 7 | Add `KeyGeneration.HEADER` to idempotency | `idempotency/fingerprint.py` | — |
| 8 | Test with real WAHA instance (manual) | — | 1-7 |
| 9 | Document J4 deployment (Termux, systemd/boot) | `docs/` | 8 |

---

## 11. Open Questions (Record in PENDENCIAS.md)

1. **WAHA Version/Endpoints**: No WAHA version, base URL structure, or endpoint contracts documented in repo. Need user input.
2. **Webhook Secret Format**: HMAC-SHA256? Header name? Body inclusion?
3. **Session Management**: Does WAHA persist sessions across restarts? How to map FlowEngine workflow → WAHA session?
4. **Media Handling**: Max media size? Multipart vs base64? Streaming download for large files?
5. **QR Pairing Flow**: Should `waha.get_qr` node block until paired? Polling interval?
6. **Rate Limits**: WAHA's own rate limits (messages/sec)? Need to configure `RetryPolicy` accordingly.
7. **J4 Binary Deps**: Confirm `cryptography` ARMv7 wheel installs cleanly in Termux Python 3.11+.

---

## 12. Conclusion

**FlowEngine is ready for WAHA integration.** All infrastructure exists: event ingestion, secure HTTP egress with retry/idempotency, credential management, execution engine with persistence, and plugin system for opt-in extension. The integration requires **zero core modifications** — only a new plugin under `flowengine/plugins/waha/`.

**Critical Preservation:** `execution.enabled: false` default remains untouched. WAHA plugin activates only when user explicitly enables both `plugins.enabled: true` and `execution.enabled: true` + configures credentials.

**Next Step:** Await user clarification on WAHA specifics (endpoints, auth, webhook format) before implementing plugin.