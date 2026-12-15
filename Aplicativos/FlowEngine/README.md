# FlowEngine

Foundation for a lightweight, modular Python automation engine. Phase 1.1 provides configuration, SQLite initialization, logging, lifecycle management, health endpoints, and CLI. Workflow execution, plugins, integrations, and workflow storage are not implemented.

## Requirements and installation

Python 3.11+ and pip. From the project root (Linux, Termux/Debian):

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

## Configuration

Settings load from `config/settings.yaml`; missing files use validated defaults. Relative DB/log paths resolve from the project root (or config root when an explicit config path is supplied). Environment overrides include `FLOWENGINE_API_HOST`, `FLOWENGINE_API_PORT`, `FLOWENGINE_PROJECT_NAME`, `FLOWENGINE_PROJECT_VERSION`, `FLOWENGINE_STORAGE_SQLITE_PATH`, `FLOWENGINE_STORAGE_TIMEOUT_SECONDS`, `FLOWENGINE_LOGGING_FILE_PATH`, and `FLOWENGINE_LOGGING_LEVEL`.

SQLite and log files are created on startup. `/health` reports application/database readiness; `/api/v1/system/info` returns only project name, version, and lifecycle state. Do not put secrets in YAML or environment values intended for public reporting.

## Samsung Galaxy J4 Plus deployment (Termux + Debian)

Hardware deployment is not verified by the host audit. Use Termux packages and a Debian userspace matching the phone's ARM64 environment; do not copy `.venv` from this workspace across architectures/OS images. Keep the checkout and SQLite DB in Termux's private `$HOME` filesystem, not shared `/sdcard` storage (SQLite WAL/locking semantics and Android shared-storage behavior are unsuitable assumptions). Back up `data/` before upgrades.

Initial install in Debian:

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

For an existing checkout, update safely after stopping the service: back up `data/`, fetch/pull the reviewed release, recreate `.venv` if the Python ABI changed, install pinned requirements, run `manage.py check`, then start. Do not run two instances against the same DB.

Android may suspend/kill background processes under battery optimization. For boot launch, use the Termux:Boot mechanism only after explicit user setup; on Termux use its service/runit facilities if installed. Under Debian/Linux use systemd where available; Windows needs the Service Control Manager or a service wrapper. These OS-managed options are preferable to an app-managed cross-platform PID file. Current `status` performs a one-shot initialization; it does not inspect a running service. Configure restart-on-failure and shutdown timeout in the chosen external process manager. Android may require battery-optimization exemption, and this is not guaranteed to override vendor process management.
