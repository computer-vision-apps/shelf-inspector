"""FastAPI composition: inspection routes, the built web app and the browser boundary."""

import asyncio
import json
import logging
import sqlite3
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from time import monotonic
from typing import Literal

import cv2
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.staticfiles import StaticFiles

from backend.api.boundary import allowed, owner, read_json, set_owner
from backend.inspection.catalog import PLANOGRAM
from backend.inspection.contracts import Review, Submission
from backend.inspection.service import Frame, analyze, prepare
from backend.settings import DATA, ROOT, JsonDict
from backend.store.store import Store, StoreError
from backend.vision.facings import FacingDetector
from backend.vision.media import MAX_BYTES, MediaError

API = "/api/v1/shelf-inspections"
UPLOAD_LIMIT = 2 * 4 * ((MAX_BYTES + 2) // 3) + 4096
LOG = logging.getLogger(__name__)
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
       "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
Role = Literal["before", "after"]
View = Literal["source", "rectified"]


class Runtime:
    """One inspection in flight and at most 20 starts per minute across the local worker."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.busy = False
        self.recent: deque[float] = deque()
        self.running: asyncio.Task[None] | None = None

    def admit(self) -> None:
        now = monotonic()
        while self.recent and self.recent[0] <= now - 60:
            self.recent.popleft()
        if self.busy or len(self.recent) >= 20:
            raise StoreError("inspection-busy", 429)
        self.recent.append(now)
        self.busy = True

    async def finish(self, inspection_id: str, frames: list[Frame], detector: FacingDetector,
                     sample: str | None) -> None:
        try:
            report, previews = await run_in_threadpool(analyze, frames, detector, sample)
            await run_in_threadpool(self.store.ready, inspection_id, report, previews)
        except (cv2.error, ValueError, OSError, sqlite3.Error):
            LOG.error("Inspection %s failed during analysis", inspection_id)
            await run_in_threadpool(self.store.fail, inspection_id, "analysis-failed")
        finally:
            self.busy = False

    async def sweep(self) -> None:
        while True:
            await asyncio.sleep(600)
            try:
                await run_in_threadpool(self.store.purge)
            except sqlite3.Error:
                LOG.error("Shelf retention sweep failed")


def create_app(database: Path | None = None) -> FastAPI:
    store = Store(database or ROOT / ".local" / "shelf.sqlite3")
    runtime = Runtime(store)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        cv2.setNumThreads(1)
        await run_in_threadpool(store.initialize)
        sweep = asyncio.create_task(runtime.sweep())
        try:
            yield
        finally:
            sweep.cancel()
            with suppress(asyncio.CancelledError):
                await sweep
            if runtime.running:
                await runtime.running

    app = FastAPI(title="Shelf Inspector", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.runtime = runtime
    install_boundary(app)
    install_inspections(app, runtime)
    install_pages(app)
    return app


def install_boundary(app: FastAPI) -> None:
    @app.middleware("http")
    async def local_boundary(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request) if allowed(request) else JSONResponse({"code": "forbidden"}, 403)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(StoreError)
    async def application_error(_request: Request, error: StoreError) -> Response:
        headers = {"Retry-After": "2" if error.code == "inspection-busy" else "600"} if error.status == 429 else {}
        return JSONResponse({"code": error.code}, error.status, headers=headers)

    @app.exception_handler(MediaError)
    async def media_error(_request: Request, error: MediaError) -> Response:
        return JSONResponse({"code": str(error)}, 422)


def install_inspections(app: FastAPI, runtime: Runtime) -> None:
    store = runtime.store

    @app.get(API)
    def list_inspections(request: Request) -> list[JsonDict]:
        return store.list_for(owner(request))

    @app.post(API, status_code=202)
    async def start(request: Request) -> Response:
        token = owner(request, create=True)
        runtime.admit()
        try:
            submission = await read_json(request, Submission, UPLOAD_LIMIT)
            frames = await run_in_threadpool(prepare, submission)
            inspection_id = await run_in_threadpool(store.create, token)
        except BaseException:
            runtime.busy = False
            raise
        runtime.running = asyncio.create_task(
            runtime.finish(inspection_id, frames, submission.detector, submission.sample),
        )
        response = JSONResponse({"id": inspection_id, "status": "pending"}, 202,
                                headers={"Location": f"{API}/{inspection_id}"})
        set_owner(response, token)
        return response

    @app.get(API + "/{inspection_id}")
    def inspection(request: Request, inspection_id: str) -> JsonDict:
        return store.read(owner(request), inspection_id)

    @app.patch(API + "/{inspection_id}/findings/{finding_id}")
    async def patch(request: Request, inspection_id: str, finding_id: str) -> JsonDict:
        token = owner(request)
        review = await read_json(request, Review, 2048)
        result: JsonDict = await run_in_threadpool(store.record_review, token, inspection_id, finding_id, review)
        return result

    @app.get(API + "/{inspection_id}/preview/{role}/{kind}")
    def preview(request: Request, inspection_id: str, role: Role, kind: View) -> Response:
        return Response(store.image(owner(request), inspection_id, role, kind), media_type="image/jpeg")

    @app.get(API + "/{inspection_id}/export")
    def export(request: Request, inspection_id: str) -> Response:
        report = store.read(owner(request), inspection_id)
        if report["status"] != "ready":
            raise StoreError("not-ready", 409)
        report.pop("preview_available")
        return JSONResponse(report, headers={"Content-Disposition": 'attachment; filename="shelf-findings.json"'})

    @app.delete(API + "/{inspection_id}", status_code=204)
    def delete(request: Request, inspection_id: str) -> Response:
        store.delete(owner(request), inspection_id)
        return Response(status_code=204)


def install_pages(app: FastAPI) -> None:
    @app.get("/health/live")
    def liveness() -> dict[str, str]:
        return {"project": "CV-03", "status": "ok"}

    @app.get("/api/v1/catalog")
    def catalog() -> JsonDict:
        results = json.loads((DATA / "evaluation-v1.json").read_text(encoding="utf-8"))
        challenge = json.loads((DATA / "challenge-results-v1.json").read_text(encoding="utf-8"))
        return {"planogram": PLANOGRAM, "evaluation": results, "challenge": challenge}

    @app.get("/api/v1/session")
    def session(request: Request) -> Response:
        token = owner(request, create=True)
        response = Response(status_code=204)
        set_owner(response, token)
        return response

    @app.get("/", response_model=None)
    def home() -> Response:
        index = ROOT / "dist" / "index.html"
        return FileResponse(index) if index.is_file() else JSONResponse({"code": "build-ui-first"}, 503)

    @app.get("/shelf-inspector.model.json")
    def content_model() -> Response:
        return FileResponse(ROOT / "public" / "shelf-inspector.model.json", media_type="application/json")

    app.mount("/assets", StaticFiles(directory=ROOT / "dist" / "assets", check_dir=False), name="assets")


app = create_app()
