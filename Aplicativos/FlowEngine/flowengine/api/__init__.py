from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from flowengine.core import Application


def create_app(application: Application | None = None) -> FastAPI:
    app_state = application or Application()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        app_state.start()
        try:
            yield
        finally:
            app_state.stop()

    api = FastAPI(title="FlowEngine", version="0.1.0", lifespan=lifespan)
    api.state.application = app_state

    @api.get("/health")
    def health() -> dict[str, str]:
        if not app_state.check():
            raise HTTPException(status_code=503, detail="Application or database unavailable")
        return {"status": "ok", "state": app_state.state.value}

    @api.get("/api/v1/system/info")
    def system_info() -> dict[str, str]:
        return app_state.info()

    return api
