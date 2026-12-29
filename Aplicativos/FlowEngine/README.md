# FlowEngine

Foundation for a lightweight, modular Python automation engine. The persistence foundation stores workflow definitions and versions, execution/step records, durable pending operations, local idempotency state, and audit events. A workflow executor, plugins, integrations, and authenticated API are not implemented.

## Requirements and installation

Python 3.11+ and pip. From the project root (Linux, Termux/Debian):

**Ambiente oficial de validação (Redmi Note 11)**: O venv de referência é `/root/flowenv` (chroot Debian PRoot). Não usar `.venv` local no repositório.

```sh
# No dispositivo de validação (Redmi Note 11, Debian proot-distro):
/root/flowenv/bin/python -m pip install -r requirements.txt
```

Para desenvolvimento local em outros ambientes:
```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

## Commands

```sh
python manage.py version
python manage.py check
python manage.py status
python manage.py start
python -m pytest
```

`start` launches FastAPI and handles SIGTERM/SIGINT through Uvicorn graceful shutdown. `check` initializes components, checks SQLite, then exits. `status` queries the configured `/health` endpoint without starting another instance; pass `--url http://host:port` to query another host. It reports ACTIVE, PARTIAL, UNAVAILABLE, or ERROR. `version` does not initialize components.

Run the portable environment diagnostic (requires the venv dependencies):

```sh
python scripts/diagnose.py
```

## Persistence API (execution remains disabled)

- `POST/GET /api/v1/workflows`, `GET/PUT /api/v1/workflows/{id}`, `GET /api/v1/workflows/{id}/versions`
- `POST/GET /api/v1/executions`, `GET /api/v1/executions/{id}`, `POST /api/v1/executions/{id}/cancel`, `GET /api/v1/executions/{id}/steps`
- `GET /api/v1/operations`, `GET /api/v1/system/metrics`

List endpoints accept bounded `limit` and `offset`; executions/operations support status filters. This API has no authentication; config rejects non-loopback binds (`127.0.0.1`, `localhost`, `::1`). Do not expose it through a reverse proxy or public network. Creating executions is storage-only: no arbitrary code/workflow runner is provided.

Operations are durably queued, atomically claimed with a lease, and retry with capped exponential backoff. Recovery marks running execution/steps interrupted; expired operation leases become retryable, but external work is not automatically invoked. Idempotency is local DB deduplication only; external integrations must pass/reconcile their own idempotency token because exactly-once external effects cannot be guaranteed.

## Configuration

Settings load from `config/settings.yaml`; missing files use validated defaults. Relative DB/log paths resolve from the project root (or config root when an explicit config path is supplied). Environment overrides include `FLOWENGINE_API_HOST`, `FLOWENGINE_API_PORT`, `FLOWENGINE_PROJECT_NAME`, `FLOWENGINE_PROJECT_VERSION`, `FLOWENGINE_STORAGE_SQLITE_PATH`, `FLOWENGINE_STORAGE_TIMEOUT_SECONDS`, `FLOWENGINE_STORAGE_WAL_ENABLED`, `FLOWENGINE_STORAGE_BACKUP_ENABLED`, `FLOWENGINE_LOGGING_FILE_PATH`, and `FLOWENGINE_LOGGING_LEVEL`. Retry defaults: 5 attempts, 2-second initial delay, 300-second cap.

SQLite and log files are created on startup. Versioned migrations add persistence tables without deleting the existing DB. The API stores YAML-validated workflow definitions and immutable versions, records executions and steps, supports persistent operation queue claims with leases/retries/idempotency, and reports basic counters. Execution remains disabled; creating an execution records it only and runs no workflow code. `/health` reports readiness; `/api/v1/system/info` exposes project identity and schema version. Do not put secrets in workflow payloads or logs; event records contain only operation metadata.

## Samsung Galaxy J4 Plus / Redmi Note 11 deployment (Termux + Debian)

**Ambiente oficial de validação**: Redmi Note 11 (aarch64, Android 13), Termux + Debian proot-distro, Python 3.13.5 no venv `/root/flowenv` (chroot Debian). O venv `/root/flowenv` é o ambiente de referência para execução de testes e validação no dispositivo.

Hardware deployment is not verified by the host audit. Use Termux packages and a Debian userspace matching the phone's ARM64 environment; do not copy `.venv` from this workspace across architectures/OS images. Keep the checkout and SQLite DB in Termux's private `$HOME` filesystem, not shared `/sdcard` storage (SQLite WAL/locking semantics and Android shared-storage behavior are unsuitable assumptions). Back up `data/` before upgrades.

Initial install in Debian (dispositivo de validação):

```sh
apt update
apt install -y python3 python3-venv python3-pip git
cd ~/Projetos/FlowEngine-Redmi/repo/Aplicativos/FlowEngine
/root/flowenv/bin/python -m pip install -r requirements.txt
/root/flowenv/bin/python manage.py check
/root/flowenv/bin/python manage.py start
```

Para desenvolvimento local em outros ambientes Debian:
```sh
apt update
apt install -y python3 python3-venv python3-pip git
cd ~/FlowEngine
git clone <repository-url> .  # omit if source already copied
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py check
python manage.py start
```

For an existing checkout, update safely after stopping the service: back up `data/`, fetch/pull the reviewed release, recreate venv (`.venv` local ou `/root/flowenv` no dispositivo de validação) if the Python ABI changed, install pinned requirements, run `manage.py check`, then start. Do not run two instances against the same DB.

Android may suspend/kill background processes under battery optimization. For boot launch, use the Termux:Boot mechanism only after explicit user setup; on Termux use its service/runit facilities if installed. Under Debian/Linux use systemd where available; Windows needs the Service Control Manager or a service wrapper. These OS-managed options are preferable to an app-managed cross-platform PID file. Current `status` performs a one-shot initialization; it does not inspect a running service. Configure restart-on-failure and shutdown timeout in the chosen external process manager. Android may require battery-optimization exemption, and this is not guaranteed to override vendor process management.
